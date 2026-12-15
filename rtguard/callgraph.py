"""Walk the functions reachable from a critical function, and the per-function
analyses: which calls TimerTimeout() protects (QNX-1 to 3), which calls use up
a timeout (QNX-6), and which calls sit inside loops (QNX-7)."""
import os
import re
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache

from clang.cindex import CursorKind

from rtguard.cxx import is_c_function

CALL_KINDS = (CursorKind.CALL_EXPR, CursorKind.CXX_NEW_EXPR, CursorKind.CXX_DELETE_EXPR)
LOOP_KINDS = (CursorKind.WHILE_STMT, CursorKind.FOR_STMT, CursorKind.DO_STMT,
              CursorKind.CXX_FOR_RANGE_STMT)
FUNCTION_KINDS = (CursorKind.FUNCTION_DECL, CursorKind.CXX_METHOD,
                  CursorKind.FUNCTION_TEMPLATE, CursorKind.CONSTRUCTOR,
                  CursorKind.DESTRUCTOR, CursorKind.CONVERSION_FUNCTION)
TIMER_TIMEOUT = ("TimerTimeout", "TimerTimeout_r")

# How a call was resolved (see resolve()).
API = "api"            # a function declared in the QNX headers
LOCAL = "local"        # defined in one of the files checked: followed
VIRTUAL = "virtual"    # virtual method: its static target is followed, overrides are not
EXTERNAL = "external"  # declared outside the QNX headers, defined in no file checked
INDIRECT = "indirect"  # through a function pointer or another expression
IMPLICIT = "implicit"  # compiler-provided constructor etc.; nothing to follow
EXPRESSION = "expression"  # C++ new/delete


@lru_cache(maxsize=None)
def is_under(path, root):
    path, root = os.path.realpath(path), os.path.realpath(root)
    return os.path.commonpath([path, root]) == root


def declared_in(cursor, include):
    loc = cursor.location
    return loc.file is not None and is_under(loc.file.name, include)


# Declarations that can contain function definitions.
SCOPE_KINDS = (CursorKind.NAMESPACE, CursorKind.CLASS_DECL, CursorKind.STRUCT_DECL,
               CursorKind.UNION_DECL, CursorKind.CLASS_TEMPLATE,
               CursorKind.CLASS_TEMPLATE_PARTIAL_SPECIALIZATION,
               CursorKind.LINKAGE_SPEC, CursorKind.UNEXPOSED_DECL)


def definitions(tus, include):
    """Map the USR of each function defined in tus, outside the QNX headers,
    to its definition. This lets a call in one file be followed into the
    file that defines the function. A static function's USR includes its
    file name, so statics with the same name in two files stay apart."""
    found = {}

    def visit(cursor):
        for child in cursor.get_children():
            loc = child.location
            if loc.file is None or is_under(loc.file.name, include):
                continue
            if child.kind in FUNCTION_KINDS and child.is_definition():
                found.setdefault(child.get_usr(), child)
            elif child.kind in SCOPE_KINDS:
                visit(child)

    for tu in tus:
        visit(tu.cursor)
    return found


def find_definition(decl, index=None):
    """The definition of a function declaration: in its own file, else in
    index (from definitions()), else None."""
    definition = decl.get_definition()
    if definition is None and index:
        definition = index.get(decl.get_usr())
    return definition


def resolve(call, include, index=None):
    """Return (kind, target) for a call; target is the definition to follow
    (LOCAL, VIRTUAL), the API's declaration (API, EXTERNAL), or None.
    index, from definitions(), finds definitions in other files."""
    if call.kind != CursorKind.CALL_EXPR:
        return EXPRESSION, None
    ref = call.referenced
    if ref is None or ref.kind not in FUNCTION_KINDS:
        return INDIRECT, ref
    definition = find_definition(ref, index)
    local = definition is not None and not declared_in(definition, include)
    if ref.kind == CursorKind.CXX_METHOD and ref.is_virtual_method():
        return VIRTUAL, definition if local else None
    if local:
        return LOCAL, definition
    if declared_in(ref.canonical, include):
        return API, ref
    if ref.kind in (CursorKind.CONSTRUCTOR, CursorKind.DESTRUCTOR,
                    CursorKind.CONVERSION_FUNCTION):
        return IMPLICIT, None
    return EXTERNAL, ref


def api_name(call, include):
    """The QNX API a call resolves to, or None if it is not a QNX API call."""
    kind, target = resolve(call, include)
    if kind == API and is_c_function(target):
        return target.spelling
    return None


def calls_in(func):
    """Calls and new/delete expressions in func's body, in source order."""
    return [n for n in func.walk_preorder() if n.kind in CALL_KINDS]


@dataclass
class Graph:
    """The functions reachable from a critical function."""
    root: object
    functions: list = field(default_factory=list)   # breadth-first order
    calls: dict = field(default_factory=dict)       # function -> [(call, kind, target)]
    parent: dict = field(default_factory=dict)      # function -> caller, root -> None
    chains: dict = field(default_factory=dict)      # memo for chain()

    def chain(self, func):
        """Function names from the root down to func: a shortest call path."""
        missing = []  # func and its callers up to the first one already known
        node = func
        while node is not None and node not in self.chains:
            missing.append(node)
            node = self.parent[node]
        above = self.chains[node] if node is not None else []
        for node in reversed(missing):
            above = self.chains[node] = above + [node.spelling or "lambda"]
        return self.chains[func]


