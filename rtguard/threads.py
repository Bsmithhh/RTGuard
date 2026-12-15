"""Find critical threads: pthread_create targets using SCHED_FIFO/SCHED_RR,
or functions marked with a `// rtguard: critical` comment. The same pass finds
real-time policies that QNX ignores (QNX-8)."""
from dataclasses import dataclass, field

from clang.cindex import CursorKind

from rtguard.callgraph import FUNCTION_KINDS, find_definition

RT_POLICIES = ("SCHED_FIFO", "SCHED_RR")
MARKER = "rtguard: critical"


@dataclass
class Threads:
    critical: list          # function definitions that run as critical threads
    ignored_policies: list  # pthread_attr_setschedpolicy calls QNX ignores (QNX-8)
    undefined: list = field(default_factory=list)  # (pthread_create call, function)
                            # for critical threads whose function has no definition
    unresolved: list = field(default_factory=list)  # (pthread_create call, text)
                            # for critical threads started through a variable or
                            # another expression that is not a function or lambda


def main_file_nodes(tu):
    """Every cursor in tu's main file. Included headers are skipped whole,
    which matters for C++ files that include the standard library."""
    for top in tu.cursor.get_children():
        loc = top.location
        if loc.file is not None and loc.file.name == tu.spelling:
            yield from top.walk_preorder()


def scan(tu, index=None):
    """Scan the main file of tu once and return its Threads.

    index, from callgraph.definitions(), finds thread functions defined in
    other files.
    """
    with open(tu.spelling, "rb") as f:
        src = f.read()  # bytes: libclang offsets count bytes, not characters
    lines = src.decode("utf-8", "replace").splitlines()

    marked = []
    rt_policy_calls = []   # (call, attr) for SCHED_FIFO/SCHED_RR policies
    explicit_attrs = set()
    creates = []           # (call, attr, function) for each pthread_create
    for node in main_file_nodes(tu):
        if node.kind == CursorKind.FUNCTION_DECL and node.is_definition():
            if is_marked(lines, node.extent.start.line):
                marked.append(node)
        elif node.kind == CursorKind.CALL_EXPR:
            args = list(node.get_arguments())
            if node.spelling == "pthread_attr_setschedpolicy" and len(args) >= 2:
                if text(src, args[1]) in RT_POLICIES:
                    rt_policy_calls.append((node, first_ref(args[0])))
            elif node.spelling == "pthread_attr_setinheritsched" and len(args) >= 2:
                attr = first_ref(args[0])
                if attr is not None and text(src, args[1]) == "PTHREAD_EXPLICIT_SCHED":
                    explicit_attrs.add(attr)
            elif node.spelling == "pthread_create" and len(args) >= 3:
                creates.append((node, first_ref(args[1]), thread_function(args[2]),
                                text(src, args[2])))

    rt_attrs = {attr for _call, attr in rt_policy_calls if attr is not None}
    critical = list(marked)
    undefined, unresolved = [], []
    for call, attr, func, written in creates:
        if attr not in rt_attrs:
            continue
        if func is None:
            unresolved.append((call, written))
            continue
        definition = func if func.kind == CursorKind.LAMBDA_EXPR else find_definition(func, index)
        if definition is None:
            undefined.append((call, func))
        elif definition not in critical:
            critical.append(definition)
    ignored = [call for call, attr in rt_policy_calls if attr not in explicit_attrs]
    return Threads(critical, ignored, undefined, unresolved)


def is_marked(lines, line):
    """True if the nearest non-blank line above `line` has the marker comment."""
    i = line - 2
    while i >= 0 and not lines[i].strip():
        i -= 1
    return i >= 0 and MARKER in lines[i]


def text(src, cursor):
    """The source text of cursor as written (before macro expansion);
    src is the file's bytes."""
    extent = cursor.extent
    return src[extent.start.offset:extent.end.offset].decode("utf-8", "replace").strip()


# Expressions that wrap a function name without changing which function it
# is: implicit conversions, parentheses, casts, and &.
WRAPPER_KINDS = (CursorKind.UNEXPOSED_EXPR, CursorKind.PAREN_EXPR,
                 CursorKind.CSTYLE_CAST_EXPR, CursorKind.CXX_STATIC_CAST_EXPR,
                 CursorKind.CXX_REINTERPRET_CAST_EXPR, CursorKind.UNARY_OPERATOR)


def thread_function(arg):
    """The function a pthread_create() argument names: a function (through
    casts and &), or a lambda. None for anything else, such as a variable
    holding a function pointer."""
    node = arg
    while node is not None:
        if node.kind in WRAPPER_KINDS:
            children = [c for c in node.get_children() if c.kind != CursorKind.TYPE_REF]
            node = children[-1] if children else None
        elif is_conversion(node) or node.kind == CursorKind.MEMBER_REF_EXPR:
            # A lambda becomes a function pointer through its conversion
            # operator: lambda.operator void *(*)(void *)().
            node = next(node.get_children(), None)
        else:
            break
    if node is None:
        return None
    if node.kind == CursorKind.LAMBDA_EXPR:
        return node
    if node.kind == CursorKind.DECL_REF_EXPR and node.referenced is not None:
        if node.referenced.kind in FUNCTION_KINDS:
            return node.referenced
    return None


def is_conversion(node):
    return (node.kind == CursorKind.CALL_EXPR and node.referenced is not None and
            node.referenced.kind == CursorKind.CONVERSION_FUNCTION)


def first_ref(cursor):
    """Return what the first DECL_REF_EXPR inside cursor refers to, or None."""
    for node in cursor.walk_preorder():
        if node.kind == CursorKind.DECL_REF_EXPR:
            return node.referenced
    return None
