"""Load rules.yaml and match calls against it."""
from dataclasses import dataclass

import yaml
from clang.cindex import CursorKind

from rtguard.cxx import in_std, parameter_types, qualified_name, stream_written

# C++ expressions a rule can list under `expressions`.
EXPRESSION_KINDS = {CursorKind.CXX_NEW_EXPR: "new",
                    CursorKind.CXX_DELETE_EXPR: "delete"}


@dataclass(frozen=True)
class RuleSet:
    rules: list               # the rule dicts, as written in rules.yaml
    no_kernel_calls: frozenset

    def by_id(self, rule_id):
        return next(rule for rule in self.rules if rule["id"] == rule_id)

    def for_function(self, name):
        """Return the name-matched rule for a QNX API function, or None.

        Rules checked in code (`check: custom`) never match by name.
        """
        for rule in self.rules:
            if rule.get("check") != "custom" and name in rule["functions"]:
                return rule
        return None

    def for_cxx(self, target):
        """Return the rule for a call to a C++ standard-library function,
        given the declaration it resolves to, or None.

        The overload matters: std::unique_lock's constructor locks when given
        a mutex, but not with std::defer_lock or a timeout.
        """
        name = qualified_name(target)
        params = parameter_types(target)
        if target.kind == CursorKind.CONSTRUCTOR and not params:
            return None  # a default-constructed lock holds no mutex
        for rule in self.rules:
            if name not in rule.get("cxx_functions", ()):
                continue
            skip = rule.get("skip_overloads_with", ())
            if any(word in param for param in params for word in skip):
                return None
            return rule
        return None

    def for_stream(self):
        """The rule for output to std::cout and the other standard streams."""
        return next(rule for rule in self.rules if rule.get("check") == "stream")

    def for_expression(self, cursor):
        """Return the rule for a C++ new/delete expression, or None."""
        name = EXPRESSION_KINDS.get(cursor.kind)
        if name is None or is_placement_new(cursor):
            return None
        for rule in self.rules:
            if name in rule.get("expressions", ()):
                return rule
        return None

    def timeout_functions(self):
        """Map each call TimerTimeout() can bound (QNX-1 to QNX-3) to the
        _NTO_TIMEOUT_* flags it needs, one per state the call can block in."""
        return {name: frozenset(rule["timeout_flags"]) for rule in self.rules
                if rule.get("timer_timeout") for name in rule["functions"]}


def load(path):
    """Return the RuleSet in path."""
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return RuleSet(data["rules"], frozenset(data.get("no_kernel_calls", ())))


def is_placement_new(cursor):
    """True for `new (buf) T`, which constructs in place and allocates nothing.

    `new (std::nothrow) T` still allocates and is not placement new, and
    neither is `new (int)`, whose parentheses hold the type.
    """
    if cursor.kind != CursorKind.CXX_NEW_EXPR:
        return False
    tokens = [t.spelling for t in cursor.get_tokens()]
    if tokens[:1] == ["::"]:
        tokens = tokens[1:]  # ::new (buf) T
    if len(tokens) < 3 or tokens[1] != "(":
        return False
    depth = 0
    for end, token in enumerate(tokens[1:], start=1):
        depth += {"(": 1, ")": -1}.get(token, 0)
        if depth == 0:
            break
    else:
        return False
    placement = tokens[2:end]
    rest = tokens[end + 1:]
    # `new (int)` and `new (int)(5)` put the type in parentheses: no type
    # follows, so the parentheses are not placement arguments.
    if not rest or rest[0] in ("(", "["):
        return False
    return "nothrow" not in placement


def display_name(cursor):
    """The name a warning shows for a call or a new/delete expression:
    `malloc`, `new[]`, `std::mutex::lock`, `std::lock_guard` (a
    constructor), `std::cout <<`."""
    if cursor.kind in EXPRESSION_KINDS:
        tokens = [t.spelling for t in cursor.get_tokens()][:3]
        array = cursor.kind == CursorKind.CXX_DELETE_EXPR and tokens[1:3] == ["[", "]"]
        return EXPRESSION_KINDS[cursor.kind] + ("[]" if array else "")
    target = cursor.referenced
    stream = stream_written(cursor, target)
    if stream is not None and stream[0] == "standard":
        if cursor.spelling == "operator<<":
            return f"{stream[1]} <<"
        return f"{stream[1]}.{cursor.spelling}()"
    if target is not None and in_std(target):
        name = qualified_name(target)
        if target.kind == CursorKind.CONSTRUCTOR:
            name = name.rsplit("::", 1)[0]
        return name
    if not cursor.spelling:  # a call whose target depends on a template parameter
        tokens = [t.spelling for t in cursor.get_tokens()]
        if "(" in tokens and tokens.index("(") > 0:
            return tokens[tokens.index("(") - 1]
    return cursor.spelling
