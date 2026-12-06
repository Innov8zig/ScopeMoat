"""ScopeMoat scoping rules (v5), ported from blind/v5/proto_v5.py on Nov 29, 2026.

These are the rules the engine uses by default: scopemoat/engine.py installs them when it is imported.
Rules: blind/v4/FORMAT.md as amended by blind/v5/README.md; reviewed in blind/v5 and scored once on the
frozen held-out set (blind/heldout/results, prototype sha256 b449d8977851).

Differences from the prototype (port fixes, no rule change):
- the per-change budget record (Result.budget) is reset at the start of every evaluation, so a case with no
  route search no longer reports the previous case's numbers;
- Result.budget carries "searched": False when no route search ran.
The prototype file is kept unchanged so the recorded scores can be reproduced.
"""
import json
import time as _time
import os

import relate

from scopemoat import environment, reach, relate_scope
from scopemoat import engine as E
from scopemoat.engine import Finding, Result

RANK = {"OUT": 0, "UNRESOLVED": 1, "OTHER": 2, "CDE": 3}
PERMISSIVE = {"none": 3, "restricted": 2, "missing": 1, "validated": 0}


# ---------------------------------------------------------------- model -----------------------------
class Model:
    """In-memory view of the graph with directional evidence. Built from a Relate connection."""

    def __init__(self):
        self.zone, self.pan, self.links, self.flows, self.secures = {}, set(), [], [], []
        self.policy = E.DEFAULT_HOP_POLICY
        self.conflicts = []
        self.common = set()  # systems with one recorded forwarding policy for every ingress and egress

    @classmethod
    def from_conn(cls, conn):
        """Read the model. The graph fingerprint is taken before and after the reads; if it cannot be taken, or
        the graph changed while it was read, the model carries no identity and the Relate check returns REVIEW."""
        m = cls()
        m.source_identity, m.identity_problem = None, None
        try:
            first = reach.graph_rows(conn)
        except Exception as e:
            first, m.identity_problem = None, f"the graph fingerprint could not be read: {type(e).__name__}: {e}"
        for r in conn.execute("MATCH (s:System) RETURN s.name AS n, s.zone AS z, s.stores_pan AS s, s.processes_pan AS p, "
                              "s.forwarding AS fw"):
            m.zone[r["n"]] = r["z"]
            if r["fw"] == "common":
                m.common.add(r["n"])
            if r["s"] or r["p"]:
                m.pan.add(r["n"])
        for r in conn.execute("MATCH (a:System)-[r:CONNECTS_TO]->(b:System) RETURN a.name AS a, b.name AS b, "
                              "r.segmentation AS s, r.from_json AS f, r.operation AS o, r.relay_json AS rl"):
            m.links.append({"a": r["a"], "b": r["b"], "segmentation": r["s"],
                            "from": json.loads(r["f"]) if r["f"] else {}, "operation": r["o"] or "any",
                            "relay": json.loads(r["rl"]) if r["rl"] else {}})
        for r in conn.execute("MATCH (a:System)-[r:SENDS]->(b:System) RETURN a.name AS a, b.name AS b, r.data AS d, r.mechanism AS m"):
            m.flows.append({"source": r["a"], "target": r["b"], "data": r["d"], "mechanism": r["m"] or "unknown"})
        for r in conn.execute("MATCH (a:System)-[:SECURES]->(b:System) RETURN a.name AS a, b.name AS b"):
            m.secures.append((r["a"], r["b"]))
        m.policy = E.hop_policy(conn)
        if first is not None:
            try:
                second = reach.graph_rows(conn)
            except Exception as e:
                second, m.identity_problem = None, f"the graph fingerprint could not be read: {type(e).__name__}: {e}"
            if second is not None and second != first:
                m.identity_problem = "the graph changed while the model was being read"
            elif second is not None:
                gap = m._disagrees_with(first)
                if gap:  # the model reads and the fingerprint reads are independent: they must describe one graph
                    m.identity_problem = f"the model read from Relate does not match the graph's own rows ({gap})"
                else:
                    m.source_identity = reach.identity_of(first)
        return m

    def _disagrees_with(self, rows):
        """Rebuild the model from the fingerprint rows (graph_rows) and name the first part that differs."""
        zone, pan, common, links, flows, secures, policy = {}, set(), set(), [], [], [], E.DEFAULT_HOP_POLICY
        for a, t, b, props in rows:
            p = dict(props)
            if t == "":
                zone[a] = p.get("zone")
                if p.get("forwarding") == "common":
                    common.add(a)
                if p.get("stores_pan") or p.get("processes_pan"):
                    pan.add(a)
            elif t == "CONNECTS_TO":
                links.append({"a": a, "b": b, "segmentation": p.get("segmentation"),
                              "from": json.loads(p["from_json"]) if p.get("from_json") else {},
                              "operation": p.get("operation") or "any",
                              "relay": json.loads(p["relay_json"]) if p.get("relay_json") else {}})
            elif t == "SENDS":
                flows.append({"source": a, "target": b, "data": p.get("data"), "mechanism": p.get("mechanism") or "unknown"})
            elif t == "SECURES":
                secures.append((a, b))
            elif t == "Baseline" and p.get("restricted_hops"):
                policy = p["restricted_hops"]

        def same(x, y):
            key = lambda v: json.dumps(v, sort_keys=True, default=str)
            return sorted(map(key, x)) == sorted(map(key, y))
        for name, ok in (("systems", zone == self.zone), ("PAN systems", pan == self.pan),
                         ("common forwarders", common == self.common), ("links", same(links, self.links)),
                         ("data flows", same(flows, self.flows)), ("security relations", same(secures, self.secures)),
                         ("hop policy", policy == self.policy)):
            if not ok:
                return name
        return None

    def conflicts_now(self):
        self.directions()
        return list(self.conflicts)

    def copy(self):
        c = Model()
        c.zone, c.pan, c.policy, c.common = dict(self.zone), set(self.pan), self.policy, set(self.common)
        c.source_identity = getattr(self, "source_identity", None)
        c.identity_problem = getattr(self, "identity_problem", None)
        c.links = [json.loads(json.dumps(l)) for l in self.links]
        c.flows = [dict(f) for f in self.flows]
        c.secures = list(self.secures)
        c.conflicts = []
        return c

    # directions: {(x, y): {"seg", "op", "src"}}; relay: {(n, y): {"status", "ops"}} for n forwarding toward y
    def directions(self):
        if getattr(self, "_dir_cache", None) is not None:
            d, relay = self._dir_cache
            return dict(d), dict(relay)  # shallow copies: callers replace values, never mutate them
        self.conflicts = []
        self._dir_cache = self._directions()
        return self.directions()

    def _directions(self):
        d, relay = {}, {}
        for l in self.links:
            a, b = l["a"], l["b"]
            for x, y in ((a, b), (b, a)):
                seg = l["from"].get(x, l["segmentation"])
                cur = d.get((x, y))
                if cur is None or PERMISSIVE[seg] > PERMISSIVE[cur["seg"]]:
                    d[(x, y)] = {"seg": seg, "op": l["operation"], "src": "link"}
                if x in l["relay"]:
                    relay[(x, y)] = {"status": l["relay"][x].get("status", "unknown"), "ops": l["relay"][x].get("ops", ["any"])}
        by_zone = {}
        for n, z in self.zone.items():
            by_zone.setdefault(z, []).append(n)
        for ns in by_zone.values():
            for x in ns:
                for y in ns:
                    if x != y and (d.get((x, y)) is None or d[(x, y)]["seg"] == "missing"):
                        d[(x, y)] = {"seg": "none", "op": "any", "src": "zone"}  # evidence gaps never erase zone reachability
        for f in self.flows:
            s, t = f["source"], f["target"]
            if s == t:
                continue
            cur = d.get((s, t))
            if f["mechanism"] == "direct":
                if cur is not None and cur["seg"] == "validated":
                    # a documented direct transfer against a verified denial: an evidence conflict (C4d, C7a).
                    # Keep the denial in the graph and report the conflict; never resolve it silently.
                    self.conflicts.append(f"conflict: documented direct transfer {s} -> {t} ({f['data']}) "
                                          f"against a verified denial of {s} -> {t}")
                elif cur is None or cur["seg"] == "missing":
                    d[(s, t)] = {"seg": "restricted", "op": (cur or {}).get("op", "transfer"), "src": "flow:direct"}
            elif cur is None:
                d[(s, t)] = {"seg": "missing", "op": "transfer", "src": f"flow:{f['mechanism']}"}
            # Decision D: a flow never creates a reverse direction by itself.
        return d, relay


