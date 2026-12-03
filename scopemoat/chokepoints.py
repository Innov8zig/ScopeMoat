"""Shared transit hops and one-fact what-ifs on a baseline snapshot (read-only; never writes the store).

  python -m scopemoat export-reach STORE OUT.rl
      Write the REACH evidence graph of the pre-edit baseline to a new Relate file, so Relate's own CLI can
      query it. Refuses to overwrite OUT.rl. STORE is opened read-only and is not modified.
  python -m scopemoat chokepoints STORE [--what-if-no-forward X->Y]
      Run the published shared-hop query (CHOKEPOINT_QUERY) on that evidence, then, for one hop, rerun the
      classifier with one hypothetical fact: X does not forward traffic on to Y. Prints every system whose
      class changes, before and after. The hypothetical goes into a throwaway in-memory copy only.

What ScopeMoat derives during export (Python, from the v5 model, the same function the commit gate uses,
scopemoat.reach.evidence): one REACH relationship per direction with seg, op, relay and ops; which systems are
CDE (cde); which systems the other scoping rules already place in scope, so they are not counted as transit
sources (skip); and the forwarding policy. What Relate computes when the query runs: every transit path over
those relationships, which hops each path uses, and which hop the most source systems share.
"""
import hashlib
import json
import os
import sys

import relate

from scopemoat import engine, reach, store
from scopemoat import rules_v5 as R

# queries/chokepoint.cypher (the published query, read from that file): the transit rule of PATH_QUERY (scopemoat/reach.py), on exported evidence, with every qualifying path kept
# (no witness selection), then grouped by directed hop. Policy and the hop bound are fixed by the snapshot
# node; the query checks them and returns nothing if they differ.
QUERY_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "queries", "chokepoint.cypher")
with open(QUERY_FILE, encoding="utf-8") as _f:
    CHOKEPOINT_QUERY = _f.read()


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()


class _Capture(reach.Provider):
    """The gate's own Relate provider, recording the evidence, CDE, skip set and policy it was given."""

    def __call__(self, m, skip, cde):
        self.inputs = {"rows": reach.evidence(m), "skip": sorted(skip), "cde": sorted(cde), "policy": m.policy,
                       "max_hops": self.max_hops or max(1, len(m.zone))}
        return super().__call__(m, skip, cde)


def baseline_inputs(store_path):
    """Evidence and scope inputs for the pre-edit baseline, exactly as the gate builds them."""
    conn, info = store.open_baseline(store_path)
    try:
        m = R.Model.from_conn(conn)
        cap = _Capture(conn, "baseline")
        scope = R.scope_of(m, False, transit=cap)
        transit = sorted(n for n, f in scope.items() if f.rule in ("R4", "R4R"))
        return cap.inputs, transit, info, sorted(m.zone)
    finally:
        conn.close()


def export_reach(store_path, out_path):
    if os.path.exists(out_path):
        raise FileExistsError(f"{out_path} exists; ScopeMoat never overwrites an export")
    before = _sha(store_path)
    inp, transit, info, systems = baseline_inputs(store_path)
    conn = relate.connect(out_path)
    try:
        conn.execute("CREATE (:Snapshot {store: $s, store_sha256: $h, policy: $p, max_hops: $m, state: 'baseline'})",
                     {"s": os.path.basename(store_path), "h": info["sha256"], "p": inp["policy"], "m": inp["max_hops"]})
        conn.execute("UNWIND $rows AS r CREATE (:System {name: r.n, cde: r.c, skip: r.k})",
                     {"rows": [{"n": n, "c": n in inp["cde"], "k": n in inp["skip"]} for n in systems]})
        conn.execute("UNWIND $rows AS r MATCH (a:System {name: r.x}), (b:System {name: r.y}) "
                     "CREATE (a)-[:REACH {rid: r.rid, seg: r.seg, op: r.op, relay: r.relay, ops: r.ops}]->(b)",
                     {"rows": inp["rows"]})
    finally:
        conn.close()
    if _sha(store_path) != before:
        raise RuntimeError(f"{store_path} changed during export")
    return inp, transit, info


def run_query(path):
    conn = relate.connect(path, read_only=True)
    try:
        return [dict(r) for r in conn.execute(CHOKEPOINT_QUERY)]
    finally:
        conn.close()


def _classes(conn):
    """Best and worst case classes, known-facts transit answered by Relate (as in the gate)."""
    m = R.Model.from_conn(conn)
    b = R.scope_of(m, False, transit=reach.Provider(conn, "baseline"))
    w = R.scope_of(m, True)
    return {n: (("CDE" if b[n].category == "CDE" else "OTHER") if n in b else ("UNRESOLVED" if n in w else "OUT"))
            for n in m.zone}


