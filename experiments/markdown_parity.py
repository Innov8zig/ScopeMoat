"""The Markdown copy of the baseline holds the same graph as graph/brightline.rl.

graph/brightline-md/ was made with Relate's own CLI (Relate 1.4.0):
    relate clone --to-snapshot-format markdown graph/brightline.rl graph/brightline-md
It is one Markdown note per node, readable in any Markdown viewer or Obsidian. This check opens both stores
read-only with relate-db and compares every node (labels and properties) and every relationship (type,
endpoints and properties), then runs the published queries on both. It also confirms that opening the copy
changed none of its files. The gate never reads the copy; it reads graph/brightline.rl only.

Usage: python -m experiments.markdown_parity    (exit 0 identical, 1 different, 3 copy missing)
"""
import hashlib
import json
import os
import sys

import relate

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RL = os.path.join(R, "graph", "brightline.rl")
MD = os.path.join(R, "graph", "brightline-md")
QUERIES = ["neighbours.cypher", "card_data_reappears.cypher"]


def files(d):
    out = {}
    for root, _, names in os.walk(d):
        for n in names:
            if n.startswith(".cypherlite."):
                continue
            p = os.path.join(root, n)
            out[os.path.relpath(p, d)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


def canon(v):
    return json.dumps(v, sort_keys=True, default=str)


def dump(path):
    c = relate.connect(path, read_only=True)
    try:
        nodes = sorted(canon({"labels": sorted(r["l"]), "props": r["p"]})
                       for r in c.execute("MATCH (n) RETURN labels(n) AS l, properties(n) AS p"))
        rels = sorted(canon({"type": r["t"], "a": r["a"], "b": r["b"], "props": r["p"]}) for r in c.execute(
            "MATCH (a)-[r]->(b) RETURN type(r) AS t, properties(a) AS a, properties(b) AS b, properties(r) AS p"))
        answers = {q: [canon(x) for x in c.execute(open(os.path.join(R, "queries", q), encoding="utf-8").read())]
                   for q in QUERIES}
        return nodes, rels, answers
    finally:
        c.close()


def main():
    if not os.path.isdir(MD):
        print("markdown copy: graph/brightline-md not found")
        return 3
    before = files(MD)
    n1, r1, a1 = dump(RL)
    n2, r2, a2 = dump(MD)
    changed = files(MD) != before
    ok = n1 == n2 and r1 == r2 and a1 == a2 and not changed
    notes = sum(1 for f in before if f.endswith(".md"))
    print(f"markdown copy: {len(n2)} nodes, {len(r2)} relationships, {notes} notes; "
          f"nodes {'identical' if n1 == n2 else 'DIFFERENT'}, relationships {'identical' if r1 == r2 else 'DIFFERENT'}, "
          f"published queries {'identical' if a1 == a2 else 'DIFFERENT'} ({', '.join(QUERIES)}); "
          f"files {'unchanged by opening' if not changed else 'CHANGED by opening'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
