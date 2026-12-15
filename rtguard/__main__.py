"""Command line: python -m rtguard [options] <file> [<file> ...]

The files are checked as one program: a call into a function defined in
another of the files is followed into it. --separate checks each file on
its own, for files from different programs.

Exit codes: 0 no warnings, 1 warnings found, 2 usage error or a file
that could not be parsed. Notes (calls RTGuard could not follow) do not
change the exit code.
"""
import argparse
import os
import sys

from clang.cindex import TranslationUnitLoadError

from rtguard.check import RULES_PATH, Result, analyze_program, errors, location_key
from rtguard.parse import parse, qnx_include
from rtguard.report import note, print_json, to_json, warn
from rtguard.rules import load


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="rtguard",
        description="Flag calls that can make QNX real-time threads miss deadlines.")
    parser.add_argument("files", nargs="+", metavar="file",
                        help="C/C++ source file to check")
    parser.add_argument("--qnx-target", metavar="DIR",
                        help="QNX target directory, the one holding usr/include "
                             "(default: $QNX_TARGET, else ~/qnx800/target/qnx)")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--separate", action="store_true",
                        help="check each file on its own instead of as one program")
    parser.add_argument("-I", dest="include_dirs", action="append", default=[],
                        metavar="DIR", help="add a directory to the header search path")
    parser.add_argument("-D", dest="defines", action="append", default=[],
                        metavar="NAME[=VALUE]", help="define a preprocessor macro")
    args = parser.parse_args(argv)  # exits with 2 on usage errors

    include = qnx_include(args.qnx_target)
    if not os.path.isdir(include):
        print(f"rtguard: error: QNX headers not found at {include}; "
              f"set --qnx-target or $QNX_TARGET", file=sys.stderr)
        return 2

    rules = load(RULES_PATH)
    extra_args = ([f"-I{d}" for d in args.include_dirs] +
                  [f"-D{d}" for d in args.defines])
    failed = False
    tus = []
    for path in args.files:
        try:
            tu = parse(path, extra_args, include)
        except TranslationUnitLoadError:
            print(f"{path}: error: could not open or parse file", file=sys.stderr)
            failed = True
            continue
        errs = errors(tu)
        for diag in errs:
            print(f"clang: {diag}", file=sys.stderr)
        if errs:
            failed = True  # still report what we can, but don't claim it's clean
        tus.append(tu)

    groups = [[tu] for tu in tus] if args.separate else [tus]
    result = Result()
    for group in groups:
        part = analyze_program(group, rules, include)
        result.findings += part.findings
        result.notes += part.notes
    result.findings.sort(key=lambda f: location_key(f[0]) + (f[1]["id"],))
    result.notes.sort(key=lambda n: location_key(n[0]))
    warned = bool(result.findings)

    if args.format == "json":
        print_json(to_json(result))
    else:
        messages = ([(location_key(c), 0, warn, (c, r, ch)) for c, r, ch in result.findings] +
                    [(location_key(c), 1, note, (c, m, ch)) for c, m, ch in result.notes])
        for _key, _order, show, show_args in sorted(messages, key=lambda m: m[:2]):
            show(*show_args)

    if failed:
        return 2
    return 1 if warned else 0


if __name__ == "__main__":
    sys.exit(main())
