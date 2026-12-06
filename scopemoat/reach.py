"""Transit reachability decided by Relate (Cypher), for the v5 rule R4/R4R on known facts.

The v5 rules (rules_v5.py) put a system in scope through R4/R4R when, on recorded evidence alone, it can open
traffic toward a neighbour that forwards it, hop by hop, into the CDE. For the known-facts case (best case, no
resolved facts), this module's Cypher answer supplies the R4/R4R members and the paths the verdict shows
(rules_v5.scope_of called with a Provider). For the baseline and for the candidate (baseline with the change
applied), this module writes the per-direction evidence into the Relate working copy inside a transaction that
is always rolled back, then asks Relate one Cypher question:

    which systems outside the current scope reach a CDE system over eligible hops, and by which path?

Python then applies the existing policy to Relate's answer (a system the candidate reaches and the baseline
does not enters scope: BLOCK). Python computes transit paths itself in three cases only, none of which replaces
Relate's rows: (1) the independent second opinion on the same known facts (rules_v5.evaluate calls scope_of
without a Provider; only its classes are compared with Relate's, and its paths are not shown); (2) the worst
case, with missing evidence treated as open (scope_of(worst=True), behind UNRESOLVED); (3) the resolved-fact
witness searches behind REVIEW REQUIRED (rules_v5._witnesses; the route in an [RD] line comes from Python).
Every row Relate returns is schema-checked here (Provider._validate) before it is used.

Evidence written per direction x -> y (one REACH relationship, rid "x->y"), taken from the v5 model unchanged:
  seg     none | restricted | missing | validated     (direction-aware: per-initiator evidence, flat zones, flows)
  op      operation label the hop carries (any, unknown, or a named operation)
  relay   usable | none | unrecorded                  whether x forwards traffic onward to y
  ops     operations a recorded relay forwards (['any'] when no relay is recorded)
  change  the link the change adds, as a sorted endpoint pair [a, b], on the directions that link creates or
          widens; null elsewhere

v5 semantics kept in the query: a hop is eligible when seg is none or restricted (known facts only); every hop
after the first must be forwarded by the system it leaves: a usable relay record, or no relay record on a
restricted hop under restricted_hops=in_scope (v5 C6b); intermediates are outside the CDE; operation labels
narrow along the path exactly as in v5 (_passes and _meet).

Path choice: per system, a path with no restricted hop if one exists (rule R4), otherwise R4R; then the
shortest; then by name. (The Python table reports the first route its search finds, which can be an R4R route
when an all-open one also exists; membership is the same, only the label differs. See
blind/v5/reach_crosscheck.py.)

Fails closed (Unavailable, and the caller returns REVIEW REQUIRED) when: the connection holds a different graph
than the one the model was read from (a Cypher fingerprint of systems, links, flows, security relations and the
baseline node, taken before anything is written); any query error; a revision token or evidence count that does
not match what was written; or a malformed answer (every revision and path row is schema-checked).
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


# Search-size guard. Relate 1.4.0 answers PATH_QUERY by enumerating every candidate trail before it orders and
# keeps one per system, and its SHORTEST forms enumerate too (measured Dec 2, 2026: ANY/ALL SHORTEST, SHORTEST 1 and
# shortestPath all time out at 8 nodes of a fully forwarding clique). On a flat zone whose systems record that they
# forward traffic the trail count grows exponentially (perf/forwarding_clique.py: 5 forwarding systems explore about
# 14,600 trails in 0.7 s; 6 explore about 631,000 in 23 s and 2.7 GB; 7 exhaust memory). Before the query runs, the
# trails it would explore are counted with the same hop rules (first hop: eligible segmentation into a non-CDE
# system; later hops: eligible and forwarded; no relationship repeated, as in Cypher's default match mode), and the
# count stops at the cap. Above the cap the query is not run and the state is held for review (fail closed).
SEARCH_CAP = 50_000


def search_size(rows, cde, skip, policy, max_hops, cap=SEARCH_CAP):
    """Number of candidate trails PATH_QUERY would explore for these evidence rows, counted up to cap + 1."""
    out = {}
    for r in rows:
        out.setdefault(r["x"], []).append(r)
    cde, skip = set(cde), set(skip)

    def forwarded(r):
        return r["seg"] in ELIGIBLE and (r["relay"] == "usable" or (r["relay"] == "unrecorded" and r["seg"] == "restricted"
                                                                    and policy == "in_scope"))
    stack = [(r["y"], 1, frozenset([(r["x"], r["y"])])) for u in sorted(set(out) - skip) for r in out[u]
             if r["seg"] in ELIGIBLE and r["y"] not in cde]
    n = 0
    while stack:
        x, k, used = stack.pop()
        n += 1
        if n > cap:
            return n
        if x in cde or k > max_hops:
            continue
        for r in out.get(x, ()):
            if (r["x"], r["y"]) not in used and forwarded(r):
                stack.append((r["y"], k + 1, used | {(r["x"], r["y"])}))
    return n


class Unavailable(RuntimeError):
    """Relate could not give a trustworthy answer for this rule; the caller must return REVIEW REQUIRED."""


def change_id(a, b):
    """The added link as a structured endpoint pair (sorted), never a delimiter-joined string: service names may
    themselves contain '--', so 'a' + 'b--c' and 'a--b' + 'c' must stay different."""
    return tuple(sorted((a, b)))


def evidence(m, added=(), before=None):
    """Per-direction evidence rows for model m. added: (a, b) pairs of links the change adds; their
    directions carry the change id where they are new or wider than in `before` (a model, or None)."""
    d, relay = m.directions()
    d0 = before.directions()[0] if before is not None else {}
    perm = {"validated": 0, "missing": 1, "restricted": 2, "none": 3}
    added_ids = {frozenset(p): list(change_id(*p)) for p in added}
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


IDENTITY_QUERIES = (
    "MATCH (s:System) RETURN s.name AS a, '' AS t, '' AS b, properties(s) AS p",
    "MATCH (a:System)-[r]->(b:System) WHERE type(r) IN ['CONNECTS_TO', 'SENDS', 'SECURES'] "
    "RETURN a.name AS a, type(r) AS t, b.name AS b, properties(r) AS p",
    "MATCH (b:Baseline) RETURN '' AS a, 'Baseline' AS t, '' AS b, properties(b) AS p",
)


def graph_rows(conn):
    """The graph a connection actually holds, as [a, type, b, properties] rows (systems, links, flows, security
    relations, baseline node), read with Cypher and sorted. Independent of the temporary REACH evidence."""
    rows = []
    for q in IDENTITY_QUERIES:
        for r in conn.execute(q):
            p = {k: v for k, v in (r["p"] or {}).items() if not k.startswith("reach_")}
            rows.append([r["a"], r["t"], r["b"], sorted(p.items())])
    return sorted(rows, key=lambda x: json.dumps(x, sort_keys=True, default=str))


def identity_of(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()[:16]


def graph_identity(conn):
    """Fingerprint of the graph a connection actually holds (graph_rows). Computed before anything is written."""
    return identity_of(graph_rows(conn))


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
        max_hops = self.max_hops or max(1, len(m.zone))
        params = {"eligible": ELIGIBLE, "policy": m.policy, "skip": skip}
        self._policy = m.policy
        query = PATH_QUERY % {"max_hops": max_hops}
        conn = self.conn
        result_rows, rev = [], None
        expected_identity = getattr(m, "source_identity", None)
        try:
            # bind the answer to the graph the model was read from, before anything is written
            actual_identity = graph_identity(conn)
        except Exception as e:
            raise Unavailable(f"Relate could not fingerprint the {self.state} graph: {type(e).__name__}: {e}") from e
        if not expected_identity:
            raise Unavailable(f"the {self.state} model has no trustworthy graph identity: "
                              f"{getattr(m, 'identity_problem', None) or 'not read from a Relate connection'}")
        if actual_identity != expected_identity:
            raise Unavailable(f"the Relate connection holds a different graph than the one the {self.state} model was "
                              f"read from (model {expected_identity}, connection {actual_identity})")
        size = search_size(rows, cde, skip, m.policy, max_hops)
        if size > SEARCH_CAP:
            raise Unavailable(f"the transit search for the {self.state} would explore more than {SEARCH_CAP:,} candidate "
                              f"paths, beyond what Relate's path query can enumerate reliably here; the query was not "
                              f"run (see perf/README.md)")
        tok = token(self.state, rows, cde, skip, m.policy) + actual_identity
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
        try:
            found = self._validate(rev, result_rows, tok, rows, cde, skip)
        except Unavailable:
            raise
        except Exception as e:  # a malformed answer is never trusted
            raise Unavailable(f"Relate returned a malformed answer for the {self.state}: {type(e).__name__}: {e}") from e
        self.record = {"state": self.state, "revision": tok, "graph_identity": actual_identity, "query": query.strip(),
                       "params": params, "rows": [dict(r) for r in result_rows],
                       # added links that created or widened a direction (a redundant re-add changes nothing)
                       "evidence_changes": sorted({tuple(r["change"]) for r in rows if r["change"]}),
                       # per added link: was the pair open / reachable in either direction before and after
                       "pair_conditions": self._pair_conditions(m, added)}
        return found

    def _pair_conditions(self, m, added):
        if self.before is None:
            return []
        d0, d1 = self.before.directions()[0], m.directions()[0]
        out = []
        for pair in sorted({change_id(a, b) for a, b in added}):
            x, y = pair
            segs0 = [d0.get(k, {}).get("seg") for k in ((x, y), (y, x))]
            segs1 = [d1.get(k, {}).get("seg") for k in ((x, y), (y, x))]
            out.append({"pair": list(pair), "open_before": "none" in segs0, "open_after": "none" in segs1,
                        "possible_before": bool({"none", "restricted"} & set(segs0)),
                        "possible_after": bool({"none", "restricted"} & set(segs1))})
        return out

    def _witness_problem(self, path, ev, ch, written, cde):
        """Check the returned witness hop by hop against the evidence this evaluation wrote: each hop exists with
        the same segmentation and change pair; every hop after the first is forwarded; intermediates are outside
        the CDE; operation labels survive the path. This checks Relate's answer; it does not search for paths."""
        policy = self._policy
        labels = None
        for i, (a, b) in enumerate(zip(path, path[1:])):
            w = written.get((a, b))
            if w is None:
                return f"no evidence {a} -> {b} was written"
            if w["seg"] != ev[i] or (w["change"] or None) != (ch[i] or None) or w["seg"] not in ELIGIBLE:
                return f"hop {a} -> {b} does not match its written evidence"
            if i > 0:
                if a in cde:
                    return f"intermediate {a} is in the CDE"
                if not (w["relay"] == "usable" or (w["relay"] == "unrecorded" and w["seg"] == "restricted"
                                                    and policy == "in_scope")):
                    return f"{a} does not forward toward {b}"
                nxt = set()
                for t in labels:
                    for t2 in ([t] if ("any" in w["ops"] or t in w["ops"]) else (w["ops"] if t == "any" else [])):
                        if w["op"] == "any" or t2 == "any" or t2 == w["op"]:
                            nxt.add(t2 if w["op"] == "any" else w["op"])
                labels = nxt
                if not labels:
                    return f"no operation survives {a} -> {b}"
            else:
                labels = {w["op"]}
        return None

    def _validate(self, rev, result_rows, tok, rows, cde, skip):
        if len(rev) != 1 or not isinstance(rev[0], dict) or set(rev[0]) != {"token", "state", "edges", "cde"}:
            raise Unavailable(f"Relate returned a malformed revision answer for the {self.state}: {rev}")
        if rev[0]["token"] != tok or rev[0]["state"] != self.state:
            raise Unavailable(f"Relate answered for a different graph revision than the {self.state} "
                              f"(expected {tok}, got {[r.get('token') if isinstance(r, dict) else r for r in rev]})")
        if rev[0]["edges"] != len(rows) or rev[0]["cde"] != len(cde):
            raise Unavailable(f"Relate holds {rev[0]['edges']} evidence edges and {rev[0]['cde']} CDE systems for the "
                              f"{self.state}; {len(rows)} and {len(cde)} were written")
        names = {r["x"] for r in rows} | {r["y"] for r in rows} | set(cde)
        written = {(r["x"], r["y"]): r for r in rows}  # exact directed pairs; rid strings are for display only
        found = {}
        for r in result_rows:
            if set(r) != {"system", "path", "rels", "evidence", "changes"}:
                raise Unavailable(f"Relate path row has fields {sorted(r)}")
            path, ev, ch, rels = r["path"], r["evidence"], r["changes"], r["rels"]
            ok = (isinstance(r["system"], str) and isinstance(path, list) and len(path) >= 3
                  and all(isinstance(v, str) and v in names for v in path)
                  and isinstance(ev, list) and len(ev) == len(path) - 1 and all(e in ELIGIBLE for e in ev)
                  and isinstance(rels, list) and rels == [f"{a}->{b}" for a, b in zip(path, path[1:])]
                  and isinstance(ch, list) and len(ch) == len(path) - 1
                  and all(c is None or (isinstance(c, list) and len(c) == 2 and all(isinstance(x, str) for x in c))
                          for c in ch))
            if not ok or r["system"] in skip or path[0] != r["system"] or path[-1] not in cde or r["system"] in found:
                raise Unavailable(f"Relate returned a path row that does not answer the question: {r}")
            problem = self._witness_problem(path, ev, ch, written, cde)
            if problem:
                raise Unavailable(f"Relate returned a path that the evidence written for the {self.state} does not "
                                  f"support ({problem}): {' -> '.join(path)}")
            found[r["system"]] = (path, "R4R" if "restricted" in ev else "R4", r)
        return found
