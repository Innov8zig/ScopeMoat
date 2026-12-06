"""Scope drift between two Relate snapshots, answered by one Cypher query (queries/scope_drift.cypher).

  python -m experiments.scope_drift snapshot STORE.rl OUT.rl [CHANGE.json]
      Write a scope snapshot: the systems of STORE (after CHANGE, if given), each stamped with its confirmed
      scope class (CDE, OTHER or NONE) and transit path, as Relate's Cypher computes them for the gate
      (scopemoat/relate_scope.known_scope). STORE is opened read-only. Refuses to overwrite OUT.rl.
  python -m experiments.scope_drift diff X.rl Y.rl [--combine OUT.rl]
      Copy every System node of both snapshots, unchanged and tagged snap='X' or 'Y', into one database (an
      in-memory one, or OUT.rl with --combine, which Relate's CLI can then query), and run
      queries/scope_drift.cypher. Python only moves nodes; the comparison is the query.
  python -m experiments.scope_drift check
      For the three committed change files, build both snapshots in a temp dir, diff them, and require the
      drift rows to equal the commit gate's own "Enters scope" and "Moves into the CDE" sets. Also diffs the
      committed pair experiments/scope_drift/X_baseline.rl and Y_bi_to_orders.rl. Exit 0 only if all agree.
"""
import json
import os
import shutil
import sys
import tempfile

import relate

from scopemoat import relate_scope, store
from scopemoat import rules_v5 as R
from scopemoat.cli import load_change

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUERY = open(os.path.join(ROOT, "queries", "scope_drift.cypher"), encoding="utf-8").read()
STORE = os.path.join(ROOT, "graph", "brightline.rl")
PAIR = (os.path.join(ROOT, "experiments", "scope_drift", "X_baseline.rl"),
        os.path.join(ROOT, "experiments", "scope_drift", "Y_bi_to_orders.rl"))
CHANGES = ["bi_to_orders.json", "pan_to_warehouse.json", "tokenized_redesign.json"]


def snapshot(store_path, out_path, change_path=None):
    if os.path.exists(out_path):
        raise FileExistsError(f"{out_path} exists; refusing to overwrite")
    conn, info = store.open_baseline(store_path)
    try:
        m = R.Model.from_conn(conn)
    finally:
        conn.close()
    label = "baseline"
    if change_path:
        spec, _ = load_change(change_path)
        for op in spec["ops"]:
            R._apply_model(m, op)  # the gate's own model update (rules_v5.evaluate uses the same function)
        label = os.path.basename(change_path)
    k = relate_scope.known_scope(m)
    out = relate.connect(out_path)
    try:
        out.execute("CREATE (:Snapshot {store: $s, store_sha256: $h, change: $c, policy: $p})",
                    {"s": os.path.basename(store_path), "h": info["sha256"], "c": label, "p": m.policy})
        out.execute("UNWIND $rows AS r CREATE (:System {name: r.n, zone: r.z, scope: r.s, path: r.p})",
                    {"rows": [{"n": n, "z": z or "", "s": "CDE" if n in k["cde"] else "OTHER" if n in k["other"] else "NONE",
                               "p": " -> ".join(k["transit"][n]) if n in k["transit"] else None}
                              for n, z in sorted(m.zone.items())]})
    finally:
        out.close()
    return k


def diff(x_path, y_path, combine=None):
    db = relate.connect(combine) if combine else relate.connect(":memory:")
    try:
        for tag, path in (("X", x_path), ("Y", y_path)):
            src = relate.connect(path, read_only=True)
            try:
                rows = [dict(r["p"]) for r in src.execute("MATCH (s:System) RETURN properties(s) AS p")]
            finally:
                src.close()
            db.execute("UNWIND $rows AS p CREATE (s:System) SET s = p, s.snap = $tag", {"rows": rows, "tag": tag})
        return [dict(r) for r in db.execute(QUERY, {"x": "X", "y": "Y"})]
    finally:
        db.close()


def gate_sets(change_path):
    conn, _ = store.open_baseline(STORE)
    try:
        spec, replaces = load_change(change_path)
        res = R.evaluate(conn, spec["ops"], replaces)
    finally:
        conn.close()
    return res.verdict, sorted(res.entered_scope or {}), sorted(res.moved_to_cde or {})


def show(rows):
    if not rows:
        print("  (no rows: nothing entered scope)")
    for r in rows:
        print(f"  {r['drift']:<19} {r['system']:<20} {r['in_x']:>6} -> {r['in_y']:<6} {r['path_in_y'] or ''}")


def check():
    ok = True
    tmp = tempfile.mkdtemp(prefix="scopemoat-drift-")
    try:
        x = os.path.join(tmp, "X.rl")
        snapshot(STORE, x)
        for ch in CHANGES:
            y = os.path.join(tmp, f"Y_{ch}.rl")
            snapshot(STORE, y, os.path.join(ROOT, "changes", ch))
            rows = diff(x, y)
            ent = sorted(r["system"] for r in rows if r["drift"] == "enters scope")
            mov = sorted(r["system"] for r in rows if r["drift"] == "moves into the CDE")
            verdict, g_ent, g_mov = gate_sets(os.path.join(ROOT, "changes", ch))
            same = (ent, mov) == (g_ent, g_mov)
            ok &= same
            print(f"{ch}: Cypher drift enters={ent} moves={mov}; gate {verdict} enters={g_ent} moves={g_mov}: "
                  f"{'agree' if same else 'DISAGREE'}")
            show(rows)
        if all(os.path.exists(p) for p in PAIR):
            rows = diff(*PAIR)
            ent = [r["system"] for r in rows if r["drift"] == "enters scope"]
            print(f"committed pair {os.path.relpath(PAIR[0], ROOT)} -> {os.path.relpath(PAIR[1], ROOT)}: enters={ent}")
            show(rows)
            ok &= ent == ["bi-dashboards"] and len(rows) == 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"DRIFT: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def main(argv):
    if argv[:1] == ["snapshot"] and len(argv) in (3, 4):
        k = snapshot(argv[1], argv[2], argv[3] if len(argv) == 4 else None)
        print(f"Wrote {argv[2]}: {len(k['cde'])} CDE, {len(k['other'])} other in confirmed scope")
        return 0
    if argv[:1] == ["diff"] and len(argv) in (3, 5):
        combine = argv[4] if len(argv) == 5 and argv[3] == "--combine" else None
        if combine and os.path.exists(combine):
            print(f"{combine} exists; refusing to overwrite")
            return 3
        rows = diff(argv[1], argv[2], combine)
        print(f"Relate, queries/scope_drift.cypher, X={argv[1]} Y={argv[2]}: {len(rows)} row(s)")
        show(rows)
        return 0
    if argv == ["check"]:
        return check()
    print(__doc__)
    return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