# ---------------------------------------------------------------- scope -----------------------------
def _meet(t, e):
    """Traffic labelled t crossing a link that carries e. 'any' carries every operation."""
    if e == "any":
        return t
    if t == "any" or t == e:
        return e
    return None


def _passes(ops, t):
    """Labels that leave a relay forwarding `ops` when traffic labelled t arrives. Open traffic ('any') can
    be any operation, so a relay that forwards only some operations narrows it to those."""
    if "any" in ops or t in ops:
        return {t}
    if t == "any":
        return set(ops)
    return set()


def _relay_fact(m, n, u, y):
    """The unknown that decides whether n forwards traffic arriving from u onward to y. One fact per
    ingress-relay-egress step, unless the fixture records one forwarding policy for n."""
    return ("relay", n, "*", "*") if n in m.common else ("relay", n, u, y)


class _Scope(dict):
    """{system: Finding}, plus the transit table: nxt[(n, u, t)] set means n forwards traffic that entered
    from u labelled t onward to the CDE."""
    nxt, cde = None, None


def scope_of(m, worst, extra=None, transit=None):
    """Best (worst=False) or worst (worst=True) case scope as {system: Finding}.
    transit: a scopemoat.reach.Provider. When given for the known-facts case (worst=False, no resolved facts),
    R4/R4R membership and paths come from Relate's Cypher answer and the Python transit table is not built.
    extra: resolved facts, each ("dir", x, y) | ("relay", n, u, y) or ("relay", n, "*", "*") | ("op", x, y) |
    ("sec", x, p)."""
    d, relay = m.directions()
    facts = extra if isinstance(extra, (list, tuple, set, frozenset)) else ([extra] if extra else [])
    sec_facts, relay_facts, op_facts = set(), set(), set()
    for fct in facts:
        k = fct[0]
        if k == "dir" and (fct[1], fct[2]) in d and d[(fct[1], fct[2])]["seg"] == "missing":  # only evidence present here
            d[(fct[1], fct[2])] = dict(d[(fct[1], fct[2])], seg="none")
        elif k == "relay":
            relay_facts.add(tuple(fct))
        elif k == "op":
            op_facts.add((fct[1], fct[2]))
        elif k == "sec":
            sec_facts.add((fct[1], fct[2]))

    def possible(x, y):
        s = d.get((x, y))
        return bool(s) and (s["seg"] in ("none", "restricted") or (worst and s["seg"] == "missing"))

    def opened(x, y):
        s = d.get((x, y))
        return bool(s) and (s["seg"] == "none" or (worst and s["seg"] == "missing"))

    def label(x, y):
        e = d[(x, y)]["op"]
        if e == "unknown" and (worst or (x, y) in op_facts):
            return "any"  # resolved: the link can carry whatever the next relay forwards
        return e

    def forwards(n, u, y):
        rec = relay.get((n, y))
        if rec and rec["status"] in ("none", "usable"):
            return rec["status"] == "usable"
        if d.get((n, y), {}).get("seg") == "restricted" and m.policy == "in_scope":
            return True  # C6b default for restricted links
        return worst or _relay_fact(m, n, u, y) in relay_facts

    def leaving(n, u, y, t):
        """Labels on n -> y for traffic that entered n from u labelled t."""
        if not possible(n, y) or not forwards(n, u, y):
            return set()
        rec = relay.get((n, y))
        out = set()
        for t2 in _passes(rec["ops"] if rec else ["any"], t):
            t3 = _meet(t2, label(n, y))
            if t3 is not None:
                out.add(t3)
        return out

    nbrs = {}
    for (x, y) in d:
        nbrs.setdefault(x, set()).add(y)
        nbrs.setdefault(y, set()).add(x)

    scope = {}
    chd = set(m.pan)
    for f in m.flows:
        if f["data"] in ("PAN", "SAD"):
            chd.update((f["source"], f["target"]))
    for n in sorted(chd):
        scope[n] = Finding(n, "R1")
    for c in sorted(chd):
        for s in sorted(nbrs.get(c, ())):
            if s in scope:
                continue
            if m.zone.get(s) == m.zone.get(c) and (opened(s, c) or opened(c, s)):
                scope[s] = Finding(s, "R1S", [s, c], m.zone[s])
            elif opened(s, c) or opened(c, s):
                scope[s] = Finding(s, "R2", [s, c])
    cde = set(scope)
    for c in sorted(cde):
        for s in sorted(nbrs.get(c, ())):
            if s not in scope and (possible(s, c) or possible(c, s)):
                scope[s] = Finding(s, "R2C", [s, c])
    for p, c in sorted(m.secures):
        if c in cde and p not in scope:
            scope[p] = Finding(p, "R3", [p, c])
    if transit is not None and not worst and not facts:
        found = transit(m, set(scope), set(cde))
        for u in sorted(found):
            if u not in scope:
                path, rule, _row = found[u]
                scope[u] = Finding(u, rule, list(path))
        nxt = None
    else:
        nxt = _python_transit(m, scope, cde, d, nbrs, possible, label, leaving)
    # security impact (C2c/C2d): access to a provider of security services for the CDE
    providers = {}
    for p, c in m.secures:
        if c in cde:
            providers.setdefault(p, []).append(c)
    for u in sorted(nbrs):
        if u in scope:
            continue
        for p in sorted(providers):
            if possible(u, p) and (worst or (u, p) in sec_facts):
                scope[u] = Finding(u, "R3U", [u, p], ", ".join(sorted(providers[p])))
                break
    out = _Scope(scope)
    out.nxt, out.cde = nxt, cde
    return out



def _python_transit(m, scope, cde, d, nbrs, possible, label, leaving):
    """v5 transit (R4/R4R) computed in Python: used for the worst case, for resolved-fact searches (REVIEW), and
    since v1.0.5 as the independent second opinion on the known-facts case, which evaluate() also asks Relate for
    (scopemoat/reach.py, scopemoat/relate_scope.py)."""
    relay = m.directions()[1]
    # C2b: nxt[(n, u, t)] set if n forwards traffic that entered from u labelled t onward to the CDE; fixed point
    labels = {"any", "unknown"} | {v["op"] for v in d.values()} | {o for r in relay.values() for o in r["ops"]}
    nxt = {}
    # worklist: (n, u, t) becomes routable when some step n -> y leaves with t3 and y is CDE or (y, n, t3) is
    succ = {}
    for (u, n) in d:
        succ.setdefault(n, set()).add(u)
    todo = []

    def try_state(n, u, t):
        if (n, u, t) in nxt or n in cde:
            return
        for y in sorted(nbrs[n]):
            if y == u:
                continue
            for t3 in sorted(leaving(n, u, y, t)):
                if y in cde or (y, n, t3) in nxt:
                    nxt[(n, u, t)] = (y, t3)
                    todo.append((n, u))
                    return
    for (u, n) in sorted(d):
        for t in sorted(labels):
            try_state(n, u, t)
    while todo:
        y, n = todo.pop()  # (y, n, *) gained a label: states (n, u, t) whose step n -> y may now work
        if (n, y) not in d:
            continue
        for u in sorted(succ.get(n, ())):
            if u != y:
                for t in sorted(labels):
                    try_state(n, u, t)

    def route(u, n, t):
        path, seen = [u, n], set()
        while n not in cde and (n, u, t) not in seen:
            seen.add((n, u, t))
            y, t = nxt[(n, u, t)]
            u, n = n, y
            path.append(n)
        return path
    for u in sorted(nbrs):
        if u in scope:
            continue
        for n in sorted(nbrs[u]):
            if n not in cde and possible(u, n) and (n, u, label(u, n)) in nxt:
                p = route(u, n, label(u, n))
                rel = any(d.get((a, b), {}).get("seg") == "restricted" for a, b in zip(p, p[1:]))
                scope[u] = Finding(u, "R4R" if rel else "R4", p)
                break
    return nxt


def classes(m):
    b, w = scope_of(m, False), scope_of(m, True)
    return {n: (("CDE" if b[n].category == "CDE" else "OTHER") if n in b else ("UNRESOLVED" if n in w else "OUT"))
            for n in m.zone}


# ---------------------------------------------------------------- engine patches ---------------------
def compute_scope(conn, missing_is_open=False):
    return scope_of(Model.from_conn(conn), missing_is_open)


