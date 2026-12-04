"""One fact, two verdicts: replay of T5 twin pair P01 with the frozen engine (F5).

P01a is the demo change (bi-dashboards gains a link to orders-api) on the held-out Brightline baseline.
P01b is the same change on a baseline that records one more fact: orders-api does not forward traffic on to
checkout-api. Nothing else differs. For each side this prints the changed fact, what Relate's path query
returned (rows before and after the change, and the new route), and how the Python policy turns that answer
into a verdict. The engine, rules and answer key are unchanged; the stores are throwaway copies.

Usage: python -m experiments.twin_replay [--json out.json]
Exit 0 when both sides reproduce the expected result (P01a BLOCK on a Relate route, P01b REVIEW REQUIRED on
Python's witness search with Relate returning no route), 1 otherwise.

Disclosure: P01a is the change shown in the demo, so it was seen before T5; the twin's label is rule-derived.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scopemoat import cli, reach, engine as E  # noqa: E402
from t5 import cases as C  # noqa: E402

RECORDS = []
_orig_call = reach.Provider.__call__


def _recording_call(self, m, skip, cde):
    found = _orig_call(self, m, skip, cde)
    RECORDS.append(self.record)
    return found


reach.Provider.__call__ = _recording_call


def relay_records(spec, a, b):
    for o in spec.get("overrides", []):
        if isinstance(o, dict) and {o["a"], o["b"]} == {a, b}:
            return o.get("relay")
    return None


def run(state):
    RECORDS.clear()
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(state["spec"], f)
        path = f.name
    try:
        conn, _ = cli.load_baseline(path)
        try:
            r = E.evaluate(conn, state["case"]["ops"])
        finally:
            conn.close()
    finally:
        os.unlink(path)
    rec = {x["state"]: x for x in RECORDS if x}
    base_rows = {row["system"]: row for row in rec.get("baseline", {}).get("rows", [])}
    cand_rows = {row["system"]: row for row in rec.get("candidate", {}).get("rows", [])}
    new = [cand_rows[s] for s in sorted(cand_rows) if s not in base_rows]
    findings = []
    for kind, d in (("enters scope", r.entered_scope), ("moves into CDE", r.moved_to_cde), ("review", r.review)):
        for n, f in sorted(d.items()):
            findings.append({"system": n, "kind": kind, "rule": f.rule, "path": f.path,
                             "detail": (r.review_detail.get(n) or [None])[0] if kind == "review" else None})
    return {"verdict": r.verdict, "summary": r.summary,
            "relate_rows_before": len(base_rows), "relate_rows_after": len(cand_rows),
            "relate_new_routes": [{"system": x["system"], "path": x["path"], "evidence": x["evidence"],
                                   "opened_by": x["changes"]} for x in new],
            "relate_query": rec.get("candidate", {}).get("query", ""),
            "findings": findings}


def main(argv):
    states = {s["id"]: s for s in C.states() if s["id"] in ("P01a", "P01b")}
    a, b = run(states["P01a"]), run(states["P01b"])
    before = relay_records(states["P01a"]["spec"], "checkout-api", "orders-api")
    after = relay_records(states["P01b"]["spec"], "checkout-api", "orders-api")

    print("Twin P01: one fact, two verdicts (frozen engine; demo change, seen before T5)\n")
    print("The one changed fact (baseline link orders-api -- checkout-api, relay record):")
    print(f"  P01a: {json.dumps(before)}")
    print(f"  P01b: {json.dumps(after)}")
    print(f"  In words: {[p for p in C.PAIRS if p[0] == 'P01'][0][4]}.\n")
    print("Relate's path query (scopemoat/reach.py PATH_QUERY), run before and after the change:")
    for name, res in (("P01a", a), ("P01b", b)):
        print(f"  {name}: {res['relate_rows_before']} rows before, {res['relate_rows_after']} after; "
              f"new routes: {len(res['relate_new_routes'])}")
        for x in res["relate_new_routes"]:
            print(f"        {' -> '.join(x['path'])}  (evidence {x['evidence']}, opened by {x['opened_by']})")
    print("\nHow Python turns each answer into a verdict (scopemoat/rules_v5.py evaluate):")
    for name, res in (("P01a", a), ("P01b", b)):
        print(f"  {name}: {res['verdict']}: {res['summary']}")
        for f in res["findings"]:
            how = {"R4R": "Relate route reaches the CDE, so the system enters scope -> BLOCK",
                   "RD": "no confirmed route; Python's witness search finds one that depends on unrecorded "
                         "forwarding -> REVIEW REQUIRED"}.get(f["rule"], f"rule {f['rule']}")
            print(f"        {f['system']} ({f['kind']}, {f['rule']}): {how}")
            print(f"          path: {' -> '.join(f['path'])}" if f["rule"] == "R4R" else
                  f"          {f['detail']}")

    ok = (a["verdict"] == E.BLOCK and any(f["rule"] == "R4R" and f["system"] == "bi-dashboards" for f in a["findings"])
          and len(a["relate_new_routes"]) >= 1 and b["verdict"] == E.REVIEW
          and any(f["rule"] == "RD" and f["system"] == "bi-dashboards" for f in b["findings"])
          and not b["relate_new_routes"])
    print(f"\nResult: {'PASS' if ok else 'FAIL'}: one recorded fact changes Relate's answer "
          f"({a['relate_rows_after']} rows to {b['relate_rows_after']}) and the verdict ({a['verdict']} to {b['verdict']}).")
    print("Scoping aid on the modeled graph only, not a QSA assessment; Brightline data fictional.")
    if "--json" in argv:
        out = argv[argv.index("--json") + 1]
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"pair": "P01", "fact_before": before, "fact_after": after, "P01a": a, "P01b": b, "ok": ok},
                      f, indent=1, default=str)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
