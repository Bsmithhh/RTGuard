"""Regression cases for the analysis itself: control flow around
TimerTimeout(), declaration-aware matching, API coverage, C++ allocation,
calls RTGuard cannot follow, and recursion.

Each file in tests/cases/ states what it expects next to the code:
`// expect: QNX-1, QNX-6` for warnings on that line, `// note` for a
not-followed note. A line with neither must produce nothing.
"""
import re
from pathlib import Path

import pytest

from rtguard.check import RULES_PATH, analyze, analyze_program
from rtguard.parse import parse
from rtguard.rules import display_name, load

CASES = Path(__file__).resolve().parent / "cases"
RULES = load(RULES_PATH)


def expected(path):
    warnings, notes = set(), set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        match = re.search(r"// expect: (.*)$", line)
        if match:
            warnings |= {(rule.strip(), number) for rule in match.group(1).split(",")}
        if re.search(r"// note\b", line):
            notes.add(number)
    return warnings, notes


def actual(path):
    tu = parse(str(path))
    assert [d for d in tu.diagnostics if d.severity >= d.Error] == []
    result = analyze(tu, RULES)
    warnings = {(rule["id"], call.location.line) for call, rule, _ in result.findings}
    notes = {call.location.line for call, _, _ in result.notes}
    return warnings, notes


@pytest.mark.parametrize("path", sorted(CASES.iterdir()), ids=lambda p: p.name)
def test_case_matches_its_expectations(path):
    assert actual(path) == expected(path)


# --- the specific failures from the audit, spelled out -------------------

def warnings_in(name):
    return actual(CASES / name)[0]


def test_timertimeout_in_if_branch_does_not_protect_later_call():
    assert ("QNX-1", 13) in warnings_in("timeout_branch.c")
    assert ("QNX-1", 17) in warnings_in("timeout_branch.c")


def test_timertimeout_before_loop_does_not_protect_calls_in_loop():
    assert ("QNX-1", 13) in warnings_in("timeout_loop.c")
    assert ("QNX-2", 23) in warnings_in("timeout_loop.c")  # loop condition


def test_valid_timeout_idioms_are_clean():
    assert actual(CASES / "timeout_ok.c") == (set(), set())


def test_call_between_timertimeout_and_blocking_call_is_flagged():
    found = warnings_in("timeout_consumed.c")
    assert {("QNX-6", 17), ("QNX-6", 21), ("QNX-6", 26)} <= found


def test_user_defined_delay_is_not_rt4():
    assert not any(rule == "RT-4" for rule, _ in warnings_in("lookalikes.c"))


def test_cpp_method_named_free_is_not_rt1():
    assert warnings_in("lookalikes.cpp") == {("RT-1", 14)}  # only the real free()


def test_unverifiable_lookalike_is_a_note_not_a_warning():
    path = CASES / "lookalikes.c"
    tu = parse(str(path))
    notes = analyze(tu, RULES).notes
    assert len(notes) == 1
    assert "matches RT-4" in notes[0][1]


def test_function_pointer_call_is_reported_once_as_a_note():
    # hook() is reached from two critical threads but noted once.
    _warnings, notes = actual(CASES / "unfollowed.c")
    assert notes == {11, 17, 18}


def test_placement_new_is_not_an_allocation():
    assert ("RT-1", 11) not in warnings_in("cxx_alloc.cpp")


# --- rules.yaml is consistent --------------------------------------------

def test_rule_ids_unique_and_documented():
    ids = [rule["id"] for rule in RULES.rules]
    assert len(ids) == len(set(ids))
    for rule in RULES.rules:
        assert rule["doc"].startswith("https://www.qnx.com/developers/docs/8.0/")
        assert rule["message"] and rule["fix"]


def test_timeout_functions_come_from_qnx1_to_qnx3():
    flags = RULES.timeout_functions()
    assert {"MsgSend", "MsgSendvs_r", "MsgReceivePulse", "InterruptWait"} <= flags.keys()
    assert "pthread_mutex_lock" not in flags
    # The blocking states each call can be in, per the TimerTimeout() docs.
    assert flags["MsgSendv"] == {"_NTO_TIMEOUT_SEND", "_NTO_TIMEOUT_REPLY"}
    assert flags["MsgReceivePulse_r"] == {"_NTO_TIMEOUT_RECEIVE"}
    assert flags["InterruptWait"] == {"_NTO_TIMEOUT_INTR"}


def test_readme_rule_count_matches_rules_yaml():
    readme = (RULES_PATH.parent / "README.md").read_text()
    assert f"{len(RULES.rules)} rules" in readme