def _apply_model(m, op):
    a, b = op["source"], op["target"]
    if op["op"] == "add" and op["rel"] == "CONNECTS_TO":
        m.links.append({"a": a, "b": b, "segmentation": op["segmentation"], "from": {}, "operation": op.get("operation", "any"), "relay": {}})
    elif op["op"] == "remove" and op["rel"] == "CONNECTS_TO":
        before = len(m.links)
        m.links = [l for l in m.links if {l["a"], l["b"]} != {a, b}]
        if len(m.links) == before:
            raise LookupError(f"no connection {a} -- {b} to remove")
    elif op["op"] == "add" and op["rel"] == "SENDS":
        m.flows.append({"source": a, "target": b, "data": op["data"], "mechanism": op.get("mechanism", "unknown")})
    elif op["op"] == "remove" and op["rel"] == "SENDS":
        before = len(m.flows)
        m.flows = [f for f in m.flows if not (f["source"] == a and f["target"] == b and f["data"] == op["data"])]
        if len(m.flows) == before:
            raise LookupError(f"no {op['data']} flow {a} -> {b} to remove")
    else:
        raise ValueError(f"unsupported operation: {op}")


def _normalize(ops):
    out, problems, notes = [], [], []
    # SAD is account data (C1a): validated like PAN by the engine's normalizer, then restored
    strip = [{k: (("PAN" if v == "SAD" else v) if k == "data" else v) for k, v in o.items()
              if k not in ("from", "relay", "mechanism", "operation")} for o in ops]
    base, p0, n0 = E._normalize(strip)
    problems += p0
    notes += n0
    for orig, o in zip([o for o in ops], base):
        o = dict(o)
        if orig.get("data") == "SAD":
            o["data"] = "SAD"
        for claim in ("from", "relay"):
            if orig.get(claim):
                notes.append(f"the change claims {claim} evidence on {orig['source']} -- {orig['target']}; "
                             "a claim is not evidence, so it is treated as missing")
        if orig.get("operation") not in (None, "any") and orig.get("rel") == "CONNECTS_TO":
            notes.append(f"the change claims {orig['source']} -- {orig['target']} carries only "
                         f"{orig['operation']!r}; a claim is not evidence, so the operation is treated as unknown")
            o["operation"] = "unknown"
        if orig.get("mechanism"):
            if orig["mechanism"] not in ("direct", "mediated", "offline", "unknown"):
                problems.append(f"unknown flow mechanism {orig['mechanism']!r}")
            o["mechanism"] = orig["mechanism"]
        out.append(o)
    return out, problems, notes


def _klass(scope, n):
    return ("CDE" if scope[n].category == "CDE" else "OTHER") if n in scope else "OUT"


_SECURES = {}  # provider -> CDE-side systems it secures, set per evaluation for readable reasons


def _fact_text(f):
    if f[0] == "dir":
        return f"segmentation evidence on {f[1]} -> {f[2]} (none recorded)"
    if f[0] == "relay" and f[2] == "*":
        return f"whether {f[1]} forwards traffic onward (one recorded forwarding policy; not known)"
    if f[0] == "relay":
        return f"whether {f[1]} forwards traffic from {f[2]} on to {f[3]} (not known)"
    if f[0] == "op":
        return f"which operations {f[1]} -> {f[2]} carries (not recorded)"
    served = ", ".join(_SECURES.get(f[2], [])) or "the CDE"
    return (f"whether {f[1]} can affect identities, access or the other security services {f[2]} provides "
            f"to {served} (C2c, C2d)")

DEPTH_CAP = 40


FACT_BUDGETS = (0, 2, 4, 12)  # routes are tried with the fewest unresolved facts first


def _witness_routes(m, x, dc, rc, floor, accept=None, before_has=None):
    """Direct witnesses for x in model m that use a change element, each as (class, path, facts): x itself
    entering the CDE, x providing security services to a CDE system, x reaching a provider (C2c, C2d), and
    connectivity from a CDE member (C2a). Only routes whose class exceeds floor can matter. Routes that relay
    through other systems are found by _transit."""
    d, relay = m.directions()

    def step(u, v):
        s = d.get((u, v))
        if not s or s["seg"] == "validated":
            return None
        return [("dir", u, v)] if s["seg"] == "missing" else []

    nbrs = {}
    for (a, b) in d:
        nbrs.setdefault(a, set()).add(b)
        nbrs.setdefault(b, set()).add(a)
    chd = set(m.pan)
    for f in m.flows:
        if f["data"] in ("PAN", "SAD"):
            chd.update((f["source"], f["target"]))

    def cde_opts(c):
        if c in chd:
            return [([], False)]
        out = []
        for h in sorted(nbrs.get(c, set()) & chd):
            for a, b in ((c, h), (h, c)):
                s = d.get((a, b))
                if s and s["seg"] in ("none", "missing"):
                    out.append(([] if s["seg"] == "none" else [("dir", a, b)], (a, b) in dc))
        return sorted(out, key=lambda o: len(o[0]))

    secures = {}
    for p, c in m.secures:
        secures.setdefault(p, []).append(c)
    count = [0]
    found = []
    done = [False]

    def emit(k, path, facts, used):
        if done[0] or not used or RANK[k] <= RANK[floor]:
            return
        if k == "OTHER" and before_has and before_has(facts):
            return  # the baseline already reaches the CDE under these facts: not a candidate
        count[0] += 1
        w = (k, path, list(dict.fromkeys(facts)))
        found.append(w)
        if accept and accept(*w):
            done[0] = True

    if x not in chd:  # x itself could become CDE
        for facts, used in cde_opts(x):
            emit("CDE", [x], facts, used)
    for c in secures.get(x, []):  # x provides security services to a system that could become CDE
        for facts, used in cde_opts(c):
            emit("OTHER", [x, c], facts, used)
    for p in sorted(secures):  # x can reach a provider of security services to the CDE (C2c, C2d)
        need = step(x, p)
        if p != x and need is not None:
            for c in secures[p]:
                for facts, used in cde_opts(c):
                    emit("OTHER", [x, p], need + [("sec", x, p)] + facts, used or (x, p) in dc)
    for c in sorted(nbrs.get(x, set())):  # connectivity from a CDE member (C2a, either direction)
        back = d.get((c, x))
        if back and back["seg"] in ("none", "restricted", "missing"):
            for cf, cu in cde_opts(c):
                emit("OTHER", [x, c], ([("dir", c, x)] if back["seg"] == "missing" else []) + cf, (c, x) in dc or cu)

    return found, False  # routes through other systems are searched once for everyone in _transit


def _forward_best(m, x, dc, rc, deadline=None):
    """Cheapest change-using route from x into the CDE, counting unknown facts as cost. States are
    (system, ingress, operation label, used-the-change), so the search is polynomial and exhaustive:
    None means x has no change-using route under any resolution. Returns (path, facts) or None."""
    import heapq
    d, relay = m.directions()
    nbrs = {}
    for (a, b) in d:
        nbrs.setdefault(a, set()).add(b)
    chd = set(m.pan)
    for f in m.flows:
        if f["data"] in ("PAN", "SAD"):
            chd.update((f["source"], f["target"]))
    allnb = {}
    for (a, b) in d:
        allnb.setdefault(a, set()).add(b)
        allnb.setdefault(b, set()).add(a)

    def end_opts(y):
        if y in chd:
            return [((), False)]
        out = []
        for h in sorted(allnb.get(y, set()) & chd):
            for a, b in ((y, h), (h, y)):
                s = d.get((a, b))
                if s and s["seg"] in ("none", "missing"):
                    out.append(((("dir", a, b),) if s["seg"] == "missing" else (), (a, b) in dc))
        return out

    def step(u, v):
        s = d.get((u, v))
        if not s or s["seg"] == "validated":
            return None
        return (("dir", u, v),) if s["seg"] == "missing" else ()

    def relay_need(n, u, y):
        rec = relay.get((n, y))
        if rec and rec["status"] == "none":
            return None
        if rec and rec["status"] == "usable":
            return ()
        if d.get((n, y), {}).get("seg") == "restricted" and m.policy == "in_scope":
            return ()
        return (_relay_fact(m, n, u, y),)

    def labels_of(u, v):
        e = d[(u, v)]["op"]
        return [("unknown", ()), ("any", (("op", u, v),))] if e == "unknown" else [(e, ())]

    start = (x, None, "any", False)
    best = {start: 0}
    parent = {start: (None, ())}
    heap = [(0, 0, start)]
    tick = 0
    pops = 0
    while heap:
        pops += 1
        if deadline is not None and pops % 2000 == 0 and _time.time() > deadline:
            return "cut"
        cost, _, st = heapq.heappop(heap)
        if best.get(st, 1e9) < cost:
            continue
        v, u, t, used = st
        if v != x:
            for ef, eu in end_opts(v):
                if used or eu:
                    path, facts, cur = [], [], st
                    while cur is not None:
                        path.append(cur[0])
                        prev, fs = parent[cur]
                        facts.extend(fs)
                        cur = prev
                    return list(reversed(path)), list(dict.fromkeys(list(facts) + list(ef)))
            if v in chd:
                continue  # entering a CHD system ends the route
        for y in sorted(nbrs.get(v, ())):
            if y == u or y == x:
                continue
            need = step(v, y)
            if need is None:
                continue
            if u is not None:
                r = relay_need(v, u, y)
                if r is None:
                    continue
                need = need + r
                rec = relay.get((v, y))
                outs = _passes(rec["ops"] if rec else ["any"], t)
            else:
                outs = {"any"}
            u2 = used or (v, y) in dc or (v, y) in rc
            for e, efacts in labels_of(v, y):
                for t2 in outs:
                    t3 = _meet(t2, e)
                    if t3 is None:
                        continue
                    ns = (y, v, t3, u2)
                    c2 = cost + len(need) + len(efacts)
                    if c2 < best.get(ns, 1e9):
                        best[ns] = c2
                        parent[ns] = (st, need + efacts)
                        tick += 1
                        heapq.heappush(heap, (c2, tick, ns))
    return None


