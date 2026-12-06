"""Store schema check: apply queries/schema.cypher to a throwaway copy of graph/brightline.rl and draw the schema.

  python -m experiments.schema_check            apply, test enforcement, compare docs/schema.svg (exit 0 or 1)
  python -m experiments.schema_check --write    also rewrite docs/schema.svg from Relate's result

What happens, in order:
  1. sha256 of graph/brightline.rl is taken. The store is copied into a temporary directory; only the copy is
     opened writable.
  2. Every statement in queries/schema.cypher runs on the copy (existing data must already satisfy each one).
  3. SHOW CONSTRAINTS must list every constraint; three probe writes (duplicate System name, System without a
     name, non-string zone) must each be rejected by Relate.
  4. CALL db.schema.visualization() is run on the copy. The SVG is drawn only from that result (node labels,
     relationship types, start and end) plus SHOW CONSTRAINTS and per-label counts; nothing is hand-listed.
  5. sha256 of graph/brightline.rl must be unchanged.
"""
import hashlib
import html
import math
import os
import shutil
import sys
import tempfile

import relate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORE = os.path.join(ROOT, "graph", "brightline.rl")
SCHEMA = os.path.join(ROOT, "queries", "schema.cypher")
SVG = os.path.join(ROOT, "docs", "schema.svg")

PROBES = [
    ("duplicate System name", "MATCH (s:System) WITH s LIMIT 1 CREATE (:System {name: s.name, zone: 'probe'})"),
    ("System without a name", "CREATE (:System {zone: 'probe'})"),
    ("System zone not a string", "CREATE (:System {name: 'schema-probe', zone: 3})"),
]


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def statements(path):
    text = "\n".join(ln for ln in open(path, encoding="utf-8").read().splitlines() if not ln.strip().startswith("//"))
    return [s.strip() for s in text.split(";") if s.strip()]


def svg(viz, constraints, counts):
    nodes = sorted(viz["nodes"], key=lambda n: n.labels[0])
    idx = {n.id: i for i, n in enumerate(nodes)}
    w, h, r = 760, 450, 58
    xs = [w * (i + 1) / (len(nodes) + 1) for i in range(len(nodes))]
    y = 285
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
           'font-family="Helvetica, Arial, sans-serif" font-size="13">',
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           '<text x="20" y="28" font-size="16">graph/brightline.rl schema (CALL db.schema.visualization(), Relate 1.4.0)</text>',
           '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
           'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#444"/></marker></defs>']
    loops = {}
    for rel in sorted(viz["relationships"], key=lambda e: e.type):
        s, t = idx[rel.start_node], idx[rel.end_node]
        if s == t:
            k = loops.get(s, 0)
            loops[s] = k + 1
            rr = 45 + 28 * k
            x0, x1 = xs[s] - 24, xs[s] + 24
            out.append(f'<path d="M{x0:.0f},{y - r + 6} C{x0 - rr:.0f},{y - r - 2 * rr} {x1 + rr:.0f},{y - r - 2 * rr} '
                       f'{x1:.0f},{y - r + 6}" fill="none" stroke="#444" marker-end="url(#a)"/>')
            out.append(f'<text x="{xs[s]:.0f}" y="{y - r - 1.5 * rr - 4:.0f}" text-anchor="middle" stroke="#fff" stroke-width="4" paint-order="stroke">:{html.escape(rel.type)}</text>')
        else:
            out.append(f'<line x1="{xs[s] + r:.0f}" y1="{y}" x2="{xs[t] - r:.0f}" y2="{y}" stroke="#444" marker-end="url(#a)"/>')
            out.append(f'<text x="{(xs[s] + xs[t]) / 2:.0f}" y="{y - 8}" text-anchor="middle">:{html.escape(rel.type)}</text>')
    for i, n in enumerate(nodes):
        lab = n.labels[0]
        out.append(f'<circle cx="{xs[i]:.0f}" cy="{y}" r="{r}" fill="#e8f0fb" stroke="#1f4e8c" stroke-width="2"/>')
        out.append(f'<text x="{xs[i]:.0f}" y="{y - 2}" text-anchor="middle" font-size="15">:{html.escape(lab)}</text>')
        out.append(f'<text x="{xs[i]:.0f}" y="{y + 16}" text-anchor="middle" fill="#555">{counts.get(lab, 0)} node{'' if counts.get(lab, 0) == 1 else 's'}</text>')
        cs = sorted((c for c in constraints if c["labelsOrTypes"] == [lab] and c["entityType"] == "NODE"), key=lambda c: (c["properties"][0], c["type"]))
        for j, c in enumerate(cs):
            out.append(f'<text x="{xs[i]:.0f}" y="{y + r + 20 + 16 * j}" text-anchor="middle" font-size="11" fill="#333">'
                       f'{html.escape(c["properties"][0])}: {html.escape(c["type"].replace("NODE_PROPERTY_", "").lower())}</text>')
    rel_cs = sorted((c["labelsOrTypes"][0], c["properties"][0]) for c in constraints if c["entityType"] == "RELATIONSHIP")
    if rel_cs:
        out.append(f'<text x="20" y="{h - 14}" font-size="11" fill="#333">relationship constraints (exists): '
                   + html.escape(", ".join(f":{t}.{p}" for t, p in rel_cs)) + '</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def run(write=False):
    before = sha(STORE)
    tmp = tempfile.mkdtemp(prefix="scopemoat-schema-")
    ok = True
    try:
        copy = os.path.join(tmp, "brightline-copy.rl")
        shutil.copyfile(STORE, copy)
        c = relate.connect(copy)
        try:
            stmts = statements(SCHEMA)
            for s in stmts:
                c.execute(s)
            cons = [dict(r) for r in c.execute("SHOW CONSTRAINTS")]
            names = sorted(r["name"] for r in cons)
            print(f"schema: {len(stmts)} statements from queries/schema.cypher applied to a copy; "
                  f"SHOW CONSTRAINTS lists {len(cons)}: {', '.join(names)}")
            ok &= len(cons) == len(stmts)
            for label, q in PROBES:
                try:
                    c.execute(q)
                    print(f"  probe {label}: ACCEPTED (constraint not enforced)")
                    ok = False
                except Exception as e:
                    print(f"  probe {label}: rejected by Relate ({str(e).split(':')[1].strip()})")
            viz = dict(list(c.execute("CALL db.schema.visualization()"))[0])
            counts = {r["l"]: r["n"] for r in c.execute("MATCH (n) UNWIND labels(n) AS l RETURN l, count(*) AS n")}
            print(f"  db.schema.visualization(): {len(viz['nodes'])} labels "
                  f"({', '.join(sorted(n.labels[0] for n in viz['nodes']))}), {len(viz['relationships'])} relationship "
                  f"patterns ({', '.join(sorted(r.type for r in viz['relationships']))})")
            picture = svg(viz, cons, counts)
        finally:
            c.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if write:
        with open(SVG, "w", encoding="utf-8", newline="\n") as f:
            f.write(picture)
        print(f"  wrote {os.path.relpath(SVG, ROOT)}")
    else:
        same = os.path.exists(SVG) and open(SVG, encoding="utf-8").read() == picture
        print(f"  docs/schema.svg matches Relate's result: {'yes' if same else 'NO'}")
        ok &= same
    after = sha(STORE)
    print(f"  graph/brightline.rl sha256 {before[:12]} before, {after[:12]} after: "
          f"{'unchanged' if after == before else 'CHANGED'}")
    ok &= after == before
    print(f"SCHEMA: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run("--write" in sys.argv[1:]))
