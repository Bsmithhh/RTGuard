"""Run every RTGuard check on a set of files and return the findings."""
from dataclasses import dataclass, field
from pathlib import Path

from rtguard import callgraph, cxx
from rtguard.callgraph import API, EXTERNAL, INDIRECT, VIRTUAL, EXPRESSION
from rtguard.parse import QNX_INC, parse
from rtguard.rules import load, display_name
from rtguard.threads import scan

RULES_PATH = Path(__file__).resolve().parent.parent / "rules.yaml"


@dataclass
class Result:
    findings: list = field(default_factory=list)  # (call, rule, chain)
    notes: list = field(default_factory=list)     # (call, message, chain)


def errors(tu):
    """Return the clang diagnostics in tu that are errors or worse."""
    return [d for d in tu.diagnostics if d.severity >= d.Error]


def location_key(cursor):
    loc = cursor.location
    return (loc.file.name if loc.file else "", loc.line, loc.column)


def unfollowed_note(call, kind, rules):
    """The note for a call RTGuard cannot see into, or None."""
    name = display_name(call)
    if kind == INDIRECT and cxx.is_dependent(call):
        what = f"'{name}'" if name else "this call"
        return (f"call to {what} depends on a template parameter, so RTGuard cannot "
                f"tell which function it calls; it is not checked")
    if kind == INDIRECT:
        what = f"'{name}'" if name else "an expression"
        return (f"call through {what} is not followed (function pointer or other "
                f"indirect call); calls made through it are not checked")
    if kind == VIRTUAL:
        return (f"virtual call to '{name}': overrides in derived classes are not "
                f"followed or checked")
    if kind == EXTERNAL:
        note = (f"'{name}' has no definition in the files checked and is not a QNX API; "
                f"calls it makes are not checked")
        rule = rules.for_function(name)
        if rule:
            note += (f" (its name matches {rule['id']}, but it is not the QNX "
                     f"function, so it is not flagged)")
        return note
    return None


def stream_note(stream_type):
    return (f"output to a '{stream_type}' that RTGuard cannot trace to a specific "
            f"stream is not checked; if it is std::cout, std::cerr or a file, the "
            f"write can block")


def callable_note(target):
    return (f"call through '{cxx.qualified_name(target.semantic_parent)}' is not "
            f"followed; the function it holds is not checked")


def lock_note(call, types):
    names = ", ".join(f"'{cxx.qualified_name(t)}'" for t in types) or "an unknown type"
    return (f"'{display_name(call)}' locks {names}, not a standard mutex; RTGuard "
            f"does not follow that type's lock() from here, so it is not checked")


def analyze(tu, rules, include=None):
    """Return the Result (warnings and notes) for one parsed file."""
    return analyze_program([tu], rules, include)


def analyze_program(tus, rules, include=None):
    """Return the Result (warnings and notes) for parsed files that belong to
    one program: a call into a function defined in another of the files is
    followed into that file."""
    include = include or QNX_INC
    index = callgraph.definitions(tus, include)
    result = Result()
    qnx8 = rules.by_id("QNX-8")
    qnx6 = rules.by_id("QNX-6")
    critical = []
    for tu in tus:
        threads = scan(tu, index)
        for call in threads.ignored_policies:
            result.findings.append((call, qnx8, None))
        for call, func in threads.undefined:
            result.notes.append((call, f"thread function '{func.spelling}' has no "
                                 f"definition in the files checked, so the critical "
                                 f"thread it starts is not checked", None))
        for call, written in threads.unresolved:
            result.notes.append((call, f"thread function '{written}' is not a named "
                                 f"function or a lambda, so the critical thread it "
                                 f"starts is not checked", None))
        critical += [func for func in threads.critical if func not in critical]

    per_function = {}  # a helper shared by several threads is analysed once
    for func in critical:
        graph = callgraph.reach(func, include, index)
        for fn in graph.functions:
            chain = graph.chain(fn)
            if fn not in per_function:
                per_function[fn] = (callgraph.timeout_effects(fn, rules, include),
                                    callgraph.calls_in_loops(fn))
            (protected, consumers), in_loops = per_function[fn]
            for call in consumers:
                result.findings.append((call, qnx6, chain))
            for call, kind, target in graph.calls[fn]:
                stream = cxx.stream_written(call, target)
                if stream is not None:
                    # Output to std::cout, even through your own operator<<.
                    # Following your operator<< (if it is yours) still happens.
                    if stream[0] == "standard":
                        result.findings.append((call, rules.for_stream(), chain))
                    else:
                        result.notes.append((call, stream_note(stream[1]), chain))
                    continue
                if kind == API and cxx.is_c_function(target):
                    # A C++ method or a std:: function named free() is not free().
                    rule = rules.for_function(target.spelling)
                elif kind == API and cxx.in_std(target):
                    rule = rules.for_cxx(target)
                    types = cxx.locked_types(call, target) if rule else None
                    if types is not None and not any(map(cxx.is_standard_mutex, types)):
                        # std::lock_guard<SpinLock>: SpinLock::lock() runs, not
                        # a standard mutex's.
                        result.notes.append((call, lock_note(call, types), chain))
                        rule = None
                    if rule is None and cxx.calls_held_function(target):
                        result.notes.append((call, callable_note(target), chain))
                elif kind == EXPRESSION:
                    rule = rules.for_expression(call)
                else:
                    rule = None
                    note = unfollowed_note(call, kind, rules)
                    if note:
                        result.notes.append((call, note, chain))
                if rule is None:
                    continue
                if rule.get("check") == "loop" and call not in in_loops:
                    continue
                if rule.get("timer_timeout") and call in protected:
                    continue
                result.findings.append((call, rule, chain))

    # Two critical threads sharing a helper reach the same call twice;
    # keep the shortest chain (the first one on a tie).
    findings = {}
    for call, rule, chain in result.findings:
        key = location_key(call) + (rule["id"],)
        if key not in findings or len(chain or ()) < len(findings[key][2] or ()):
            findings[key] = (call, rule, chain)
    # A call in a generic lambda's body gets a "depends on a template
    # parameter" note; if the same call was decided through an
    # instantiation, that note would only contradict the warning. Other
    # notes stay: a helper that triggers QNX-6 is still not followed.
    warned = {key[:3] for key in findings}
    notes = {}
    for call, message, chain in result.notes:
        key = location_key(call)
        if key in warned and cxx.is_dependent(call):
            continue
        if key not in notes or len(chain or ()) < len(notes[key][2] or ()):
            notes[key] = (call, message, chain)
    return Result([findings[k] for k in sorted(findings)],
                  [notes[k] for k in sorted(notes)])


def check_tu(tu, rules, include=None):
    """Return (call, rule, chain) findings for a file, sorted by position.

    chain is the call path from a critical function, or None for QNX-8,
    which is about how the thread is created rather than what it calls.
    """
    return analyze(tu, rules, include).findings


def check_file(path, rules=None, include=None):
    """Parse path and return its (call, rule, chain) findings."""
    return check_files([path], rules, include)


def check_files(paths, rules=None, include=None, extra_args=()):
    """Parse paths as one program and return their (call, rule, chain)
    findings. extra_args are passed to Clang (-I, -D)."""
    if rules is None:
        rules = load(RULES_PATH)
    tus = [parse(path, extra_args, include) for path in paths]
    return analyze_program(tus, rules, include).findings