def _disjoint_possible(nbrs, x, a, b, ends):
    """Necessary condition for a loop-free route x ~> a -> b ~> CDE: two system-disjoint paths from {x, b}
    to {a, CDE end}. Max flow with unit system capacities. False proves no such route exists; otherwise
    returns the two paths (from x, from b), which give a candidate route when they end at a and at the CDE."""
    if x == a:
        seen_r, todo_r, par = {b}, [b], {b: None}
        while todo_r:
            v = todo_r.pop(0)
            if v in ends:
                p = [v]
                while par[p[-1]] is not None:
                    p.append(par[p[-1]])
                return [x], list(reversed(p))
            for w in nbrs.get(v, ()):
                if w not in seen_r and w != x:
                    seen_r.add(w)
                    par[w] = v
                    todo_r.append(w)
        return False
    if x == b or b == a:
        return False
    cap = {}

    def arc(u, v, c=1):
        cap[(u, v)] = cap.get((u, v), 0) + c
        cap.setdefault((v, u), 0)
    nodes = set(nbrs) | {w for vs in nbrs.values() for w in vs} | {x, a, b}
    for v in nodes:
        arc(("in", v), ("out", v))
    for u, vs in nbrs.items():
        for v in vs:
            arc(("out", u), ("in", v))
    arc("S", ("in", x))
    arc("S", ("in", b))
    arc(("out", a), "T")
    for e in ends:
        if e not in (x, a):
            arc(("out", e), "T")
    adj = {}
    for (u, v) in cap:
        adj.setdefault(u, []).append(v)
    flow = 0
    for _ in range(2):
        prev, todo_r = {"S": None}, ["S"]
        while todo_r and "T" not in prev:
            u = todo_r.pop(0)
            for v in adj.get(u, ()):
                if v not in prev and cap[(u, v)] > 0:
                    prev[v] = u
                    todo_r.append(v)
        if "T" not in prev:
            break
        v = "T"
        while prev[v] is not None:
            u = prev[v]
            cap[(u, v)] -= 1
            cap[(v, u)] += 1
            v = u
        flow += 1
    if flow < 2:
        return False
    # decompose: follow saturated arcs from x and from b
    def follow(start):
        path, v, seen_v = [start], ("out", start), {start}
        while True:
            nxt_v = None
            for w in adj.get(v, ()):
                if w == "T":
                    if cap[("T", v)] > 0:
                        return path
                    continue
                if w != "S" and w[0] == "in" and cap[(w, v)] > 0 and w[1] not in seen_v:
                    nxt_v = w
                    break
            if nxt_v is None:
                return path
            seen_v.add(nxt_v[1])
            path.append(nxt_v[1])
            v = ("out", nxt_v[1])
    return follow(x), follow(b)


def _reach_fast(m, x, facts, cde0):
    """True only if x provably reaches the CDE in model m with these facts resolved: a direct possible link
    to a CDE member, or a transit route over possible steps whose relays forward the traffic (recorded,
    restricted default, or a resolved fact) with compatible operations. cde0 must be a subset of the CDE
    under these facts (the best case without facts is). Used only to prune, so missing a route is safe."""
    d, relay = m.directions()
    fs = set(facts)
    dirs = {(f[1], f[2]) for f in fs if f[0] == "dir"}
    ops_ok = {(f[1], f[2]) for f in fs if f[0] == "op"}

    def possible(a, b):
        s_ = d.get((a, b))
        return bool(s_) and (s_["seg"] in ("none", "restricted") or (s_["seg"] == "missing" and (a, b) in dirs))

    def label(a, b):
        e = d[(a, b)]["op"]
        return "any" if e == "unknown" and (a, b) in ops_ok else e

    def forwards(n, u, y):
        rec = relay.get((n, y))
        if rec and rec["status"] in ("none", "usable"):
            return rec["status"] == "usable"
        if d.get((n, y), {}).get("seg") == "restricted" and m.policy == "in_scope":
            return True
        return _relay_fact(m, n, u, y) in fs
    nbrs = {}
    for (a, b) in d:
        nbrs.setdefault(a, set()).add(b)
    for n in nbrs.get(x, ()):
        if n in cde0 and (possible(x, n) or possible(n, x)):
            return True
    start = [(n, x, label(x, n)) for n in sorted(nbrs.get(x, ())) if possible(x, n)]
    seen_s, todo_s = set(start), list(start)
    while todo_s:
        n, u, t = todo_s.pop()
        if n in cde0:
            return True
        for y in nbrs.get(n, ()):
            if y == u or not possible(n, y) or not forwards(n, u, y):
                continue
            rec = relay.get((n, y))
            for t2 in _passes(rec["ops"] if rec else ["any"], t):
                t3 = _meet(t2, label(n, y))
                if t3 is not None and (y, n, t3) not in seen_s:
                    seen_s.add((y, n, t3))
                    todo_s.append((y, n, t3))
    return False


FORWARD_CAP = 50000
CHANGE_BUDGET_S = 30.0
EXHAUST_AFTER_REVIEW = False
BUDGET_INFO = {}  # last evaluation's budget use: budget_s, spent_s, deadline_hit (phase or None), counts  # True: keep searching unresolved systems for membership until the budget runs out  # wall clock per change; systems still unresolved when it runs out are reported (REVIEW)  # search steps per system in the exhaustive fallback; reaching it is reported (fail-closed)


