"""PROTOTYPE v3 for the blind-review classification (CLASSIFICATION.md draft 3). NOT the engine.
Loaded only by blind/prototype/run_prototype.py, which patches the engine in memory for one run.
Rules under test:
R-A  (C7a) a flow with no recorded link adds a link with segmentation 'missing' and onward 'unknown'.
     Best case: no link. Worst case: open. So an ambiguous transfer is REVIEW, never BLOCK by itself.
R-B  (C1c flat zones) same-zone pairs with no explicit link are an implicit open link, onward 'unknown'.
     Explicit evidence between a same-zone pair overrides the zone.
R-C  (C2a, C7b, C6b) a system with a link (open or restricted) to an in-scope transit system is in scope.
     CDE members are transit. Another system is transit only if the link it reached the CDE by records
     onward access as 'usable'. Open links default to onward 'unknown' (an open link alone does not prove
     traffic can traverse it, C7b). Restricted links default per restricted_hops (in_scope -> usable).
     Paths may cross any number of intermediaries if every traversed link is 'usable'.
     Worst case: missing -> open and every onward 'unknown' -> usable, so unproven chains are UNRESOLVED.
R-D  (C7b, C2c, C2d) an added link that gives a system outside best-case scope new reachability (different
     zone, no prior link) to a system that is in scope, or unresolved by a path not running through it, is
     REVIEW for the system that gained access, with a reason naming what it can now reach (by role) and the
     missing fact that could change the verdict.
R-E  (C7d) reductions are reported, pending validation.
Link evidence: segmentation (validated/restricted/none/missing) + onward (usable/none/unknown).
"""
import itertools
from scopeguard import engine as E
from scopeguard.engine import Finding

RULES = {"R-A": True, "R-B": True, "R-C": True, "R-D": True, "R-E": True, "R-F": False}
ONWARD = {}   # {baseline_label: {frozenset(pair): 'usable'|'none'}} applied by the runner via SET r.onward

def edges(conn, worst):
    pol = E.hop_policy(conn)
    e = {}
    for r in conn.execute("MATCH (a:System)-[r:CONNECTS_TO]->(b:System) RETURN a.name AS a, b.name AS b, "
                          "r.segmentation AS s, r.onward AS o"):
        e.setdefault(frozenset((r["a"], r["b"])), []).append((r["s"], r["o"]))
    z = {}
    for r in conn.execute("MATCH (s:System) RETURN s.name AS n, s.zone AS z"):
        z.setdefault(r["z"], []).append(r["n"])
    for ns in (z.values() if RULES["R-B"] else []):
        for a, b in itertools.combinations(sorted(ns), 2):
            e.setdefault(frozenset((a, b)), [("none", None)])
    # flows after zones: a known flat-zone path is never downgraded to 'missing' by a flow
    flows = set()
    for r in conn.execute("MATCH (a:System)-[:SENDS]->(b:System) RETURN a.name AS a, b.name AS b"):
        k = frozenset((r["a"], r["b"]))
        flows.add(k)
        if RULES["R-A"] and len(k) == 2 and k not in e:
            e[k] = [("missing", None)]
    out = {}
    for k, ls in e.items():
        kinds, usable = set(), False
        for seg, onw in ls:
            if seg == "missing" and not worst and RULES["R-F"] and k in flows:
                seg = "restricted"   # R-F: a link carrying a recorded flow is known connectivity
            if seg == "validated" or (seg == "missing" and not worst):
                continue
            kind = "restricted" if seg == "restricted" else "open"
            kinds.add(kind)
            if not RULES["R-C"]:
                onw = "usable"   # ablation: every link traversable, the old R4 behavior
            if onw == "usable" or (onw is None and (worst or (kind == "restricted" and pol == "in_scope"))):
                usable = True
        if kinds:
            out[k] = ("open" if "open" in kinds else "restricted", usable)
    return out

