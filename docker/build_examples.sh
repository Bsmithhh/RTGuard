#!/usr/bin/env bash
# Compile every example with QNX's qcc for aarch64, to show they are real
# QNX 8.0 code and not just code that parses.
#
# Run from anywhere on the host:  docker/build_examples.sh
# If qcc is not on PATH, the script re-runs itself inside the qnx-build
# container (found via its mounts, so the repo must be under a mounted dir,
# e.g. $HOME in the QNX docker setup, along with ~/qnx800 and ~/.qnx).
set -uo pipefail
shopt -s nullglob

CONTAINER="${RTGUARD_CONTAINER:-qnx-build}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"

# qcc only runs on Linux x86_64, so on any other host go through Docker.
if ! command -v qcc >/dev/null 2>&1 && [ "$(uname -s)" != Linux ]; then
    if ! command -v docker >/dev/null 2>&1; then
        echo "qcc is not on PATH and Docker is not installed" >&2
        exit 2
    fi
    if ! docker ps --format '{{.Names}}' | grep -x "$CONTAINER" >/dev/null; then
        echo "container '$CONTAINER' is not running; start it with: docker start $CONTAINER" >&2
        exit 2
    fi
    # Translate the repo path to where the container sees it, using its mounts
    # (Docker Desktop reports host sources with a /host_mnt prefix).
    inner=""
    while IFS='|' read -r src dst; do
        [ -n "$src" ] || continue
        src="${src#/host_mnt}"
        case "$REPO/" in
            "$src"/*) inner="$dst${REPO#"$src"}"; break ;;
        esac
    done < <(docker inspect -f '{{range .Mounts}}{{.Source}}|{{.Destination}}{{"\n"}}{{end}}' "$CONTAINER")
    if [ -z "$inner" ]; then
        echo "$REPO is not mounted in container '$CONTAINER'" >&2
        exit 2
    fi
    exec docker exec -w "$inner" "$CONTAINER" bash "$inner/docker/build_examples.sh" "$@"
fi

if ! command -v qcc >/dev/null 2>&1; then
    if [ ! -f "$HOME/qnx800/qnxsdp-env.sh" ]; then
        echo "qcc is not on PATH and $HOME/qnx800/qnxsdp-env.sh is missing" >&2
        exit 2
    fi
    # shellcheck disable=SC1091
    source "$HOME/qnx800/qnxsdp-env.sh" >/dev/null
fi

OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT

pass=0
fail=0
# -c: several examples are single threads with no main(), so compile only.
for src in "$REPO"/examples/*/*.c; do
    rel="${src#"$REPO"/}"
    obj="$OUT/$(echo "$rel" | tr '/' '_').o"
    if log="$(qcc -Vgcc_ntoaarch64le -Wall -c -o "$obj" "$src" 2>&1)"; then
        echo "PASS $rel"
        [ -n "$log" ] && echo "$log" | sed 's/^/    /'   # warnings, not failures
        pass=$((pass + 1))
    else
        echo "FAIL $rel"
        echo "$log" | sed 's/^/    /'
        fail=$((fail + 1))
    fi
done

echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
