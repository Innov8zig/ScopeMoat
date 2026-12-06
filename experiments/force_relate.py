"""Test harness: run the ScopeMoat CLI with Relate's confirmed scope forced, to prove the gate consumes it.

  python -m experiments.force_relate MODE -- <scopemoat CLI args>

MODE:
  count        no change; prints how many times the gate asked Relate for the confirmed scope (stderr)
  drop         Relate's answer for the changed graph omits bi-dashboards (Python still has it)
  add          Relate's answer for the changed graph adds a system Python does not put in scope (wiki)
  unavailable  Relate cannot answer within the search-size guard
  transit-drop Relate's transit path query omits bi-dashboards in every answer, so the class queries and the
               path rows agree with each other; the omission is applied to Relate's raw rows, which the
               witness check cannot catch (it validates returned paths, it does not search)
  transit-add  Relate's transit answer adds a system no recorded path supports (wiki), consistently in the class
               queries and the path rows, after the witness check (as if the witness check had a bug)

Used by acceptance.py (D1-D8). It patches only this process; nothing on disk changes.
"""
import sys

import relate

from scopemoat import cli, reach, relate_scope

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


if mode in ("drop", "add", "unavailable", "count"):
    relate_scope.known_scope = forced

if mode == "transit-drop":
    _connect = relate.connect

    class _Conn:
        """A Relate connection whose transit path query answers without bi-dashboards."""

        def __init__(self, c):
            object.__setattr__(self, "_c", c)

        def __getattr__(self, k):
            return getattr(self._c, k)

        def __setattr__(self, k, v):
            setattr(self._c, k, v)

        def execute(self, q, *a, **kw):
            rows = self._c.execute(q, *a, **kw)
            if isinstance(q, str) and "RETURN u.name AS system" in q:
                calls.append(1)
                return [r for r in rows if r["system"] != "bi-dashboards"]
            return rows

    relate.connect = lambda *a, **kw: _Conn(_connect(*a, **kw))

if mode == "transit-add":
    _validate, _known = reach.Provider._validate, relate_scope.known_scope
    _path = ["wiki", "orders-api", "checkout-api"]

    def validate_add(self, *a, **kw):
        found = _validate(self, *a, **kw)
        if self.state == "candidate":
            calls.append(1)
            found = {**found, "wiki": (list(_path), "R4R", {"system": "wiki", "path": list(_path)})}
        return found

    def known_add(m):
        k = _known(m)
        if "bi-dashboards" in k["other"]:  # the changed graph only
            k = {**k, "other": k["other"] | {"wiki"}, "transit": {**k["transit"], "wiki": list(_path)}}
        return k

    reach.Provider._validate, relate_scope.known_scope = validate_add, known_add
code = cli.main(args)
print(f"force_relate: mode={mode} known_scope calls={len(calls)}", file=sys.stderr)
sys.exit(code)
