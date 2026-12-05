"""Test harness: run the ScopeMoat CLI with Relate's confirmed scope forced, to prove the gate consumes it.

  python -m experiments.force_relate MODE -- <scopemoat CLI args>

MODE:
  count        no change; prints how many times the gate asked Relate for the confirmed scope (stderr)
  drop         Relate's answer for the changed graph omits bi-dashboards (Python still has it)
  add          Relate's answer for the changed graph adds a system Python does not put in scope (wiki)
  unavailable  Relate cannot answer within the search-size guard

Used by acceptance.py (D1-D5). It patches only this process; nothing on disk changes.
"""
import sys

from scopemoat import cli, relate_scope

mode, args = sys.argv[1], sys.argv[sys.argv.index("--") + 1:]
orig, calls = relate_scope.known_scope, []


def forced(m):
    calls.append(1)
    if mode == "unavailable":
        raise relate_scope.Unavailable("forced by experiments/force_relate.py")
    k = orig(m)
    changed = len(calls) == 2  # rules_v5.evaluate asks for the baseline first, then the changed graph
    if changed and mode == "drop":
        k = {**k, "other": k["other"] - {"bi-dashboards"}, "transit": {s: p for s, p in k["transit"].items() if s != "bi-dashboards"}}
    if changed and mode == "add":
        k = {**k, "other": k["other"] | {"wiki"}}
    return k


relate_scope.known_scope = forced
code = cli.main(args)
print(f"force_relate: mode={mode} known_scope calls={len(calls)}", file=sys.stderr)
sys.exit(code)
