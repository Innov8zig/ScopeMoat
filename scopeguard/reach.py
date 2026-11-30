"""Transit reachability decided by Relate (Cypher), for the v5 rule R4/R4R on known facts.

The v5 rules (rules_v5.py) put a system in scope through R4/R4R when, on recorded evidence alone, it can open
traffic toward a neighbour that forwards it, hop by hop, into the CDE. Since Nov 30 the known-facts version of
that rule is not computed in Python. For the baseline and for the candidate (baseline with the change applied),
this module writes the per-direction evidence into the Relate working copy inside a transaction that is always
rolled back, then asks Relate one Cypher question:

    which systems outside the current scope reach a CDE system over eligible hops, and by which path?

Python then applies the existing policy to Relate's answer (a system the candidate reaches and the baseline
does not enters scope: BLOCK). Relate finds the path; Python never recomputes it.

Evidence written per direction x -> y (one REACH relationship, rid "x->y"), taken from the v5 model unchanged:
  seg     none | restricted | missing | validated     (direction-aware: per-initiator evidence, flat zones, flows)
  op      operation label the hop carries (any, unknown, or a named operation)
  relay   usable | none | unrecorded                  whether x forwards traffic onward to y
  ops     operations a recorded relay forwards (['any'] when no relay is recorded)
  change  the stable id of the link the change adds ("CONNECTS_TO:a--b"), on the directions that link creates
          or widens; null elsewhere

v5 semantics kept in the query: a hop is eligible when seg is none or restricted (known facts only); every hop
after the first must be forwarded by the system it leaves: a usable relay record, or no relay record on a
restricted hop under restricted_hops=in_scope (v5 C6b); intermediates are outside the CDE; operation labels
narrow along the path exactly as in v5 (_passes and _meet).

Path choice: per system, a path with no restricted hop if one exists (rule R4), otherwise R4R; then the
shortest; then by name. (The Python table reports the first route its search finds, which can be an R4R route
when an all-open one also exists; membership is the same, only the label differs. See
blind/v5/reach_crosscheck.py.)

Fails closed: any query error, a revision token that does not match the graph the caller built, or evidence
counts that differ from what was written raise Unavailable, and the caller returns REVIEW REQUIRED.
"""
import hashlib
import json

ELIGIBLE = ["none", "restricted"]

REVISION_QUERY = """
MATCH (rev:ReachRevision)
OPTIONAL MATCH (:System)-[e:REACH]->(:System)
WITH rev, count(e) AS edges
OPTIONAL MATCH (c:System) WHERE c.reach_cde = true
RETURN rev.token AS token, rev.state AS state, edges, count(c) AS cde
"""

PATH_QUERY = """
MATCH p = (u:System)-[first:REACH WHERE first.seg IN $eligible]->(n1:System WHERE NOT n1.reach_cde)
      ((x:System WHERE NOT x.reach_cde)-[hop:REACH WHERE hop.seg IN $eligible
          AND (hop.relay = 'usable' OR (hop.relay = 'unrecorded' AND hop.seg = 'restricted' AND $policy = 'in_scope'))
      ]->(y:System)){1,%(max_hops)d}
WHERE NOT u.name IN $skip AND last(nodes(p)).reach_cde = true
WITH u, p, reduce(labels = [head(relationships(p)).op], r IN tail(relationships(p)) |
       reduce(out = [], t IN labels | out + [t2 IN
         (CASE WHEN 'any' IN r.ops OR t IN r.ops THEN [t] WHEN t = 'any' THEN r.ops ELSE [] END)
         WHERE r.op = 'any' OR t2 = 'any' OR t2 = r.op |
         CASE WHEN r.op = 'any' THEN t2 ELSE r.op END])) AS labels
WHERE size(labels) > 0
WITH u, p ORDER BY size([r IN relationships(p) WHERE r.seg = 'restricted']) > 0, length(p), [v IN nodes(p) | v.name]
WITH u, collect(p)[0] AS p
RETURN u.name AS system,
       [v IN nodes(p) | v.name] AS path,
       [r IN relationships(p) | r.rid] AS rels,
       [r IN relationships(p) | r.seg] AS evidence,
       [r IN relationships(p) | r.change] AS changes
ORDER BY system
"""


class Unavailable(RuntimeError):
    """Relate could not give a trustworthy answer for this rule; the caller must return REVIEW REQUIRED."""


def change_id(a, b):
    x, y = sorted((a, b))
    return f"CONNECTS_TO:{x}--{y}"