def reach(func, include, index=None):
    """Return the Graph of functions reachable from func.

    Calls are followed into functions defined in the files checked (index,
    from definitions(), holds those in other files). Each function is
    visited once, so recursion and cycles terminate.
    """
    graph = Graph(func, parent={func: None})
    todo = deque([func])
    while todo:
        current = todo.popleft()
        graph.functions.append(current)
        resolved = []
        for call in calls_in(current):
            kind, target = resolve(call, include, index)
            resolved.append((call, kind, target))
            if kind in (LOCAL, VIRTUAL) and target is not None and target not in graph.parent:
                graph.parent[target] = current
                todo.append(target)
        graph.calls[current] = resolved
    return graph


def calls_in_loops(func):
    """Return the set of calls inside a loop in func."""
    inside = set()
    for node in func.walk_preorder():
        if node.kind in LOOP_KINDS:
            inside.update(n for n in node.walk_preorder() if n.kind in CALL_KINDS)
    return inside


def evaluation_order(node):
    """Calls under node in roughly the order they run: a call's arguments
    before the call itself, statements and operands left to right."""
    order = []
    for child in node.get_children():
        order.extend(evaluation_order(child))
    if node.kind in CALL_KINDS:
        order.append(node)
    return order


def arming_call(stmt):
    """The TimerTimeout() call that stmt ends by arming, or None:
    `TimerTimeout(...);`, `r = TimerTimeout(...);`, `int r = TimerTimeout(...);`,
    or `if (TimerTimeout(...) == -1) { ...error handling... }`."""
    if stmt.kind == CursorKind.IF_STMT:
        stmt = next(stmt.get_children(), None)  # the condition
        if stmt is None:
            return None
    elif stmt.kind in LOOP_KINDS or stmt.kind in (CursorKind.SWITCH_STMT,
                                                    CursorKind.COMPOUND_STMT):
        return None
    calls = evaluation_order(stmt)
    if calls and calls[-1].spelling in TIMER_TIMEOUT:
        return calls[-1]
    return None


@lru_cache(maxsize=None)
def _source(path):
    with open(path, "rb") as f:
        return f.read()


def timeout_flags(arming):
    """The _NTO_TIMEOUT_* flags a TimerTimeout() call sets, or None if its
    flags argument is not written as those constants (a variable, say)."""
    args = list(arming.get_arguments())
    if len(args) < 2:
        return None
    extent = args[1].extent
    if extent.start.file is None:
        return None
    text = _source(extent.start.file.name)[extent.start.offset:extent.end.offset]
    text = text.decode("utf-8", "replace")
    if not re.fullmatch(r"[\s()|]*(_NTO_TIMEOUT_\w+[\s()|]*)+", text):
        return None
    return frozenset(re.findall(r"_NTO_TIMEOUT_\w+", text))


# Statements that control can reach without passing the statement above
# them (case and goto labels), or that leave the block (jumps).
BARRIER_KINDS = (CursorKind.CASE_STMT, CursorKind.DEFAULT_STMT, CursorKind.LABEL_STMT,
                 CursorKind.BREAK_STMT, CursorKind.CONTINUE_STMT,
                 CursorKind.RETURN_STMT, CursorKind.GOTO_STMT)


def timeout_effects(func, rules, include):
    """Return (protected, consumers) for the TimerTimeout() calls in func.

    TimerTimeout() applies to the thread's next kernel call, whether or not
    that call blocks. Starting from a statement that arms it, the following
    statements in the same block are searched for the first call that is not
    known to be free of kernel calls.

    - If that call is one TimerTimeout() can bound (QNX-1 to 3), the flags
      cover every state it can block in (MsgSend() needs both
      _NTO_TIMEOUT_SEND and _NTO_TIMEOUT_REPLY), and it is not inside a
      loop, it is protected. In a loop only the first iteration would be
      bounded, so it is not. Flags given as a variable are not checked.
    - Otherwise that call uses up the timeout (QNX-6), unless it re-arms it.

    A TimerTimeout() inside an if-branch or a loop body arms nothing after
    that branch or body, because only statements in its own block are
    searched. The search also stops at a case or goto label, which control
    can reach without arming, and at break, continue, return and goto. For
    `if (TimerTimeout(...) == -1) {...}`, the if's own body is treated as
    error handling that runs only when arming failed.
    """
    timeout_functions = rules.timeout_functions()

    def harmless(call):
        return api_name(call, include) in rules.no_kernel_calls

    protected, consumers = set(), []
    for block in func.walk_preorder():
        if block.kind != CursorKind.COMPOUND_STMT:
            continue
        stmts = list(block.get_children())
        for i, stmt in enumerate(stmts):
            arming = arming_call(stmt)
            if arming is None:
                continue
            for later in stmts[i + 1:]:
                if later.kind in BARRIER_KINDS:
                    break
                calls = [c for c in evaluation_order(later) if not harmless(c)]
                if not calls:
                    continue
                first = calls[0]
                if first.spelling in TIMER_TIMEOUT:
                    break  # re-armed; that statement is analysed on its own
                needed = timeout_functions.get(api_name(first, include))
                if needed is not None:
                    flags = timeout_flags(arming)
                    covered = flags is None or needed <= flags
                    if covered and first not in calls_in_loops(later):
                        protected.add(first)
                else:
                    consumers.append(first)
                break
    return protected, consumers
