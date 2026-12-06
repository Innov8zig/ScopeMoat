"""Same-graph check (python -m explorer.same_graph): are the explorer's Relate databases the graphs the gate queried?
The gate asks Relate in two databases per state: the store copy its path query runs on (reach.py) and the
in-memory database its in-scope class queries run in (relate_scope.known_scope). Both are checked.

Independently of explorer/build_export.py, this reruns the export's scenarios with relate's Connection.execute
wrapped from outside, and just before each transit query reads the whole graph that connection holds (every
node with its labels and properties, every relationship with its type, properties and endpoints). It then loads
each exported state into Relate's WebAssembly build with the page's own loadState (explorer/same_graph.mjs),
reads the whole graph the same way, and compares sha256 fingerprints of both. States are matched by the
ReachRevision token reach.py writes into the graph it queries. Exit 0 only if every state is identical.
Needs Node.js. Changes no file."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import relate.connection  # noqa: E402
from explorer import build_export  # noqa: E402
from scopemoat import reach  # noqa: E402

NODES = "MATCH (n) RETURN labels(n) AS l, properties(n) AS p"
RELS = ("MATCH (a)-[r]->(b) RETURN labels(a) AS al, properties(a) AS ap, type(r) AS t, properties(r) AS p, "
        "labels(b) AS bl, properties(b) AS bp")


def fingerprint(nodes, rels):
    key = lambda labels, p: json.dumps([sorted(labels), p or {}], sort_keys=True, default=str)  # noqa: E731
    n = sorted(key(r["l"], r["p"]) for r in nodes)
    e = sorted(json.dumps([key(r["al"], r["ap"]), r["t"], r["p"] or {}, key(r["bl"], r["bp"])], sort_keys=True,
                          default=str) for r in rels)
    types = tuple(sorted({r["t"] for r in rels}))
    return hashlib.sha256(json.dumps({"nodes": n, "rels": e}, sort_keys=True).encode()).hexdigest(), len(n), len(e), types


def gate_graphs():
    seen, classes = {}, []
    orig = relate.connection.Connection.execute
    marker = reach.PATH_QUERY.split("%")[0].strip()[:60]

    def wrapped(self, q, *a, **k):
        if isinstance(q, str) and q.strip().startswith(marker):
            nodes = [dict(r) for r in orig(self, NODES)]
            rels = [dict(r) for r in orig(self, RELS)]
            toks = [(r["p"] or {}).get("token") for r in nodes if "ReachRevision" in r["l"]]
            if len(toks) == 1:
                seen.setdefault(toks[0], set()).add(fingerprint(nodes, rels))
            elif not toks:
                classes.append(fingerprint(nodes, rels))
        return orig(self, q, *a, **k)

    relate.connection.Connection.execute = wrapped
    try:
        _, _, data = build_export.build(write=False)
    finally:
        relate.connection.Connection.execute = orig
    return data, seen, classes


def main():
    node = shutil.which("node")
    if not node:
        print("same graph: SKIPPED (Node.js not found)")
        return 2
    data, seen, classes = gate_graphs()
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "browser.json")
        subprocess.run([node, os.path.join(ROOT, "explorer", "same_graph.mjs"), out], check=True, timeout=120)
        browser = json.load(open(out, encoding="utf-8"))
    ok = total = 0
    if len(classes) != 2 * len(data["scenarios"]):
        print(f"FAIL: expected {2 * len(data['scenarios'])} class-query graphs, captured {len(classes)}")
        return 1
    for i, s in enumerate(data["scenarios"]):
        for j, st in enumerate(("baseline", "candidate")):
            name = f"{s['id']}/{st}"
            # known_scope runs before (baseline), then after (candidate) the change, once per scenario
            for which, gate in (("graph", seen.get(s["states"][st]["revision"], set())), ("class_graph", {classes[2 * i + j]})):
                total += 1
                b = fingerprint(browser[f"{name}/{which}"]["nodes"], browser[f"{name}/{which}"]["rels"])
                same = len(gate) == 1 and next(iter(gate))[0] == b[0]
                ok += same
                g = next(iter(gate)) if len(gate) == 1 else ("none or ambiguous", 0, 0, ())
                label = "path query" if which == "graph" else "class queries"
                print(f"[{'PASS' if same else 'FAIL'}] {name} ({label}): gate {g[0][:12]} ({g[1]} nodes, {g[2]} relationships), "
                      f"browser {b[0][:12]} ({b[1]} nodes, {b[2]} relationships; {', '.join(b[3])})")
    print(f"same graph: {ok}/{total} explorer graphs identical to the ones the gate queried (path query and class queries, every state)")
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
