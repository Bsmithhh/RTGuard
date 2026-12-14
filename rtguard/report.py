"""Print compiler-style warnings."""


def warn(call, rule, chain=None):
      """Print `file:line: warning: [RULE] message` followed by the fix.

      chain, from callgraph.reachable_calls(), adds a note showing how a
      call inside a helper function is reached from the critical function.
      """
      loc = call.location
      print(f"{loc.file.name}:{loc.line}:{loc.column}: warning: "
            f"[{rule['id']}] {call.spelling} {rule['message']}")
      if chain and len(chain) > 1:
            print(f"  note: called from {' -> '.join(chain)}")
      print(f"  fix: {rule['fix']}")
    
