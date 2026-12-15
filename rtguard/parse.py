"""Parse C/C++ files with libclang against the QNX 8.0 headers."""
import os

from clang.cindex import Index

DEFAULT_QNX_TARGET = "~/qnx800/target/qnx"

# Parse as QNX on aarch64, not as the host: with the host triple, libc++
# takes its macOS or Linux code paths and fails to parse.
TARGET = "aarch64-unknown-nto-qnx8.0.0"
CXX_EXTENSIONS = (".cpp", ".cc", ".cxx", ".c++", ".C", ".hpp", ".hh", ".hxx", ".h++")


def qnx_include(qnx_target=None):
    """Return the QNX header directory.

    The QNX target directory is, in order: the qnx_target argument (the
    --qnx-target option), $QNX_TARGET (set by qnxsdp-env.sh), or ~/qnx800/target/qnx.
    """
    target = qnx_target or os.environ.get("QNX_TARGET") or DEFAULT_QNX_TARGET
    return os.path.join(os.path.expanduser(target), "usr", "include")


QNX_INC = qnx_include()


def is_cplusplus(path):
    return str(path).endswith(CXX_EXTENSIONS)


def qnx_args(include, cplusplus=False):
    """Clang arguments that make it see a file the way qcc does."""
    args = [f"--target={TARGET}", "-nostdinc", "-D__QNXNTO__", "-D__QNX__",
            "-D__aarch64__", "-D__LITTLEENDIAN__", "-Wno-pragma-pack"]
    if cplusplus:
        # QNX's libc++ goes before the C headers, which its wrappers include.
        # QNX_LIBM_BUILTINS: libc++'s QNX patch otherwise calls ::isinf() and
        # ::isnan(), which QNX's <math.h> only provides as macros.
        args += ["-nostdinc++", f"-isystem{os.path.join(include, 'c++', 'v1')}",
                 "-DQNX_LIBM_BUILTINS"]
    return args + [f"-isystem{include}"]


def parse(path, extra_args=(), include=None):
    """Return a libclang TranslationUnit for path.

    extra_args come first, so a project's -I directories are searched
    before the QNX headers.
    """
    args = list(extra_args) + qnx_args(include or QNX_INC, is_cplusplus(path))
    return Index.create().parse(str(path), args=args)