def test_deep_call_chain_without_recursion_limit(tmp_path):
    # chain() is iterative: asking for the deepest function first must not
    # hit Python's recursion limit.
    from rtguard import callgraph
    from rtguard.parse import QNX_INC
    from rtguard.threads import scan
    src = tmp_path / "deep.c"
    n = 1500
    lines = [f"void f{i}(void);" for i in range(n)]
    lines += [f"void f{i}(void) {{ f{i + 1}(); }}" for i in range(n - 1)]
    lines += [f"void f{n - 1}(void) {{ }}", "// rtguard: critical",
              "void *control(void *a) { f0(); return 0; }"]
    src.write_text("\n".join(lines) + "\n")
    graph = callgraph.reach(scan(parse(str(src))).critical[0], QNX_INC)
    chain = graph.chain(graph.functions[-1])
    assert len(chain) == n + 1 and chain[0] == "control" and chain[-1] == f"f{n - 1}"


def test_shared_helper_reports_the_shortest_chain(tmp_path):
    src = tmp_path / "share.c"
    src.write_text(
        "#include <stdlib.h>\n"
        "static void leaf(void) { free(0); }\n"
        "static void mid2(void) { leaf(); }\n"
        "static void mid1(void) { mid2(); }\n"
        "// rtguard: critical\n"
        "void *a(void *x) { mid1(); return 0; }\n"
        "// rtguard: critical\n"
        "void *b(void *x) { leaf(); return 0; }\n")
    [(call, rule, chain)] = analyze(parse(str(src)), RULES).findings
    assert (rule["id"], chain) == ("RT-1", ["b", "leaf"])


# --- several files checked as one program --------------------------------

MULTIFILE = Path(__file__).resolve().parent / "multifile"
MULTIFILE_ARGS = [f"-I{MULTIFILE / 'include'}"]


def program(paths, extra_args=MULTIFILE_ARGS):
    tus = [parse(str(p), extra_args) for p in paths]
    for tu in tus:
        assert [d for d in tu.diagnostics if d.severity >= d.Error] == []
    return analyze_program(tus, RULES)


def test_files_checked_together_follow_calls_across_files():
    paths = sorted(MULTIFILE.glob("*.c"))
    result = program(paths)
    want = set()
    for path in paths:
        want |= {(path.name, rule, line) for rule, line in expected(path)[0]}
    got = {(Path(call.location.file.name).name, rule["id"], call.location.line)
           for call, rule, _ in result.findings}
    assert got == want
    assert result.notes == []
    chains = {rule["id"]: chain for _, rule, chain in result.findings}
    assert chains["RT-2"] == ["control_loop", "log_status"]
    assert chains["RT-4"] == ["control_loop", "pong", "ping"]


def test_thread_function_in_a_file_not_given_gets_a_note():
    result = program([MULTIFILE / "main.c"])
    assert result.findings == []
    [(call, message, _)] = result.notes
    assert call.location.line == 12 and "'control_loop'" in message


def test_cpp_methods_followed_across_files(tmp_path):
    (tmp_path / "motor.hpp").write_text(
        "struct Motor { void step(); };\n")
    (tmp_path / "motor.cpp").write_text(
        '#include <cstdio>\n#include "motor.hpp"\n'
        'void Motor::step() { std::puts("x"); }\n')
    (tmp_path / "main.cpp").write_text(
        '#include "motor.hpp"\n// rtguard: critical\n'
        'void *run(void *) { Motor m; m.step(); return nullptr; }\n')
    result = program([tmp_path / "main.cpp", tmp_path / "motor.cpp"], [])
    [(call, rule, chain)] = result.findings
    assert (rule["id"], call.location.line, chain) == ("RT-2", 3, ["run", "step"])


# --- C++ standard-library rules (CPP-1 to CPP-5) ---------------------------

def findings_in(name, extra_args=()):
    tu = parse(str(CASES / name), extra_args)
    assert [d for d in tu.diagnostics if d.severity >= d.Error] == []
    return analyze(tu, RULES).findings


def by_line(findings):
    return {call.location.line: (rule["id"], display_name(call), chain)
            for call, rule, chain in findings}


