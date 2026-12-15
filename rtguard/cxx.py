"""C++ standard-library calls: qualified names, overload selection, and which
stream an output operation writes to.

Calls are matched by the declaration they resolve to, never by name alone:
a user class with a lock() method is not std::mutex. RTGuard does not walk
into libc++'s implementation; it matches the public operation a call names.
"""
from clang.cindex import CursorKind, TypeKind

# Wrappers libclang puts around an expression without changing what it is.
TRANSPARENT_KINDS = (CursorKind.UNEXPOSED_EXPR, CursorKind.PAREN_EXPR)

# Standard streams that write to standard output or standard error.
STANDARD_STREAMS = ("std::cout", "std::cerr", "std::clog",
                    "std::wcout", "std::wcerr", "std::wclog")
# Other output streams: they may write to a file or, through a reference,
# to standard output, so RTGuard notes them instead of deciding.
OTHER_OUTPUT_STREAMS = ("std::basic_ostream", "std::basic_iostream",
                        "std::basic_ofstream", "std::basic_fstream")
# Output operations on a std::basic_ostream.
OUTPUT_OPERATIONS = ("operator<<", "put", "write", "flush")

# The standard mutex types. A lock wrapper (std::lock_guard<M>) or
# std::lock() only waits the way CPP-1 describes when it locks one of these;
# with a mutex class of your own, it is that class's lock() that runs.
STANDARD_MUTEXES = ("std::mutex", "std::recursive_mutex", "std::timed_mutex",
                    "std::recursive_timed_mutex", "std::shared_mutex",
                    "std::shared_timed_mutex")
LOCK_WRAPPERS = ("std::lock_guard", "std::unique_lock", "std::scoped_lock",
                 "std::shared_lock")
# Standard types whose operator() calls a function they hold.
CALLABLE_WRAPPERS = ("std::function", "std::move_only_function", "std::packaged_task")


def qualified_name(cursor):
    """`std::mutex::lock` for a declaration; libc++'s inline ABI namespace
    (std::__2) and template arguments are left out. Constructors are named
    after their class: `std::lock_guard::lock_guard`."""
    parts = []
    while cursor is not None and cursor.kind != CursorKind.TRANSLATION_UNIT:
        if cursor.kind == CursorKind.LINKAGE_SPEC:
            pass
        elif cursor.kind == CursorKind.NAMESPACE and cursor.spelling.startswith("__"):
            pass  # an implementation namespace such as libc++'s std::__2
        else:
            parts.append(cursor.spelling)
        cursor = cursor.semantic_parent
    return "::".join(reversed(parts))


def in_std(cursor):
    return qualified_name(cursor).startswith("std::")


def is_c_function(cursor):
    """True for a function at global scope or in an extern "C" block: the
    C and QNX APIs. A std:: function with the same name is not one."""
    parent = cursor.semantic_parent
    return (cursor.kind == CursorKind.FUNCTION_DECL and parent is not None and
            parent.kind in (CursorKind.TRANSLATION_UNIT, CursorKind.LINKAGE_SPEC))


def parameter_types(cursor):
    return [arg.type.spelling for arg in cursor.get_arguments()]


def strip(expr):
    while expr is not None and expr.kind in TRANSPARENT_KINDS:
        expr = next(expr.get_children(), None)
    return expr


def object_of(call):
    """The object a member call is made on (`m` in `m.lock()`), or the left
    operand of an operator call (`std::cout` in `std::cout << x`)."""
    first = next(call.get_children(), None)
    if first is None:
        return None
    if first.kind == CursorKind.MEMBER_REF_EXPR:
        first = next(first.get_children(), None)  # None for an implicit this
    return strip(first)


def is_dependent(call):
    """True for a call inside a template whose target depends on a template
    parameter (`x.lock()` with `x` of type `M`): Clang cannot resolve it."""
    return call.referenced is None and call.type.kind == TypeKind.DEPENDENT


def stream_written(call, target):
    """For an output operation, return what it writes to:

    - ("standard", "std::cout") for std::cout, std::cerr, std::clog and
      their wide versions;
    - ("unknown", type) for a std::ostream, std::iostream, std::ofstream or
      std::fstream (a std::ostream& parameter, say): it may be standard
      output or a file, so RTGuard notes it instead of deciding;
    - None for anything else: string streams, a user's own stream class,
      and the outer links of a chain (`a << b << c` is reported once, at
      the call on `a`).

    `std::cout << x` counts even when operator<< is your own overload for
    your own type, because it still writes to std::cout.
    """
    if call.spelling not in OUTPUT_OPERATIONS:
        return None
    if call.spelling != "operator<<" and (target is None or
                                          not qualified_name(target).startswith("std::basic_ostream::")):
        return None  # put/write/flush must be std::basic_ostream's own
    stream = object_of(call)
    if stream is None:
        return None
    if stream.kind == CursorKind.CALL_EXPR and stream.spelling in OUTPUT_OPERATIONS:
        return None  # a link in a chain; the innermost call is the one reported
    if stream.kind == CursorKind.DECL_REF_EXPR and stream.referenced is not None:
        name = qualified_name(stream.referenced)
        if name in STANDARD_STREAMS:
            return ("standard", name)
    declaration = stream.type.get_canonical().get_declaration()
    if declaration.kind == CursorKind.NO_DECL_FOUND:
        return None
    type_name = qualified_name(declaration)
    if type_name in OTHER_OUTPUT_STREAMS:
        return ("unknown", stream.type.spelling)
    return None  # a string stream, or a stream class of your own


def is_standard_mutex(declaration):
    """True for a standard mutex type, or a class derived from one."""
    if declaration is None or declaration.kind == CursorKind.NO_DECL_FOUND:
        return False
    if qualified_name(declaration) in STANDARD_MUTEXES:
        return True
    return any(is_standard_mutex(child.type.get_canonical().get_declaration())
               for child in declaration.get_children()
               if child.kind == CursorKind.CXX_BASE_SPECIFIER)


def locked_types(call, target):
    """The declarations of the mutex types a lock wrapper or std::lock()
    locks: the constructor's or std::lock()'s arguments, or for
    std::unique_lock<M>::lock() the M. None for a mutex's own lock(), which
    needs no check."""
    name = qualified_name(target)
    owner = name.rsplit("::", 1)[0]
    if name == "std::lock" or (owner in LOCK_WRAPPERS and
                               target.kind == CursorKind.CONSTRUCTOR):
        return [arg.type.get_canonical().get_declaration()
                for arg in call.get_arguments()]
    if owner in LOCK_WRAPPERS:
        lock = object_of(call)
        if lock is None:
            return []
        lock_type = lock.type.get_canonical()
        if lock_type.get_num_template_arguments() < 1:
            return []
        return [lock_type.get_template_argument_type(0).get_declaration()]
    return None


def calls_held_function(target):
    """True for operator() on std::function and the like, which RTGuard
    cannot follow into the function it holds."""
    return (target.spelling == "operator()" and
            qualified_name(target.semantic_parent) in CALLABLE_WRAPPERS)