def compute_scope(conn, missing_is_open=False):
    E_ = edges(conn, missing_is_open)
    adj = {}
    for k, v in E_.items():
        a, b = sorted(k)
        adj.setdefault(a, []).append((b, v)); adj.setdefault(b, []).append((a, v))
    for n in adj: adj[n].sort()
    scope = {}
    for r in conn.execute("MATCH (s:System) WHERE s.stores_pan = true OR s.processes_pan = true RETURN s.name AS n ORDER BY n"):
        scope[r["n"]] = Finding(r["n"], "R1")
    for r in conn.execute("MATCH (a:System)-[:SENDS {data:'PAN'}]->(b:System) RETURN a.name AS a, b.name AS b ORDER BY a, b"):
        scope.setdefault(r["b"], Finding(r["b"], "R1", [r["a"], r["b"]]))
        scope.setdefault(r["a"], Finding(r["a"], "R1", [r["a"], r["b"]]))
    chd = sorted(scope)
    for r in conn.execute("MATCH (c:System), (s:System) WHERE c.name IN $chd AND s.zone = c.zone AND NOT s.name IN $chd "
                          "RETURN s.name AS n, c.name AS c, s.zone AS z ORDER BY n, c", {"chd": chd}):
        k = frozenset((r["n"], r["c"]))
        if k in E_ and E_[k][0] == "open":
            scope.setdefault(r["n"], Finding(r["n"], "R1S", [r["n"], r["c"]], r["z"]))
    for c in chd:
        for s, (kind, _) in adj.get(c, []):
            if kind == "open" and s not in chd:
                scope.setdefault(s, Finding(s, "R2", [s, c]))
    cde = sorted(scope)
    transit = set(cde)
    restricted_path = {c: False for c in cde}
    frontier = list(cde)
    while frontier:
        nxt = []
        for t in sorted(frontier):
            for n, (kind, usable) in adj.get(t, []):
                rp = restricted_path[t] or kind == "restricted"
                if n not in scope:
                    rule = "R2C" if t in cde else ("R4R" if rp else "R4")
                    path = [n] + (scope[t].path if t not in cde and scope[t].path else [t])
                    scope[n] = Finding(n, rule, path if path[-1] != n else [n, t])
                    restricted_path[n] = rp
                if usable and n not in transit and n not in cde:
                    transit.add(n); restricted_path[n] = rp; nxt.append(n)
        frontier = nxt
    for r in conn.execute("MATCH (s:System)-[:SECURES]->(c:System) WHERE c.name IN $cde AND NOT s.name IN $cde "
                          "RETURN s.name AS n, c.name AS c ORDER BY n, c", {"cde": cde}):
        scope.setdefault(r["n"], Finding(r["n"], "R3", [r["n"], r["c"]]))
    if missing_is_open:
        # worst case: anything reachable from an in-scope system over any link is potentially in scope
        frontier = sorted(scope)
        seen = set(scope)
        while frontier:
            nxt = []
            for t in frontier:
                for n, _ in adj.get(t, []):
                    if n not in seen:
                        seen.add(n); scope[n] = Finding(n, "R4", [n] + (scope[t].path or [t])); nxt.append(n)
            frontier = nxt
    return scope

_orig_evaluate = E.evaluate
def evaluate(conn, ops, replaces=None):
    zone = {r["n"]: r["z"] for r in conn.execute("MATCH (s:System) RETURN s.name AS n, s.zone AS z")}
    linked = {frozenset((r["a"], r["b"])) for r in conn.execute("MATCH (a:System)-[:CONNECTS_TO]-(b:System) RETURN a.name AS a, b.name AS b")}
    before_worst = E.compute_scope(conn, missing_is_open=True)
    r = _orig_evaluate(conn, ops, replaces)
    r.reductions = []
    if r.problems:
        return r
    for n, f in (r.before.items() if RULES["R-E"] else []):
        if n not in r.after or (f.category == "CDE" and r.after[n].category != "CDE"):
            r.reductions.append(n)
    if RULES["R-D"] and r.verdict == E.PASS:
        secures = {}
        for row in conn.execute("MATCH (a:System)-[:SECURES]->(b:System) RETURN a.name AS a, b.name AS b ORDER BY b"):
            secures.setdefault(row["a"], []).append(row["b"])
        for op in ops:
            if op.get("op") != "add" or op.get("rel") != "CONNECTS_TO":
                continue
            a, b = op["source"], op["target"]
            if zone.get(a) == zone.get(b) or frozenset((a, b)) in linked:
                continue   # no new reachability: same flat zone or an existing link
            for e, o in ((a, b), (b, a)):
                if e in r.after:
                    continue   # e is already in best-case scope; nothing new to resolve for e
                if o in r.after:
                    f, worst_only = r.after[o], False
                elif o in before_worst and e not in (before_worst[o].path or []):
                    f, worst_only = before_worst[o], True   # o's potential access does not run through e
                else:
                    continue
                fact = missing_fact(e, o, f, secures, worst_only, conn)
                r.review[e] = Finding(e, "R4W", [e, o], fact)
        if r.review:
            r.verdict, r.summary = E.REVIEW, f"{len(r.review)} system(s) gain access whose effect on the CDE is unresolved"
    return r

def missing_fact(e, o, f, secures, worst_only, conn):
    """Who gained access (e), to what (o, by its role), and the fact that would change the verdict."""
    parts = []
    cde_served = [c for c in secures.get(o, [])]
    if cde_served:
        parts.append(f"{e} can now reach {o}, which provides security services to {', '.join(cde_served)}. "
                     f"Missing fact: whether {e} can affect those services (for example identities or access "
                     f"for those systems) (C2c, C2d).")
    path = " -> ".join(f.path) if f.path else o
    if worst_only:
        gaps = []
        for x, y in zip(f.path, f.path[1:]):
            for row in conn.execute("MATCH (:System {name:$a})-[r:CONNECTS_TO]-(:System {name:$b}) "
                                    "WHERE r.segmentation = 'missing' RETURN count(r) AS c", {"a": x, "b": y}):
                if row["c"]:
                    gaps.append(f"{x} -- {y}")
        parts.append(f"{e} can now reach {o}, which is in scope only if missing evidence is open ({path}). "
                     f"Missing fact: segmentation evidence on {', '.join(gaps) or 'that path'}, and whether {e} "
                     f"can use {o}'s access (C7b).")
    elif f.category == "CDE":
        parts.append(f"{e} can now reach CDE system {o} (C2a).")
    elif not cde_served:
        parts.append(f"{e} can now reach {o}, which is in scope ({path}). Missing fact: whether {e} can use "
                     f"{o}'s onward access to the CDE (C7b).")
    return " ".join(parts)

_orig_reason = Finding.reason
def _reason(self):
    if self.rule == "R4W":
        return self.segment
    return _orig_reason(self)

def install():
    E.compute_scope = compute_scope
    E.evaluate = evaluate
    Finding.reason = _reason
