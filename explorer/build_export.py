"""Export the explorer's data from the real engine (python -m explorer.build_export).

For each scenario this runs the same code a judge runs (the commit gate's judge() on the recorded agent
proposal and repair, and `scopemoat check` on the README's REVIEW example) against the committed store or
fixture, and records, for the baseline and the candidate:
  - the per-direction REACH evidence and the CDE set that reach.py wrote into the Relate working copy,
  - the exact Cypher query and parameters reach.py ran,
  - the rows relate-db (Python) returned.
The browser page loads this file, writes the same evidence into Relate's WebAssembly build, runs the same
query and compares its rows with the recorded ones. explorer/parity.mjs does the same in Node and must
report 4/4 states identical before the page is published.

Nothing here changes the engine: the export wraps reach.Provider for the length of one run and restores it.
Writes explorer/data/scenarios.json only (never overwrites anything else).
"""
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scopemoat import cli, gate, reach, store  # noqa: E402
from scopemoat import rules_v5 as engine  # noqa: E402

TRACE = os.path.join(ROOT, "t3", "runs", "20261130T025027Z_bi_order_status", "trace.json")
STORE = os.path.join(ROOT, "graph", "brightline.rl")
OUT = os.path.join(ROOT, "explorer", "data", "scenarios.json")


def _capture():
    """Wrap reach.Provider so each evaluation also keeps the evidence it wrote (same function, same inputs)."""
    orig = reach.Provider.__call__

    def wrapped(self, m, skip, cde):
        found = orig(self, m, skip, cde)
        added = [(o["source"], o["target"]) for o in self.ops if o["op"] == "add" and o["rel"] == "CONNECTS_TO"]
        self.record["evidence"] = reach.evidence(m, added, self.before)
        self.record["cde"] = sorted(cde)
        self.record["systems"] = sorted(m.zone)
        return found

    reach.Provider.__call__ = wrapped
    return orig


def _graph(conn):
    systems = [dict(r["p"]) for r in conn.execute("MATCH (s:System) RETURN properties(s) AS p ORDER BY s.name")]
    links = [{"a": r["a"], "b": r["b"], "seg": r["seg"]} for r in conn.execute(
        "MATCH (a:System)-[r:CONNECTS_TO]->(b:System) RETURN a.name AS a, b.name AS b, r.segmentation AS seg "
        "ORDER BY a, b")]
    flows = [{"a": r["a"], "b": r["b"], "data": r["d"]} for r in conn.execute(
        "MATCH (a:System)-[r:SENDS]->(b:System) RETURN a.name AS a, b.name AS b, r.data AS d ORDER BY a, b")]
    return {"systems": systems, "links": links, "flows": flows}


def _categories(found):
    return {n: f.category for n, f in (found or {}).items()}


def _scenario(sid, title, command, run):
    lines = []
    code, verdict, result, graph = run(lines.append)
    rec = result.reach if result is not None else None
    if not rec or rec.get("error") or not rec.get("baseline") or not rec.get("candidate"):
        raise SystemExit(f"{sid}: the engine did not return both Relate states: {rec and rec.get('error')}")
    states = {}
    for state in ("baseline", "candidate"):
        r = rec[state]
        states[state] = {k: r[k] for k in ("revision", "graph_identity", "query", "params", "rows",
                                           "evidence", "cde", "systems")}
    return {"id": sid, "title": title, "command": command, "exit": code, "verdict": verdict, "output": lines,
            "before": _categories(result.before), "after": _categories(result.after),
            "new": sorted(rec["new"]), "graph": graph, "states": states}


def build(write=True):
    trace = json.load(open(TRACE, encoding="utf-8"))
    proposal = trace["steps"][0]["compose"]
    repair = [s for s in trace["steps"] if s.get("by") == "model" and s.get("compose")][-1]["compose"]
    head = subprocess.run(["git", "show", "HEAD:deploy/compose.yaml"], cwd=ROOT, capture_output=True,
                          text=True, check=True).stdout

    def gate_run(staged):
        def run(out):
            conn, info = store.open_baseline(STORE)
            try:
                graph = _graph(conn)
                code, verdict, result = gate.judge(conn, head, staged, out)
                return code, verdict, result, graph
            finally:
                conn.close()
        return run

    def check_run(fixture, change):
        def run(out):
            conn, _ = cli.load_baseline(fixture)
            try:
                graph = _graph(conn)
                ch, replaces = cli.load_change(change)
                result = engine.evaluate(conn, ch["ops"], replaces)
            finally:
                conn.close()
            cli.report(result, out, ops=ch["ops"])
            return cli.EXIT[result.verdict], result.verdict, result, graph
        return run

    orig = _capture()
    try:
        scenarios = [
            _scenario("proposal", "The proposed change: BI dashboards join the orders network",
                      "git commit (pre-commit hook) on the recorded proposal, replayed by t3.clean_replay",
                      gate_run(proposal)),
            _scenario("repair", "The agent's recorded repair: BI reads order status from the warehouse replica",
                      "git commit (pre-commit hook) on the recorded repair, replayed by t3.clean_replay",
                      gate_run(repair)),
            _scenario("review", "Same change, forwarding facts not recorded: REVIEW REQUIRED",
                      "python -m scopemoat check fixtures/t1_segmented.json changes/bi_to_orders.json",
                      check_run(os.path.join(ROOT, "fixtures", "t1_segmented.json"),
                                os.path.join(ROOT, "changes", "bi_to_orders.json"))),
        ]
    finally:
        reach.Provider.__call__ = orig
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                            text=True).stdout.strip() or "unknown"
    data = {"schema": 1, "commit": commit, "engine": gate.engine_label(),
            "store_sha256": store.sha256(STORE), "relate_db": "1.4.0", "scenarios": scenarios}
    text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    if write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    return OUT, hashlib.sha256(text.encode()).hexdigest()[:12], data


def check():
    """Exit 0 if explorer/data/scenarios.json matches what the engine at this checkout exports (the commit it
    was recorded at may be an earlier one; everything else must be identical)."""
    _, _, fresh = build(write=False)
    try:
        committed = json.load(open(OUT, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"explorer data: cannot read {os.path.relpath(OUT, ROOT)}: {e}")
        return 1
    fresh.pop("commit"), committed.pop("commit", None)
    if fresh != committed:
        diff = [s["id"] for s, c in zip(fresh["scenarios"], committed.get("scenarios", [])) if s != c]
        print(f"explorer data: STALE (differs from the engine at this checkout: {', '.join(diff) or 'header'}); "
              "rerun python -m explorer.build_export")
        return 1
    print("explorer data: current (identical to the engine's export at this checkout, apart from the recorded commit)")
    return 0


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(check())
    path, digest, data = build()
    states = sum(len(s["states"]) for s in data["scenarios"])
    print(f"wrote {os.path.relpath(path, ROOT)} (sha256 {digest}): {len(data['scenarios'])} scenarios, "
          f"{states} Relate states, commit {data['commit']}")
    for s in data["scenarios"]:
        print(f"  {s['id']}: {s['verdict']}; new paths: {', '.join(s['new']) or 'none'}; rows baseline "
              f"{len(s['states']['baseline']['rows'])}, candidate {len(s['states']['candidate']['rows'])}")
