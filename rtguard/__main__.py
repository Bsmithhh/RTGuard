"""Command line: python -m rtguard <file> [<file> ...]

Exit codes: 0 no warnings, 1 warnings found, 2 usage error or a file
that could not be parsed.
"""
import argparse
import sys

from clang.cindex import TranslationUnitLoadError

from rtguard.check import RULES_PATH, check_tu, errors
from rtguard.parse import parse
from rtguard.report import warn
from rtguard.rules import load


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="rtguard",
        description="Flag calls that can make QNX real-time threads miss deadlines.")
    parser.add_argument("files", nargs="+", metavar="file",
                        help="C/C++ source file to check")
    args = parser.parse_args(argv)  # exits with 2 on usage errors

    rules = load(RULES_PATH)
    warned = failed = False
    for path in args.files:
        try:
            tu = parse(path)
        except TranslationUnitLoadError:
            print(f"{path}: error: could not open or parse file", file=sys.stderr)
            failed = True
            continue
        errs = errors(tu)
        for diag in errs:
            print(f"clang: {diag}", file=sys.stderr)
        if errs:
            failed = True  # still report what we can, but don't claim it's clean
        for call, rule, chain in check_tu(tu, rules):
            warn(call, rule, chain)
            warned = True

    if failed:
        return 2
    return 1 if warned else 0


if __name__ == "__main__":
    sys.exit(main())