def evidence(m, added=(), before=None):
    """Per-direction evidence rows for model m. added: (a, b) pairs of links the change adds; their
    directions carry the change id where they are new or wider than in `before` (a model, or None)."""
    d, relay = m.directions()
    d0 = before.directions()[0] if before is not None else {}
    perm = {"validated": 0, "missing": 1, "restricted": 2, "none": 3}
    added_ids = {frozenset(p): change_id(*p) for p in added}
    rows = []
    for (x, y), v in sorted(d.items()):
        rec = relay.get((x, y))
        status = rec["status"] if rec and rec["status"] in ("usable", "none") else "unrecorded"
        cid = added_ids.get(frozenset((x, y)))
        if cid and (x, y) in d0 and perm[v["seg"]] <= perm[d0[(x, y)]["seg"]] and v["op"] == d0[(x, y)]["op"]:
            cid = None  # the added link neither creates nor widens this direction
        rows.append({"x": x, "y": y, "rid": f"{x}->{y}", "seg": v["seg"], "op": v["op"], "relay": status,
                     "ops": list(rec["ops"]) if rec else ["any"], "change": cid})
    return rows


def token(state, rows, cde, skip, policy):
    blob = json.dumps({"state": state, "rows": rows, "cde": sorted(cde), "skip": sorted(skip), "policy": policy},
                      sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


class Provider:
    """One evaluation state (baseline or candidate) on a Relate working connection.

    Called by rules_v5.scope_of after the R1/R1S/R2/R2C/R3 seeds: returns {system: (path, rule)} for the
    systems Relate finds reaching the CDE. The query, its parameters and the rows are kept in .record
    (shown with --explain)."""

    def __init__(self, conn, state, ops=(), apply_op=None, before=None, max_hops=None):
        self.conn, self.state, self.ops, self.apply_op, self.before = conn, state, list(ops), apply_op, before
        self.max_hops = max_hops
        self.record = None

    def __call__(self, m, skip, cde):
        added = [(o["source"], o["target"]) for o in self.ops if o["op"] == "add" and o["rel"] == "CONNECTS_TO"]
        rows = evidence(m, added, self.before)
        skip = sorted(skip)
        tok = token(self.state, rows, cde, skip, m.policy)
        max_hops = self.max_hops or max(1, len(m.zone))
        params = {"eligible": ELIGIBLE, "policy": m.policy, "skip": skip}
        query = PATH_QUERY % {"max_hops": max_hops}
        conn = self.conn
        result_rows, rev = [], None
        try:
            conn.autocommit = False
            try:
                for op in self.ops:  # the candidate: the change applied to the working copy
                    self.apply_op(conn, op)
                conn.execute("UNWIND $rows AS r MATCH (a:System {name: r.x}), (b:System {name: r.y}) "
                             "CREATE (a)-[:REACH {rid: r.rid, seg: r.seg, op: r.op, relay: r.relay, ops: r.ops, "
                             "change: r.change}]->(b)", {"rows": rows})
                conn.execute("MATCH (s:System) SET s.reach_cde = s.name IN $cde", {"cde": sorted(cde)})
                conn.execute("CREATE (:ReachRevision {token: $t, state: $s})", {"t": tok, "s": self.state})
                rev = list(conn.execute(REVISION_QUERY))
                result_rows = list(conn.execute(query, params))
            finally:
                conn.rollback()
                conn.autocommit = True
        except Unavailable:
            raise
        except Exception as e:  # any Relate failure: fail closed
            raise Unavailable(f"Relate query failed for the {self.state}: {type(e).__name__}: {e}") from e
        if len(rev) != 1 or rev[0]["token"] != tok or rev[0]["state"] != self.state:
            raise Unavailable(f"Relate answered for a different graph revision than the {self.state} "
                              f"(expected {tok}, got {[r.get('token') for r in rev]})")
        if rev[0]["edges"] != len(rows) or rev[0]["cde"] != len(cde):
            raise Unavailable(f"Relate holds {rev[0]['edges']} evidence edges and {rev[0]['cde']} CDE systems for the "
                              f"{self.state}; {len(rows)} and {len(cde)} were written")
        found = {}
        for r in result_rows:
            path, ev = r["path"], r["evidence"]
            if r["system"] in skip or not path or path[0] != r["system"] or path[-1] not in cde:
                raise Unavailable(f"Relate returned a path that does not answer the question: {r}")
            found[r["system"]] = (path, "R4R" if "restricted" in ev else "R4", r)
        self.record = {"state": self.state, "revision": tok, "query": query.strip(),
                       "params": params, "rows": [dict(r) for r in result_rows]}
        return found
