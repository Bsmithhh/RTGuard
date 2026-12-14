"""Run every RTGuard check on one file and return the findings."""
from pathlib import Path

from rtguard.parse import parse
from rtguard.threads import find_critical, find_ignored_policies
from rtguard.callgraph import (reachable_calls, find_setup_in_loops,
                               find_disarmed_timeouts, find_protected_calls)
from rtguard.rules import load, match

RULES_PATH = Path(__file__).resolve().parent.parent / "rules.yaml"

# Rules that TimerTimeout() right before the call can bound.
TIMEOUT_RULES = ("QNX-1", "QNX-2", "QNX-3")


def errors(tu):
    """Return the clang diagnostics in tu that are errors or worse."""
    return [d for d in tu.diagnostics if d.severity >= d.Error]


def check_tu(tu, rules):
    """Return (call, rule, chain) findings for a file, sorted by position.

    chain is the call path from a critical function, or None for checks
    that look only at one function (QNX-6, QNX-7, QNX-8).
    """
    by_id = {rule["id"]: rule for rule in rules}
    findings = []

    for call in find_ignored_policies(tu):
        findings.append((call, by_id["QNX-8"], None))

    for func in find_critical(tu):
        for call in find_setup_in_loops(func):
            findings.append((call, by_id["QNX-7"], None))
        for call in find_disarmed_timeouts(func):
            findings.append((call, by_id["QNX-6"], None))
        protected = find_protected_calls(func)
        for call, chain in reachable_calls(func):
            rule = match(call, rules)
            if rule and not (rule["id"] in TIMEOUT_RULES and call in protected):
                findings.append((call, rule, chain))

    # Two critical threads sharing a helper reach the same call twice.
    unique = {}
    for call, rule, chain in findings:
        loc = call.location
        key = (loc.file.name, loc.line, loc.column, rule["id"])
        unique.setdefault(key, (call, rule, chain))
    return [unique[key] for key in sorted(unique)]


def check_file(path, rules=None):
    """Parse path and return its (call, rule, chain) findings."""
    if rules is None:
        rules = load(RULES_PATH)
    return check_tu(parse(path), rules)