def what_if_no_forward(store_path, x, y):
    """Classes before and after one hypothetical fact: x does not forward traffic on to y (relay status none
    on the x--y link). Written only into a throwaway in-memory copy."""
    before_sha = _sha(store_path)
    c0, _ = store.open_baseline(store_path)
    try:
        before = _classes(c0)
    finally:
        c0.close()
    c1, _ = store.open_baseline(store_path)
    try:
        rows = list(c1.execute("MATCH (a:System)-[r:CONNECTS_TO]-(b:System) WHERE a.name = $x AND b.name = $y "
                               "RETURN r.relay_json AS rl", {"x": x, "y": y}))
        if len(rows) != 1:
            raise LookupError(f"expected one link {x} -- {y}, found {len(rows)}")
        relay = json.loads(rows[0]["rl"]) if rows[0]["rl"] else {}
        if x in relay:
            raise ValueError(f"{x} already has a recorded forwarding fact on {x} -- {y}: {relay[x]}")
        relay[x] = {"status": "none"}
        c1.execute("MATCH (a:System)-[r:CONNECTS_TO]-(b:System) WHERE a.name = $x AND b.name = $y "
                   "SET r.relay_json = $j", {"x": x, "y": y, "j": json.dumps(relay)})
        after = _classes(c1)
    finally:
        c1.close()
    if _sha(store_path) != before_sha:
        raise RuntimeError(f"{store_path} changed during the what-if")
    return before, after


def main(argv):
    if not argv or argv[0] not in ("export-reach", "chokepoints"):
        print(__doc__)
        return 3
    try:
        if argv[0] == "export-reach":
            if len(argv) != 3:
                print(__doc__)
                return 3
            inp, transit, info = export_reach(argv[1], argv[2])
            print(f"Wrote {argv[2]}: pre-edit baseline of {argv[1]} (sha256 {info['sha256'][:12]}), "
                  f"{len(inp['rows'])} REACH relationships, {len(inp['cde'])} CDE systems, "
                  f"{len(inp['skip'])} already in scope by other rules, restricted_hops={inp['policy']}.")
            print(f"{argv[1]} unchanged. Query it with Relate: relate --database {argv[2]} --read-only "
                  f"\"<contents of queries/chokepoint.cypher>\"")
            return 0
        rest = argv[1:]
        hop = None
        if "--what-if-no-forward" in rest:
            i = rest.index("--what-if-no-forward")
            if i + 1 >= len(rest):
                print(__doc__)
                return 3
            hop = rest[i + 1]
            rest = rest[:i] + rest[i + 2:]
        if len(rest) != 1:
            print(__doc__)
            return 3
        store_path = rest[0]
        import tempfile
        tmp = tempfile.mkdtemp(prefix="scopemoat-chokepoints-")
        out = os.path.join(tmp, "reach.rl")
        inp, transit, info = export_reach(store_path, out)
        rows = run_query(out)
        print(f"Snapshot: pre-edit baseline {store_path} (sha256 {info['sha256'][:12]}), restricted_hops="
              f"{inp['policy']}, transit paths of 2 to {inp['max_hops'] + 1} hops")
        print(f"ScopeMoat's transit set (rules R4/R4R, from the gate's Relate query): {len(transit)} systems: "
              f"{', '.join(transit)}")
        if not rows:
            print("Relate: no transit paths in this snapshot.")
            return 0
        top = rows[0]
        print(f"Relate, all {top['total_paths']} transit paths returned by CHOKEPOINT_QUERY, grouped by directed hop "
              f"(top {min(5, len(rows))} of {len(rows)} hops):")
        for r in rows[:5]:
            print(f"  {r['hop']:<34} {r['seg']:<10} relay {r['relay']:<10} {r['source_systems']} source systems, "
                  f"{r['paths_through']} of {r['total_paths']} paths: {', '.join(sorted(r['sources']))}")
        same = sorted(top["sources"]) == transit
        print(f"Shared hop sources equal ScopeMoat's transit set: {'yes' if same else 'NO'}")
        if hop:
            x, y = hop.split("->", 1)
            before, after = what_if_no_forward(store_path, x, y)
            changed = sorted(n for n in before if before[n] != after[n])
            count = lambda c, k: sum(1 for v in c.values() if v == k)
            print(f"What if {x} does not forward traffic on to {y} (hypothetical, throwaway copy; store unchanged):")
            for k in ("CDE", "OTHER", "UNRESOLVED", "OUT"):
                print(f"  {k:<10} {count(before, k):>3} -> {count(after, k)}")
            for n in changed:
                print(f"  {n:<20} {before[n]} -> {after[n]}")
            print(f"  {x:<20} {before[x]} -> {after[x]} ({x}'s own restricted link to {y} is unchanged by this fact)")
        return 0
    except Exception as e:
        print(f"ERROR: {type(e).__name__}: {e}")
        return 3