@pytest.mark.parametrize("name, line, rule, shown, chain", [
    ("cpp_lock.cpp", 30, "CPP-1", "std::lock_guard", ["control", "update_state"]),
    ("cpp_lock.cpp", 36, "CPP-1", "std::mutex::lock", ["control", "lock_any"]),
    ("cpp_lock.cpp", 53, "CPP-1", "std::mutex::lock", ["control"]),
    ("cpp_sleep.cpp", 11, "CPP-2", "std::this_thread::sleep_for", ["control", "pause_briefly"]),
    ("cpp_join.cpp", 9, "CPP-3", "std::thread::join", ["control", "stop_worker"]),
    ("cpp_condvar.cpp", 14, "CPP-4", "std::condition_variable::wait", ["control", "wait_ready"]),
    ("cpp_condvar.cpp", 19, "CPP-4", "std::condition_variable::wait", ["control", "wait_on"]),
    ("cpp_stream.cpp", 23, "CPP-5", "std::cout <<", ["control", "report"]),
    ("cpp_stream.cpp", 39, "CPP-5", "std::cout.flush()", ["control"]),
])
def test_cpp_rule_names_the_operation_and_its_call_path(name, line, rule, shown, chain):
    assert by_line(findings_in(name))[line] == (rule, shown, chain)


def test_stream_chain_is_one_finding():
    # std::cout << 1 << ' ' << 2.5 << std::endl is four operator<< calls.
    on_line = [f for f in findings_in("cpp_stream.cpp") if f[0].location.line == 35]
    assert [(rule["id"], display_name(call)) for call, rule, _ in on_line] == [
        ("CPP-5", "std::cout <<")]


def test_timed_and_try_operations_are_not_reported():
    source = (CASES / "cpp_lock.cpp").read_text(encoding="utf-8").splitlines()
    unbounded = ("try_lock", "defer_lock", "try_to_lock", "microseconds",
                 "now()", "empty;", "std::move", "adopt_lock")
    quiet = {n for n, line in enumerate(source, start=1)
             if any(word in line for word in unbounded) and "expect" not in line
             and "{" not in line}
    assert len(quiet) == 14  # lines 63, 66-70, 75-80, 82, 85
    lines = {call.location.line for call, _, _ in findings_in("cpp_lock.cpp")}
    assert lines.isdisjoint(quiet)
    lines = {call.location.line for call, _, _ in findings_in("cpp_condvar.cpp")}
    assert lines.isdisjoint({43, 44, 45, 46})  # wait_for(), wait_until()


def test_several_std_operations_on_one_line(tmp_path):
    src = tmp_path / "one_line.cpp"
    src.write_text(
        "#include <iostream>\n#include <mutex>\nstd::mutex m;\n"
        "// rtguard: critical\nvoid *t(void *) {\n"
        "    std::lock_guard<std::mutex> g(m); std::cout << 1 << 2 << std::endl; m.try_lock();\n"
        "    return nullptr;\n}\n")
    findings = analyze(parse(str(src)), RULES).findings
    assert [(c.location.line, r["id"], display_name(c)) for c, r, _ in findings] == [
        (6, "CPP-1", "std::lock_guard"), (6, "CPP-5", "std::cout <<")]


def test_jthread_join_in_cxx20(tmp_path):
    src = tmp_path / "jthread.cpp"
    src.write_text("#include <thread>\nstatic void noop() {}\n// rtguard: critical\n"
                   "void *t(void *) { std::jthread w(noop); w.join(); return nullptr; }\n")
    # QNX 8.0's libc++ only has std::jthread with its experimental library.
    tu = parse(str(src), ["-std=c++20", "-D_LIBCPP_ENABLE_EXPERIMENTAL"])
    assert [d for d in tu.diagnostics if d.severity >= d.Error] == []
    [(call, rule, _)] = analyze(tu, RULES).findings
    assert (rule["id"], display_name(call)) == ("CPP-3", "std::jthread::join")


def test_c_rules_only_match_c_functions():
    # std::this_thread::sleep_for is not a C function called sleep_for, and
    # SpinLock::lock is not std::mutex::lock.
    from rtguard.cxx import is_c_function, qualified_name
    tu = parse(str(CASES / "cpp_lock.cpp"))
    methods = {qualified_name(n) for n in tu.cursor.walk_preorder()
               if n.kind.name == "CXX_METHOD" and n.location.file
               and n.location.file.name == tu.spelling}
    assert "SpinLock::lock" in methods
    assert not any(is_c_function(n) for n in tu.cursor.walk_preorder()
                   if n.kind.name == "CXX_METHOD")


def test_lambda_thread_call_path():
    findings = findings_in("thread_functions.cpp")
    paths = {call.location.line: chain for call, _, chain in findings}
    assert paths[7] == ["lambda", "helper"]
    assert paths[20] == ["lambda"]
    assert paths[8] == ["worker"]


def test_cpp_lock_wrapper_on_own_mutex_gets_a_note():
    tu = parse(str(CASES / "cpp_lock_wrappers.cpp"))
    notes = {call.location.line: message for call, message, _ in analyze(tu, RULES).notes}
    assert "'std::lock_guard' locks 'SpinLock', not a standard mutex" in notes[20]
    assert "'std::lock' locks 'SpinLock', 'SpinLock'" in notes[24]