def _forward_exhaustive(m, x, dc, rc, test, before_has, deadline=None, candidates_only=False):
    """Every loop-free change-using route from x, depth first. Returns "witness", "none" or "cut".
    Sound prunes: a partial route whose facts already give x class OTHER in the baseline is dropped
    (more facts only widen the baseline); a partial route that can no longer reach the change, or the CDE
    after it, without revisiting a system is dropped."""
    d, relay = m.directions()
    nbrs = {}
    for (a, b) in d:
        if d[(a, b)]["seg"] != "validated":
            nbrs.setdefault(a, set()).add(b)
    chd = set(m.pan)
    for f in m.flows:
        if f["data"] in ("PAN", "SAD"):
            chd.update((f["source"], f["target"]))
    allnb = {}
    for (a, b) in d:
        allnb.setdefault(a, set()).add(b)
        allnb.setdefault(b, set()).add(a)
    ends = set(chd)
    for y in allnb:
        for h in allnb.get(y, set()) & chd:
            for a, b in ((y, h), (h, y)):
                if d.get((a, b), {}).get("seg") in ("none", "missing"):
                    ends.add(y)
    elems = sorted(set(dc) | set(rc))

    def end_opts(y):
        if y in chd:
            return [((), False)]
        out = []
        for h in sorted(allnb.get(y, set()) & chd):
            for a, b in ((y, h), (h, y)):
                s = d.get((a, b))
                if s and s["seg"] in ("none", "missing"):
                    out.append(((("dir", a, b),) if s["seg"] == "missing" else (), (a, b) in dc))
        return out

    def reach(src, avoid):
        seen_r, todo_r = {src}, [src]
        while todo_r:
            a = todo_r.pop()
            for b in nbrs.get(a, ()):
                if b not in seen_r and b not in avoid:
                    seen_r.add(b)
                    todo_r.append(b)
        return seen_r

    def still_possible(n, visited, used):
        r = reach(n, visited - {n})
        if used:
            return bool(r & ends)
        for a, b in elems:
            if a in r and b not in visited and reach(b, visited | {a}) & ends:
                return True
        return bool(r & end_change_nodes)  # the change is the last step into the CDE

    def relay_need(n, u, y):
        rec = relay.get((n, y))
        if rec and rec["status"] == "none":
            return None
        if rec and rec["status"] == "usable":
            return ()
        if d.get((n, y), {}).get("seg") == "restricted" and m.policy == "in_scope":
            return ()
        return (_relay_fact(m, n, u, y),)

    end_change = any(eu for e in ends for _, eu in end_opts(e))
    end_change_nodes = {e for e in ends if any(eu for _, eu in end_opts(e))}
    pairs = [(ab, _disjoint_possible(nbrs, x, ab[0], ab[1], ends)) for ab in elems]
    if not end_change and not any(p for _, p in pairs):
        return "none"  # no loop-free route can use the change

    def route_facts(path):
        """Facts for one loop-free route with operation labels resolved as permissively as the route allows,
        or None if a verified denial or an operation limit blocks it."""
        facts, labels = [], {"any"}
        for i in range(len(path) - 1):
            v, y = path[i], path[i + 1]
            s_ = d.get((v, y))
            if not s_ or s_["seg"] == "validated":
                return None
            if s_["seg"] == "missing":
                facts.append(("dir", v, y))
            if i > 0:
                r = relay_need(v, path[i - 1], y)
                if r is None:
                    return None
                facts.extend(r)
                rec = relay.get((v, y))
                labels = set().union(*[_passes(rec["ops"] if rec else ["any"], t) for t in labels]) if labels else set()
            e = s_["op"]
            if e == "unknown":
                facts.append(("op", v, y))
                e = "any"
            labels = {t3 for t3 in (_meet(t, e) for t in labels) if t3 is not None}
            if not labels:
                return None
        return facts
    def bfs_path(src, goals, avoid):
        par, todo_b = {src: None}, [src]
        while todo_b:
            v = todo_b.pop(0)
            if v in goals:
                out_p = [v]
                while par[out_p[-1]] is not None:
                    out_p.append(par[out_p[-1]])
                return list(reversed(out_p))
            for w in sorted(nbrs.get(v, ())):
                if w not in par and w not in avoid:
                    par[w] = v
                    todo_b.append(w)
        return None
    cands = []
    for (a, b), p in pairs:
        if not p:
            continue
        if p[0][-1] == a and p[1][-1] in ends:
            cands.append(p[0] + p[1])
        # greedy pairings: one side shortest first, the other avoiding it
        p1 = bfs_path(x, {a}, {b})
        if p1:
            p2 = bfs_path(b, ends, set(p1))
            if p2:
                cands.append(p1 + p2)
        p2 = bfs_path(b, ends - {x}, {a, x})
        if p2:
            p1 = bfs_path(x, {a}, set(p2))
            if p1:
                cands.append(p1 + p2)
    for route in cands:
        if True:
            fs = route_facts(route)
            if fs is not None:
                for ef, eu in end_opts(route[-1]):
                    if test(x, route, list(dict.fromkeys(fs + list(ef)))):
                        return "witness"
    if candidates_only:
        return "open"  # candidates tried; the exhaustive search was not run
    steps = [0]

    def dfs(path, facts, used, t):
        steps[0] += 1
        if steps[0] > FORWARD_CAP or (deadline is not None and steps[0] % 200 == 0 and _time.time() > deadline):
            return "cut"
        v = path[-1]
        u = path[-2] if len(path) > 1 else None
        if facts and before_has(facts):
            return "none"
        if not still_possible(v, set(path), used):
            return "none"
        result = "none"
        for y in sorted(nbrs.get(v, ())):
            if y in path:
                continue
            s = d[(v, y)]
            need = (("dir", v, y),) if s["seg"] == "missing" else ()
            if u is not None:
                r = relay_need(v, u, y)
                if r is None:
                    continue
                need = need + r
                rec = relay.get((v, y))
                outs = _passes(rec["ops"] if rec else ["any"], t)
            else:
                outs = {"any"}
            u2 = used or (v, y) in dc or (v, y) in rc
            e0 = s["op"]
            for e, efacts in ([("unknown", ()), ("any", (("op", v, y),))] if e0 == "unknown" else [(e0, ())]):
                for t2 in sorted(outs):
                    t3 = _meet(t2, e)
                    if t3 is None:
                        continue
                    f2 = facts + need + efacts
                    for ef, eu in end_opts(y):
                        if (u2 or eu) and test(x, path + [y], list(dict.fromkeys(f2 + ef))):
                            return "witness"
                    if y in chd:
                        continue
                    r2 = dfs(path + [y], f2, u2, t3)
                    if r2 in ("witness", "cut"):
                        return r2
        return result
    return dfs([x], (), False, "any")


TRANSIT_CAP = 200000  # backward search steps per evaluation; reaching it is reported (fail-closed)


def _transit(m, dc, rc, want, test, covered=None):
    """One backward search from every possible CDE end over routes that relay through other systems.
    A state is a route suffix starting at v (next hop w) with the facts it needs and A, the operation labels
    that traffic entering v may carry and still reach the end. want: systems still looking for a witness.
    test(x, path, facts) -> True accepts a witness for x. Returns the undecided systems that can reach the
    change if the search was cut off, else []."""
    d, relay = m.directions()

    def step(u, v):
        s = d.get((u, v))
        if not s or s["seg"] == "validated":
            return None
        return [("dir", u, v)] if s["seg"] == "missing" else []

    def relay_need(n, u, y):
        """Facts for n forwarding traffic from u on to y, or None if verified denied."""
        rec = relay.get((n, y))
        if rec and rec["status"] == "none":
            return None
        if rec and rec["status"] == "usable":
            return []
        if d.get((n, y), {}).get("seg") == "restricted" and m.policy == "in_scope":
            return []
        return [_relay_fact(m, n, u, y)]

    def labels_of(u, v):
        """(label, facts) choices for link u -> v."""
        e = d[(u, v)]["op"]
        return [("unknown", []), ("any", [("op", u, v)])] if e == "unknown" else [(e, [])]

    L = frozenset({"any", "unknown"} | {v["op"] for v in d.values()} | {o for r in relay.values() for o in r["ops"]})

    def accept_set(n, w, e_nw, A_w):
        """Labels that may enter n and leave toward w (carrying e_nw) with a label in A_w."""
        rec = relay.get((n, w))
        ops = rec["ops"] if rec else ["any"]
        return frozenset(t for t in L if any(_meet(t2, e_nw) in A_w for t2 in _passes(ops, t)))

    preds = {}
    for (a, b) in d:
        preds.setdefault(b, set()).add(a)
    chd = set(m.pan)
    for f in m.flows:
        if f["data"] in ("PAN", "SAD"):
            chd.update((f["source"], f["target"]))
    nbrs = {}
    for (a, b) in d:
        nbrs.setdefault(a, set()).add(b)
        nbrs.setdefault(b, set()).add(a)
    starts = []
    for y in sorted(nbrs):
        if y in chd:
            starts.append((y, (), False))
            continue
        for h in sorted(nbrs.get(y, set()) & chd):
            for a, b in ((y, h), (h, y)):
                s = d.get((a, b))
                if s and s["seg"] in ("none", "missing"):
                    starts.append((y, (("dir", a, b),) if s["seg"] == "missing" else (), (a, b) in dc))
    want = set(want)
    steps = 0
    single = len({frozenset(k) for k in set(dc) | set(rc)}) == 1
    tails = {a for a, _ in dc} | {n for n, _ in rc}
    reaches_change, todo = set(tails), list(tails)
    while todo:
        v = todo.pop()
        for u in preds.get(v, ()):
            if u not in reaches_change and step(u, v) is not None:
                reaches_change.add(u)
                todo.append(u)
    # A witness must start at a system that can reach the change. A route suffix that has not used the change
    # yet must sit downstream of a change head; one that has must sit downstream of some system still wanted.
    want &= reaches_change

    def forward_from(seeds):
        seen_f, todo_f = set(seeds), list(seeds)
        while todo_f:
            a = todo_f.pop()
            for b in nbrs.get(a, ()):
                if b not in seen_f and step(a, b) is not None:
                    seen_f.add(b)
                    todo_f.append(b)
        return seen_f
    heads = {b for _, b in dc} | {y for _, y in rc} | {n for n, _ in rc}
    below_change = forward_from(heads)
    below_want = forward_from(want)
    cut = [False]
    for budget in FACT_BUDGETS:
        if not want:
            break
        seen, cut[0] = {}, False
        # state: (path, facts, used, A); path[0] = v, path[1] = w (absent at the end of a route)
        frontier = [((y,), frozenset(f), u, L) for y, f, u in starts if len(f) <= budget]
        while frontier and want:
            nxt = []
            for path, facts, used, A in frontier:
                v = path[0]
                w = path[1] if len(path) > 1 else None
                for u in sorted(preds.get(v, ())):
                    if u in path:
                        continue
                    if len(path) > DEPTH_CAP:
                        cut[0] = True
                        continue
                    need = step(u, v)
                    if need is None:
                        continue
                    if w is not None:
                        r = relay_need(v, u, w)
                        if r is None:
                            continue
                        need = need + r
                    u2 = used or (u, v) in dc or (u, v) in rc or (w is not None and (v, w) in rc)
                    for e, efacts in labels_of(u, v):
                        f2 = facts | frozenset(need) | frozenset(efacts)
                        if len(f2) > budget:
                            cut[0] = True
                            continue
                        steps += 1
                        if steps > TRANSIT_CAP:
                            return sorted(want & reaches_change)
                        cand = e in A  # traffic started by u enters v labelled e
                        A_u = accept_set(u, v, e, A)
                        key = (u, v, u2)
                        lst = seen.setdefault(key, [])
                        # a state is dominated by one needing a subset of its facts that accepts at least as
                        # many labels upstream and is at least as good a witness for u itself
                        if any(of <= f2 and oa >= A_u and (oc or not cand) for of, oa, oc in lst):
                            continue
                        lst[:] = [(of, oa, oc) for of, oa, oc in lst
                                  if not (f2 <= of and A_u >= oa and (cand or not oc))] + [(f2, A_u, cand)]
                        if (u2 and u not in below_want) or (not u2 and u not in below_change):
                            continue
                        p2 = (u,) + path
                        if u2 and u in want and cand and test(u, list(p2), sorted(f2)):
                            want.discard(u)
                        if u2 and single and covered and A_u and covered(u, v, f2, A_u):
                            continue  # see covered() in _witnesses: no system upstream of u can be a witness here
                        if A_u:
                            nxt.append((p2, f2, u2, A_u))
            frontier = nxt
    return sorted(want & reaches_change) if cut[0] and want else []


