"""Print compiler-style warnings and notes, or JSON."""
import json

from rtguard.rules import display_name

# Long call paths show their two ends: the thread, and where the call is.
CHAIN_HEAD, CHAIN_TAIL = 3, 3


def format_chain(chain):
    """`a -> b -> c`, shortened in the middle for long chains."""
    if len(chain) > CHAIN_HEAD + CHAIN_TAIL + 1:
        hidden = len(chain) - CHAIN_HEAD - CHAIN_TAIL
        chain = chain[:CHAIN_HEAD] + [f"... {hidden} more ..."] + chain[-CHAIN_TAIL:]
    return " -> ".join(chain)


def _position(cursor):
    loc = cursor.location
    return f"{loc.file.name}:{loc.line}:{loc.column}"


def warn(call, rule, chain=None):
    """Print `file:line:col: warning: [RULE] message` followed by the fix.

    chain, from Graph.chain(), adds a note showing how a call inside a
    helper function is reached from the critical function.
    """
    print(f"{_position(call)}: warning: [{rule['id']}] {display_name(call)} {rule['message']}")
    if chain and len(chain) > 1:
        print(f"  note: called from {format_chain(chain)}")
    print(f"  fix: {rule['fix']}")


def note(call, message, chain=None):
    """Print `file:line:col: note: [not followed] message`."""
    print(f"{_position(call)}: note: [not followed] {message}")
    if chain and len(chain) > 1:
        print(f"  note: called from {format_chain(chain)}")


def to_json(result):
    """Return a file's warnings and notes as a list of JSON-ready dicts."""
    entries = []
    for call, rule, chain in result.findings:
        loc = call.location
        entries.append({
            "file": loc.file.name, "line": loc.line, "column": loc.column,
            "severity": "warning", "rule": rule["id"], "call": display_name(call),
            "message": f"{display_name(call)} {rule['message']}",
            "fix": rule["fix"], "doc": rule["doc"], "call_chain": chain or [],
        })
    for call, message, chain in result.notes:
        loc = call.location
        entries.append({
            "file": loc.file.name, "line": loc.line, "column": loc.column,
            "severity": "note", "rule": None, "call": display_name(call),
            "message": message, "call_chain": chain or [],
        })
    # Same order as the text output: by position, warnings before notes.
    entries.sort(key=lambda e: (e["file"], e["line"], e["column"],
                                e["severity"] != "warning"))
    return entries


def print_json(entries):
    print(json.dumps(entries, indent=2))
