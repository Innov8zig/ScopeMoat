"""Scope classes on recorded facts computed by Relate (Cypher), as an independent second implementation.

The commit gate takes its confirmed scope (which systems enter scope or move into the CDE) from these queries:
scopemoat/rules_v5.evaluate calls known_scope() on the baseline and on the changed model, and the Python rules
recompute the same sets independently. Any disagreement fails closed to REVIEW REQUIRED (never PASS). Parity over
every frozen state: python -m experiments.relate_classes_parity.

  R1          card data systems: stores or processes PAN, or an endpoint of a PAN/SAD flow
  R1S / R2    open link (segmentation none, either direction) to a card data system: CDE
  R2C         a possible link (none or restricted, either direction) to a CDE system: other in scope
  R3          provides security services to a CDE system: other in scope
  R4 / R4R    reaches the CDE through other systems: reach.PATH_QUERY, unchanged

What stays in Python, and why: the per-direction evidence (rules_v5.Model.directions, the same rows the gate writes)
and the worst-case set behind UNRESOLVED. The worst case treats every unrecorded fact as open, and Relate 1.4.0
answers quantified path patterns by enumerating trails: on Brightline the worst-case transit search explores more
than two million trails (measured Dec 3, 2026), so it is not asked of Relate.
"""
import relate

from scopemoat import reach

R1_QUERY = """
MATCH (s:System)
WHERE s.pan OR EXISTS { (s)-[f:SENDS]-(:System) WHERE f.data IN ['PAN', 'SAD'] AND f.self = false }
RETURN s.name AS system ORDER BY system
"""

OPEN_TO_CHD_QUERY = """
MATCH (s:System)-[r:REACH WHERE r.seg = 'none']-(c:System)
WHERE c.name IN $chd AND NOT s.name IN $chd
RETURN DISTINCT s.name AS system ORDER BY system
"""

R2C_QUERY = """
MATCH (s:System)-[r:REACH WHERE r.seg IN ['none', 'restricted']]-(c:System)
WHERE c.name IN $cde AND NOT s.name IN $cde
RETURN DISTINCT s.name AS system ORDER BY system
"""

R3_QUERY = """
MATCH (p:System)-[:SECURES]->(c:System)
WHERE c.name IN $cde AND NOT p.name IN $scope
RETURN DISTINCT p.name AS system ORDER BY system
"""


class Unavailable(RuntimeError):
    """Relate could not answer within the search-size guard."""


def inputs(m):
    """Everything the queries read, as plain JSON-ready data (also exported for the browser explorer)."""
    return {
        "systems": [{"name": n, "zone": z or "", "pan": n in m.pan} for n, z in sorted(m.zone.items())],
        "flows": [{"s": f["source"], "t": f["target"], "d": f["data"]} for f in m.flows],
        "secures": [{"a": a, "b": b} for a, b in m.secures],
        "rows": reach.evidence(m),
        "policy": m.policy,
        "max_hops": max(1, len(m.zone)),
    }


LOAD = [
    ("UNWIND $systems AS n CREATE (:System {name: n.name, zone: n.zone, pan: n.pan})", "systems"),
    ("UNWIND $flows AS f MATCH (a:System {name: f.s}), (b:System {name: f.t}) "
     "CREATE (a)-[:SENDS {data: f.d, self: f.s = f.t}]->(b)", "flows"),
    ("UNWIND $secures AS p MATCH (a:System {name: p.a}), (b:System {name: p.b}) CREATE (a)-[:SECURES]->(b)", "secures"),
    ("UNWIND $rows AS r MATCH (a:System {name: r.x}), (b:System {name: r.y}) "
     "CREATE (a)-[:REACH {rid: r.rid, seg: r.seg, op: r.op, relay: r.relay, ops: r.ops, change: r.change}]->(b)", "rows"),
]
MARK_CDE = "MATCH (s:System) SET s.reach_cde = s.name IN $cde"


def plan():
    """The query plan, in order. scopemoat/explorer runs these exact strings in Relate's WebAssembly build."""
    return {"load": [{"query": q, "param": k} for q, k in LOAD], "r1": R1_QUERY, "open_to_chd": OPEN_TO_CHD_QUERY,
            "r2c": R2C_QUERY, "r3": R3_QUERY, "mark_cde": MARK_CDE, "path": reach.PATH_QUERY,
            "eligible": list(reach.ELIGIBLE)}


def known_scope(m):
    """{'cde': set, 'other': set, 'transit': {system: path}} on recorded facts, computed by Relate queries."""
    data = inputs(m)
    c = None
    try:
        c = relate.connect(":memory:")
        for q, k in LOAD:
            c.execute(q, {k: data[k]})
        chd = {r["system"] for r in c.execute(R1_QUERY)}
        cde = chd | {r["system"] for r in c.execute(OPEN_TO_CHD_QUERY, {"chd": sorted(chd)})}
        other = {r["system"] for r in c.execute(R2C_QUERY, {"cde": sorted(cde)})}
        other |= {r["system"] for r in c.execute(R3_QUERY, {"cde": sorted(cde), "scope": sorted(cde | other)})}
        skip = sorted(cde | other)
        if reach.search_size(data["rows"], cde, skip, m.policy, data["max_hops"]) > reach.SEARCH_CAP:
            raise Unavailable("transit search above the search-size guard")
        c.execute(MARK_CDE, {"cde": sorted(cde)})
        transit = {r["system"]: r["path"] for r in c.execute(reach.PATH_QUERY % {"max_hops": data["max_hops"]},
                   {"eligible": list(reach.ELIGIBLE), "policy": m.policy, "skip": skip})}
        return {"cde": cde, "other": other | set(transit), "transit": transit}
    except Unavailable:
        raise
    except Exception as e:  # any Relate failure: fail closed to REVIEW REQUIRED, as reach.Provider does
        raise Unavailable(f"Relate query failed computing the confirmed scope: {type(e).__name__}: {e}") from e
    finally:
        if c is not None:
            c.close()


def classes(m, worst):
    """CDE / OTHER / UNRESOLVED / OUT for every system: in-scope classes from Relate, UNRESOLVED from `worst`
    (the rules_v5 worst-case scope, computed in Python)."""
    k = known_scope(m)
    return {n: ("CDE" if n in k["cde"] else "OTHER" if n in k["other"] else "UNRESOLVED" if n in worst else "OUT")
            for n in m.zone}