def _witnesses(before, after, dc, rc, cb_best):
    """{system: (class_after, path, facts, class_before)} where, under the same resolution of a route's
    unknowns, the system's best-case class after the change exceeds its class before (C7b, C7d)."""
    cache = {}

    def under(model, tag, facts):
        key = (tag, frozenset(facts))
        if key not in cache:
            cache[key] = scope_of(model, False, list(facts))
        return cache[key]

    out, capped = {}, []
    for x in sorted(after.zone):
        hit = {}

        def accept(k, path, facts, x=x):
            ka, kb = _klass(under(after, "a", facts), x), _klass(under(before, "b", facts), x)
            if RANK[ka] > RANK[kb]:
                hit["w"] = (ka, path, facts, kb)
                return True
            return False
        _witness_routes(after, x, dc, rc, cb_best.get(x, "OUT"), accept)
        if "w" in hit:
            out[x] = hit["w"]
    want = [x for x in sorted(after.zone) if x not in out and RANK[cb_best.get(x, "OUT")] < RANK["OTHER"]]

    # Phase 1 (polynomial, per system): the cheapest change-using route. None proves the system cannot rise.
    # A route is the over-approximation: some unknown hop could take the system to the CDE. If the route also
    # passes the same-resolution test, it is a confirmed witness.
    t_start = _EVAL_START[0] or _time.time()
    deadline = t_start + CHANGE_BUDGET_S
    BUDGET_INFO.clear()
    BUDGET_INFO.update({"searched": True, "budget_s": CHANGE_BUDGET_S, "deadline_hit": None, "systems_wanted": len(want)})
    unresolved = []
    for i, x in enumerate(want):
        if _time.time() > deadline:
            BUDGET_INFO["deadline_hit"] = f"phase 1 (cheapest routes), {i} of {len(want)} systems checked"
            unresolved.extend(want[i:])  # budget spent before the cheap check reached these systems
            break
        fb = _forward_best(after, x, dc, rc, deadline)
        if fb == "cut":
            BUDGET_INFO["deadline_hit"] = f"phase 1 (cheapest routes), inside {x}"
            unresolved.extend(want[i:])
            break
        if fb is None:
            continue
        ka, kb = _klass(under(after, "a", fb[1]), x), _klass(under(before, "b", fb[1]), x)
        if RANK[ka] > RANK[kb]:
            out[x] = (ka, fb[0], fb[1], kb)
        else:
            unresolved.append(x)  # an unknown hop could reach the CDE; not yet confirmed either way

    def test(x, path, facts):
        ka, kb = _klass(under(after, "a", facts), x), _klass(under(before, "b", facts), x)
        if RANK[ka] > RANK[kb]:
            out[x] = (ka, path, list(facts), kb)
            return True
        return False
    # Phase 2 (exhaustive) only while PASS is still possible: with a confirmed witness the verdict is REVIEW
    # whatever the remaining systems turn out to be, so they are reported as unresolved instead of searched.
    cde0 = under(before, "b", ()).cde
    # Phase 2a (cheap, always): loop-free candidate routes from the disjoint-path construction, tested exactly.
    still = []
    for i, x in enumerate(unresolved):
        if _time.time() > deadline:
            BUDGET_INFO["deadline_hit"] = BUDGET_INFO["deadline_hit"] or f"phase 2a (candidate routes), {i} of {len(unresolved)} systems tried"
            still.extend(unresolved[i:])
            break

        def before_has(facts, x=x):
            return _reach_fast(before, x, facts, cde0)
        res = _forward_exhaustive(after, x, dc, rc, test, before_has, deadline, candidates_only=True)
        if res == "open":
            still.append(x)
    unresolved = still
    left = []
    for i, x in enumerate(unresolved):
        if (out and not EXHAUST_AFTER_REVIEW) or _time.time() > deadline:
            if not out and _time.time() > deadline:
                BUDGET_INFO["deadline_hit"] = BUDGET_INFO["deadline_hit"] or f"phase 2b (exhaustive search), {i} of {len(unresolved)} systems searched"
            left.extend(unresolved[i:])
            break

        def before_has(facts, x=x):
            return _reach_fast(before, x, facts, cde0)
        res = _forward_exhaustive(after, x, dc, rc, test, before_has, deadline)
        if res == "cut":
            if _time.time() > deadline:
                BUDGET_INFO["deadline_hit"] = BUDGET_INFO["deadline_hit"] or f"phase 2b (exhaustive search), inside {x}"
            left.append(x)
    BUDGET_INFO["spent_s"] = round(_time.time() - t_start, 2)
    BUDGET_INFO["confirmed"] = len(out)
    BUDGET_INFO["unresolved"] = len([x for x in left if x not in out])
    return out, [x for x in left if x not in out]


def _basis_removed(ops, bb, ab):
    removed = {frozenset((o["source"], o["target"])) for o in ops if o["op"] == "remove"}
    out = {}
    for n, f in bb.items():
        if n in ab and _klass(bb, n) == _klass(ab, n) and f.path:
            if any(frozenset(p) in removed for p in zip(f.path, f.path[1:])):
                out[n] = (f"basis removed ({f.rule}: {' -> '.join(f.path)}); class unchanged ({_klass(ab, n)}) "
                          f"through {ab[n].rule}: {' -> '.join(ab[n].path) or n}")
    return out


_EVAL_START = [None]  # set when evaluate() starts; the per-change budget counts from here


def evaluate(conn, ops, replaces=None):
    _EVAL_START[0] = _time.time()
    BUDGET_INFO.clear()
    BUDGET_INFO["searched"] = False
    ops, problems, notes = _normalize(ops)
    try:
        E.validate_graph(conn)
        before = Model.from_conn(conn)
    except ValueError as e:
        from scopemoat import store
        if conn not in store.VALIDATED:
            raise  # an invalid graph is an input error (ERROR), as before
        # this graph passed the same checks when the store was opened: Relate now answers differently
        return Result(E.REVIEW, "Relate answered differently than when the store was opened and checked",
                      problems=[f"{type(e).__name__}: {e}"], notes=notes)
    except Exception as e:  # any Relate failure reading the model: fail closed
        return Result(E.REVIEW, "Relate could not read the model for this change",
                      problems=[f"{type(e).__name__}: {e}"], notes=notes)
    if before.source_identity is None:
        return Result(E.REVIEW, "Relate could not confirm the model it read", problems=[before.identity_problem], notes=notes)
    for op in ops:
        for end in ("source", "target"):
            if op.get(end) not in before.zone:
                problems.append(f"unknown system '{op.get(end)}' in {op['op']} {op.get('rel')}")
    if problems:
        return Result(E.REVIEW, "change could not be judged against the model", problems=problems, notes=notes)
    after = before.copy()
    try:
        for op in ops:
            _apply_model(after, op)
    except (LookupError, ValueError) as e:
        return Result(E.REVIEW, "change could not be applied to the model", problems=[str(e)], notes=notes)
    # R4/R4R on known facts: Relate answers (scopemoat/reach.py); Python applies the policy to its answer
    rb = reach.Provider(conn, "baseline")
    ra = reach.Provider(conn, "candidate", ops, E._apply, before)
    try:
        bb, ab = scope_of(before, False, transit=rb), scope_of(after, False, transit=ra)
    except reach.Unavailable as e:
        r = Result(E.REVIEW, "the Relate reachability check could not decide this change",
                   problems=[str(e)], notes=notes)
        r.reductions, r.review_groups, r.review_detail, r.basis_removed = [], {}, {}, {}
        r.reach = {"baseline": rb.record, "candidate": ra.record, "new": {}, "error": str(e)}
        return r
    # Confirmed scope from Relate: every in-scope class on recorded facts, computed by Cypher
    # (scopemoat/relate_scope.py), before and after the change. The BLOCK sets below come from Relate's rows;
    # the Python rules recompute them independently (ib, ia below). Any disagreement fails closed to REVIEW.
    try:
        kb, ka = relate_scope.known_scope(before), relate_scope.known_scope(after)
    except relate_scope.Unavailable as e:
        r = Result(E.REVIEW, "Relate could not compute the confirmed scope for this change",
                   problems=[str(e)], notes=notes)
        r.reductions, r.review_groups, r.review_detail, r.basis_removed = [], {}, {}, {}
        r.reach = {"baseline": rb.record, "candidate": ra.record, "new": {}, "error": str(e)}
        return r
    def _relate_class(k):
        return {n: ("CDE" if n in k["cde"] else "OTHER") for n in k["cde"] | k["other"]}

    def _py_class(sc):
        return {n: ("CDE" if f.category == "CDE" else "OTHER") for n, f in sc.items()}
    rel_b, rel_a = _relate_class(kb), _relate_class(ka)
    # The second opinion is independent of Relate: every class, transit (R4/R4R) included, from ScopeMoat's own
    # Python search on the same recorded facts, with no Relate query and no Relate rows (v1.0.5). bb/ab keep
    # Relate's paths as the evidence the verdict shows.
    ib, ia = scope_of(before, False), scope_of(after, False)
    py_b, py_a = _py_class(ib), _py_class(ia)
    if rel_b != py_b or rel_a != py_a:
        diff = [f"{tag} {n}: Relate {rel.get(n, 'OUT')}, Python {py.get(n, 'OUT')}"
                for tag, rel, py in (("baseline", rel_b, py_b), ("changed", rel_a, py_a))
                for n in sorted(set(rel) | set(py)) if rel.get(n) != py.get(n)]
        r = Result(E.REVIEW, "Relate and the Python rules disagree on the confirmed scope", problems=diff, notes=notes)
        r.reductions, r.review_groups, r.review_detail, r.basis_removed = [], {}, {}, {}
        r.reach = {"baseline": rb.record, "candidate": ra.record, "new": {}, "error": "relate/python disagreement"}
        return r
    # Relate's path rows (reach.Provider) must give the same classes as Relate's class queries (relate_scope).
    if _py_class(bb) != rel_b or _py_class(ab) != rel_a:
        diff = [f"{tag} {n}: class queries {rel.get(n, 'OUT')}, path rows {pr.get(n, 'OUT')}"
                for tag, rel, pr in (("baseline", rel_b, _py_class(bb)), ("changed", rel_a, _py_class(ab)))
                for n in sorted(set(rel) | set(pr)) if rel.get(n) != pr.get(n)]
        r = Result(E.REVIEW, "Relate's class queries and its path rows disagree on the confirmed scope",
                   problems=diff, notes=notes)
        r.reductions, r.review_groups, r.review_detail, r.basis_removed = [], {}, {}, {}
        r.reach = {"baseline": rb.record, "candidate": ra.record, "new": {}, "error": "relate class/path disagreement"}
        return r
    bw, aw = scope_of(before, True), scope_of(after, True)
    cb = {n: (("CDE" if bb[n].category == "CDE" else "OTHER") if n in bb else ("UNRESOLVED" if n in bw else "OUT")) for n in before.zone}
    ca = {n: (("CDE" if ab[n].category == "CDE" else "OTHER") if n in ab else ("UNRESOLVED" if n in aw else "OUT")) for n in after.zone}
    # Which systems enter scope or move into the CDE: decided on Relate's classes (rel_b, rel_a). The Findings
    # attached (rule, path) are the Python rules' explanation of the same systems; the sets are equal by the check above.
    entered = {k: v for k, v in ab.items() if k in rel_a and k not in rel_b}
    moved = {k: v for k, v in ab.items() if k in rel_a and k in rel_b and rel_a[k] == "CDE" and rel_b[k] != "CDE"}
    reductions = sorted(n for n in before.zone if RANK[ca[n]] < RANK[cb[n]])
    review, review_groups, review_detail = {}, {}, {}
    missing_links = set()  # links whose missing segmentation evidence a witness depends on (port: old report line)
    new_conflicts = [c for c in after.conflicts_now() if c not in before.conflicts_now()]
    if new_conflicts:
        r = Result(E.REVIEW, "change could not be judged: conflicting evidence", problems=new_conflicts, notes=notes)
        r.reductions, r.review_groups, r.review_detail, r.basis_removed = [], {}, {}, {}
        return r
    if not entered and not moved:
        d0, r0 = before.directions()
        d1, r1 = after.directions()
        perm = {"validated": 0, "missing": 1, "restricted": 2, "none": 3}
        dc = {k for k, v in d1.items() if k not in d0 or perm[v["seg"]] > perm[d0[k]["seg"]] or v["op"] != d0[k]["op"]}
        # a relay record that disappears (e.g. a removed link inside a flat zone) is a change too
        rc = {k for k in set(r0) | set(r1) if r0.get(k) != r1.get(k) and k in d1}
        if dc or rc:
            cbb = {n: _klass(bb, n) for n in before.zone}
            _SECURES.clear()
            for p, c in sorted(after.secures):
                _SECURES.setdefault(p, []).append(c)
            wit, capped = _witnesses(before, after, dc, rc, cbb)
            endpoints = [x for op in ops for x in (op["source"], op["target"])]
            grouped = {}
            for x, (ka, path, facts, kb) in sorted(wit.items()):
                missing_links.update(f"{f[1]} -- {f[2]}" for f in facts if f[0] == "dir")
                anchor = next((n for n in path if n in endpoints), x)
                facts_txt = "; ".join(_fact_text(f) for f in facts) or "none"
                grouped.setdefault(anchor, []).append(
                    (x, path.index(anchor) if anchor in path else 0, f"{x} could go from {kb} to {ka} only because of this change ({' -> '.join(path)}); "
                        f"unresolved, together: {facts_txt}"))
            if capped:
                why = ("the verdict was already REVIEW, so these were not searched further"
                       if wit else "the route search did not finish within its budget")
                review_unres = (capped[0], sorted(capped[1:]), why)
            else:
                review_unres = None
            if review_unres:
                head, rest, why = review_unres
                review[head] = Finding(head, "RD", [head],
                                       f"Unresolved: {len(rest) + 1} system(s) could reach the CDE through this change "
                                       f"under some resolution, but no same-resolution test settled them ({why}): "
                                       f"{', '.join([head] + rest)}. Treated as REVIEW (fail-closed).")
                review_groups[head] = rest
                review_detail[head] = []
            for anchor, items in sorted(grouped.items()):
                if review_unres and anchor == review_unres[0]:
                    continue
                # head: the rising system closest to the change; the rest share its deciding evidence
                ordered = sorted(items, key=lambda it: (it[1], it[0]))
                members = [n for n, _, _ in ordered]
                head = members[0]
                others = members[1:]
                text = f"Change at {anchor}. {ordered[0][2]}"
                if others:
                    text += (f" The same change could also raise {len(others)} system(s) that reach {anchor}: "
                             f"{', '.join(others)} (routes and unresolved facts in the detail).")
                review[head] = Finding(head, "RD", [head], text)
                review_groups[head] = others
                review_detail[head] = [l for _, _, l in ordered]
    if entered or moved:
        direct = sorted(k for k, v in entered.items() if v.category == "CDE")
        verdict, summary = E.BLOCK, (f"{len(entered)} system(s) enter scope"
                                     + (f" ({len(direct)} directly into the CDE: {', '.join(direct)})" if direct else "")
                                     + ("" if direct and not moved else f", {len(moved)} move into the CDE"))
    elif review:
        verdict, summary = E.REVIEW, f"{len(review)} system(s) gain access whose effect on the CDE depends on unresolved evidence"
    else:
        verdict, summary = E.PASS, E.PASS_TEXT
    try:
        removed, deps = _replaced(conn, ops, replaces)
    except Exception as e:  # any Relate failure or malformed answer building this report: fail closed
        r = Result(E.REVIEW, "Relate could not build the report for this change",
                   problems=[f"{type(e).__name__}: {e}"], notes=notes)
        r.reductions, r.review_groups, r.review_detail, r.basis_removed = [], {}, {}, {}
        r.reach = {"baseline": rb.record, "candidate": ra.record, "new": {}, "error": str(e)}
        return r
    r = Result(verdict, summary, entered, moved, review, sorted(missing_links) if review else [], [], removed, deps,
               bb, ab, notes)
    r.review_groups = review_groups
    r.budget = dict(BUDGET_INFO)
    r.review_detail = review_detail
    r.basis_removed = _basis_removed(ops, bb, ab)
    r.reductions = reductions
    r.reduction_detail = {n: f"{cb[n]} -> {ca[n]} (pending validation)" for n in reductions}
    r.reach = {"baseline": rb.record, "candidate": ra.record, "error": None,
               "new": {n: f for n, f in entered.items() if f.rule in ("R4", "R4R")}}
    return r


def _replaced(conn, ops, replaces):
    """Port of the engine's 'replaces' report (independent of the scoping rules): additions in the superseded
    proposal that this change drops, and the remaining links of the changed systems after the change."""
    if not replaces:
        return [], {}
    kept = {E._op_key(op) for op in ops}
    removed = [f"{op['rel']} {op['source']} -> {op['target']}"
               + (f" ({op['data']})" if op.get("data") else f" ({op.get('segmentation', 'none')})")
               for op in replaces if op["op"] == "add" and E._op_key(op) not in kept]
    touched = {op["source"] for op in ops} | {op["target"] for op in ops}
    conn.autocommit = False
    try:
        for op in ops:
            E._apply(conn, op)
        deps = E._dependencies(conn, touched)
    finally:
        conn.rollback()
        conn.autocommit = True
    return removed, deps


_orig_reason = Finding.reason


def _finding_reason(self):
    chain = " -> ".join(self.path)
    if self.rule == "RD":
        return self.segment
    if self.rule == "R3U":
        return f"can reach a provider of security services to the CDE ({chain}); impact unresolved"
    return _orig_reason(self)


# ---------------------------------------------------------------- loaders ----------------------------
def _set_link(conn, a, b, link):
    rows = list(conn.execute("MATCH (:System {name:$a})-[r:CONNECTS_TO]-(:System {name:$b}) RETURN count(r) AS c", {"a": a, "b": b}))
    if rows[0]["c"] == 0:
        raise ValueError(f"override for a connection that does not exist: {a} -- {b}")
    conn.execute("MATCH (:System {name:$a})-[r:CONNECTS_TO]-(:System {name:$b}) SET r.segmentation = $s, r.from_json = $f, "
                 "r.operation = $o, r.relay_json = $rl",
                 {"a": a, "b": b, "s": link.get("segmentation", "none"), "f": json.dumps(link.get("from", {})),
                  "o": link.get("operation", "any"), "rl": json.dumps(link.get("relay", {}))})


def _create_link(conn, link):
    conn.execute("MATCH (a:System {name:$a}), (b:System {name:$b}) CREATE (a)-[:CONNECTS_TO {segmentation:$s, from_json:$f, "
                 "operation:$o, relay_json:$rl}]->(b)",
                 {"a": link["a"], "b": link["b"], "s": link.get("segmentation", "none"), "f": json.dumps(link.get("from", {})),
                  "o": link.get("operation", "any"), "rl": json.dumps(link.get("relay", {}))})


_ORIG = {}  # the CLI's own baseline loader, captured by install_cli (the CLI imports this module's engine)


def load_baseline(path):
    from scopemoat import cli
    if not path.lower().endswith(".json"):
        return _ORIG["load"](path)
    spec = cli.load_json(path)
    conn = relate.connect(":memory:")
    if "graph" in spec:
        g = spec["graph"]
        for s in g["systems"]:
            if s.get("forwarding", "") not in ("", "common"):
                raise ValueError(f"system {s['name']}: forwarding must be 'common' or absent")
            conn.execute("CREATE (:System {name:$n, zone:$z, role:'', stores_pan:$s, processes_pan:$p, is_tokenizer:false, "
                         "forwarding:$fw})",
                         {"n": s["name"], "z": s["zone"], "s": bool(s.get("stores_pan")), "p": bool(s.get("processes_pan")),
                          "fw": s.get("forwarding", "")})
        for l in g.get("links", []):
            _create_link(conn, l)
        for f in g.get("flows", []):
            conn.execute("MATCH (a:System {name:$a}), (b:System {name:$b}) CREATE (a)-[:SENDS {data:$d, mechanism:$m}]->(b)",
                         {"a": f["source"], "b": f["target"], "d": f["data"], "m": f.get("mechanism", "unknown")})
        for p, c in g.get("secures", []):
            conn.execute("MATCH (a:System {name:$a}), (b:System {name:$b}) CREATE (a)-[:SECURES]->(b)", {"a": p, "b": c})
    else:
        environment.load(conn)
        for o in spec.get("overrides", []):
            if isinstance(o, list):
                _set_link(conn, o[0], o[1], {"segmentation": o[2]})
            else:
                _set_link(conn, o["a"], o["b"], o)
        for f in spec.get("flow_facts", []):
            rows = list(conn.execute("MATCH (:System {name:$a})-[r:SENDS {data:$d}]->(:System {name:$b}) RETURN count(r) AS c",
                                     {"a": f["source"], "b": f["target"], "d": f["data"]}))
            if rows[0]["c"] == 0:
                raise ValueError(f"flow fact for a flow that does not exist: {f}")
            conn.execute("MATCH (:System {name:$a})-[r:SENDS {data:$d}]->(:System {name:$b}) SET r.mechanism = $m",
                         {"a": f["source"], "b": f["target"], "d": f["data"], "m": f.get("mechanism", "unknown")})
    if spec.get("restricted_hops"):
        conn.execute("CREATE (:Baseline {restricted_hops:$p})", {"p": spec["restricted_hops"]})
    E.validate_graph(conn)
    return conn, spec.get("description", "")


def build_store_from_spec(spec_path, rl_path):
    """Write a v4/v5 evidence fixture to a single-file Relate store that the production loader
    (store.open_baseline) reads back. Test stores only; the committed store is rebuilt on approval."""
    from scopemoat import store
    mem, desc = load_baseline(spec_path)
    if os.path.exists(rl_path):
        os.remove(rl_path)
    out = relate.connect(rl_path)
    try:
        store._copy(mem, out)
        rows = list(out.execute("MATCH (b:Baseline) RETURN count(b) AS c"))
        if rows[0]["c"] == 0:
            out.execute("CREATE (:Baseline {restricted_hops:$p})", {"p": E.hop_policy(mem)})
        out.execute("MATCH (b:Baseline) SET b.name = 'test', b.description = $d, b.schema_version = $v",
                    {"d": desc, "v": store.SCHEMA_VERSION})
    finally:
        out.close()
        mem.close()
    return rl_path


def classes_full(m):
    """{system: (confirmed, possible)}: confirmed = best-case class, possible = worst-case class.
    The frozen exact class is UNRESOLVED whenever the two differ."""
    b, w = scope_of(m, False), scope_of(m, True)
    return {n: (_klass(b, n), _klass(w, n)) for n in m.zone}


def install():
    """Install the v5 rules over the engine (and over the CLI's loaders when the CLI is already loaded).
    scopemoat/engine.py calls this on import; scopemoat/cli.py calls install_cli when it finishes loading."""
    import sys
    E.compute_scope = compute_scope
    E.evaluate = evaluate
    Finding.reason = _finding_reason
    cli = sys.modules.get("scopemoat.cli")
    if cli is not None and hasattr(cli, "load_baseline"):
        install_cli(cli)


def install_cli(cli):
    if cli.load_baseline is not load_baseline:
        _ORIG["load"] = cli.load_baseline
        cli.load_baseline = load_baseline
    cli.build_store_from_spec = build_store_from_spec


install()  # idempotent; covers the case where this module is imported before scopemoat.engine

