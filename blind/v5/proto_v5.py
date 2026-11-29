"""PROTOTYPE v5 (blind review). Implements blind/v4/FORMAT.md as amended by blind/v5/RULES.md. NOT the engine.

Patches scopeguard in memory when install() is called (by blind/v4/checks_v4.py --patch, or the runners).
Does not modify scopeguard/, the store or any fixture on disk.
"""
import json
import os

import relate

from scopeguard import cli, environment
from scopeguard import engine as E
from scopeguard.engine import Finding, Result

RANK = {"OUT": 0, "UNRESOLVED": 1, "OTHER": 2, "CDE": 3}
PERMISSIVE = {"none": 3, "restricted": 2, "missing": 1, "validated": 0}


# ---------------------------------------------------------------- model -----------------------------
class Model:
    """In-memory view of the graph with directional evidence. Built from a Relate connection."""

    def __init__(self):
        self.zone, self.pan, self.links, self.flows, self.secures = {}, set(), [], [], []
        self.policy = E.DEFAULT_HOP_POLICY
        self.conflicts = []

    @classmethod
    def from_conn(cls, conn):
        m = cls()
        for r in conn.execute("MATCH (s:System) RETURN s.name AS n, s.zone AS z, s.stores_pan AS s, s.processes_pan AS p"):
            m.zone[r["n"]] = r["z"]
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
        return m

    def conflicts_now(self):
        self.directions()
        return list(self.conflicts)

    def copy(self):
        c = Model()
        c.zone, c.pan, c.policy = dict(self.zone), set(self.pan), self.policy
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
class _Scope(dict):
    """{system: Finding}, plus the transit table: nxt[(n, op_in)] set means n forwards op_in traffic to the CDE."""
    nxt, cde = None, None


def scope_of(m, worst, extra=None):
    """Best (worst=False) or worst (worst=True) case scope as {system: Finding}.
    extra: one resolved fact {"kind": "dir", "x", "y"} | {"kind": "relay", "n", "y"} | {"kind": "sec", "x", "p"}."""
    d, relay = m.directions()
    facts = extra if isinstance(extra, (list, tuple, set, frozenset)) else ([extra] if extra else [])
    sec_facts, node_relay = set(), set()
    for fct in facts:
        k = fct[0]
        if k == "dir" and (fct[1], fct[2]) in d and d[(fct[1], fct[2])]["seg"] == "missing":  # only evidence present here
            d[(fct[1], fct[2])] = dict(d[(fct[1], fct[2])], seg="none")
        elif k == "relay" and fct[2] == "*":
            node_relay.add(fct[1])  # n forwards onward wherever no relay record says otherwise
        elif k == "relay":
            rec = relay.get((fct[1], fct[2]))
            if not rec or rec["status"] == "unknown":
                relay[(fct[1], fct[2])] = {"status": "usable", "ops": (rec or {}).get("ops", ["any"])}
        elif k == "sec":
            sec_facts.add((fct[1], fct[2]))
    extra = {}

    def possible(x, y):
        s = d.get((x, y))
        return bool(s) and (s["seg"] in ("none", "restricted") or (worst and s["seg"] == "missing"))

    def opened(x, y):
        s = d.get((x, y))
        return bool(s) and (s["seg"] == "none" or (worst and s["seg"] == "missing"))

    def relay_ok(n, y, op_in):
        rec = relay.get((n, y))
        if rec and rec["status"] in ("none", "usable"):
            ok = rec["status"] == "usable"
        elif d.get((n, y), {}).get("seg") == "restricted" and m.policy == "in_scope":
            ok = True  # C6b default for restricted links
        else:
            ok = worst or (rec is None and n in node_relay)
        ops = rec["ops"] if rec else ["any"]
        return ok and ("any" in ops or op_in in ops)

    nbrs = {}
    for (x, y) in d:
        nbrs.setdefault(x, set()).add(y)
        nbrs.setdefault(y, set()).add(x)

    scope = {}
    chd = set(m.pan)
    for f in m.flows:
        if f["data"] == "PAN":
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
    # C2b: (n, op_in) routable if n can forward op_in traffic onward to the CDE; fixed point
    ops = {"any"} | {v["op"] for v in d.values()}
    nxt = {}
    changed = True
    while changed:
        changed = False
        for n in sorted(nbrs):
            if n in cde:
                continue
            for op_in in sorted(ops):
                if (n, op_in) in nxt:
                    continue
                for y in sorted(nbrs[n]):
                    if not possible(n, y) or not relay_ok(n, y, op_in):
                        continue
                    if y in cde or (y, d[(n, y)]["op"]) in nxt:
                        nxt[(n, op_in)] = y
                        changed = True
                        break

    def route(n, op_in):
        path, seen = [n], set()
        while n not in cde and (n, op_in) not in seen:
            seen.add((n, op_in))
            y = nxt[(n, op_in)]
            op_in = d[(n, y)]["op"]
            n = y
            path.append(n)
        return path
    for u in sorted(nbrs):
        if u in scope:
            continue
        for n in sorted(nbrs[u]):
            if n not in cde and possible(u, n) and (n, d[(u, n)]["op"]) in nxt:
                p = [u] + route(n, d[(u, n)]["op"])
                rel = any(d.get((a, b), {}).get("seg") == "restricted" for a, b in zip(p, p[1:]))
                scope[u] = Finding(u, "R4R" if rel else "R4", p)
                break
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
    base, p0, n0 = E._normalize([{k: v for k, v in o.items() if k not in ("from", "relay", "mechanism", "operation")} for o in ops])
    problems += p0
    notes += n0
    for orig, o in zip([o for o in ops], base):
        o = dict(o)
        for claim in ("from", "relay"):
            if orig.get(claim):
                notes.append(f"the change claims {claim} evidence on {orig['source']} -- {orig['target']}; "
                             "a claim is not evidence, so it is treated as missing")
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
        return f"whether {f[1]} forwards traffic onward (no relay evidence recorded)"
    if f[0] == "relay":
        return f"whether {f[1]} forwards traffic onward to {f[2]} (recorded as unknown)"
    served = ", ".join(_SECURES.get(f[2], [])) or "the CDE"
    return (f"whether {f[1]} can affect identities, access or the other security services {f[2]} provides "
            f"to {served} (C2c, C2d)")


DEPTH_CAP = 40


FACT_BUDGETS = (0, 1, 2, 3, 4, 6, 8, 12)  # routes are tried with the fewest unresolved facts first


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

    def relay_need(n, y, op_in):
        rec = relay.get((n, y))
        ops = rec["ops"] if rec else ["any"]
        if not ("any" in ops or op_in in ops):
            return None
        if rec and rec["status"] == "none":
            return None
        if rec and rec["status"] == "usable":
            return []
        if d.get((n, y), {}).get("seg") == "restricted" and m.policy == "in_scope":
            return []
        # No record: the unknown is whether n forwards onward at all (one fact per system).
        # A record with status unknown is evidence about this pair only.
        return [("relay", n, y)] if rec else [("relay", n, "*")]

    nbrs = {}
    for (a, b) in d:
        nbrs.setdefault(a, set()).add(b)
        nbrs.setdefault(b, set()).add(a)
    chd = set(m.pan)
    for f in m.flows:
        if f["data"] == "PAN":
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


TRANSIT_CAP = 200000  # backward search steps per evaluation; reaching it is reported (fail-closed)


def _transit(m, dc, rc, want, test, covered=None):
    """One backward search from every possible CDE end over all routes that relay through other systems.
    want: systems still looking for a witness. test(x, path, facts) -> True accepts a witness for x.
    Returns (unresolved systems if the step limit was reached, else empty)."""
    d, relay = m.directions()

    def step(u, v):
        s = d.get((u, v))
        if not s or s["seg"] == "validated":
            return None
        return [("dir", u, v)] if s["seg"] == "missing" else []

    def relay_need(n, y, op_in):
        rec = relay.get((n, y))
        ops = rec["ops"] if rec else ["any"]
        if not ("any" in ops or op_in in ops):
            return None
        if rec and rec["status"] == "none":
            return None
        if rec and rec["status"] == "usable":
            return []
        if d.get((n, y), {}).get("seg") == "restricted" and m.policy == "in_scope":
            return []
        return [("relay", n, y)] if rec else [("relay", n, "*")]

    preds = {}
    for (a, b) in d:
        preds.setdefault(b, set()).add(a)
    chd = set(m.pan)
    for f in m.flows:
        if f["data"] == "PAN":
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
    inbound_ops = {}
    for (a, b), v in d.items():
        inbound_ops.setdefault(b, set()).add(v["op"])
    tails = {a for a, _ in dc} | {n for n, _ in rc}
    reaches_change, todo = set(tails), list(tails)
    while todo:
        v = todo.pop()
        for u in preds.get(v, ()):
            if u not in reaches_change and step(u, v) is not None:
                reaches_change.add(u)
                todo.append(u)
    cut = [False]
    for budget in FACT_BUDGETS:
        if not want:
            break
        seen, cut[0] = {}, False
        frontier = [((y,), frozenset(f), u) for y, f, u in starts if len(f) <= budget]
        while frontier and want:
            nxt = []
            for path, facts, used in frontier:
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
                        r = relay_need(v, w, d[(u, v)]["op"])
                        if r is None:
                            continue
                        need = need + r
                    f2 = facts | frozenset(need)
                    if len(f2) > budget:
                        cut[0] = True
                        continue
                    u2 = used or (u, v) in dc or (u, v) in rc or (w is not None and (v, w) in rc)
                    steps += 1
                    if steps > TRANSIT_CAP:
                        return sorted(want & reaches_change)
                    key = (u, v, u2)
                    lst = seen.setdefault(key, [])
                    if any(o <= f2 for o in lst):
                        continue
                    lst[:] = [o for o in lst if not f2 <= o] + [f2]
                    p2 = (u,) + path
                    if u2 and u in want and test(u, list(p2), sorted(f2)):
                        want.discard(u)
                    if u2 and single and covered:
                        # Sound prune for a change on one pair: if the baseline, under these facts plus the relay
                        # fact any upstream system would add at u, already forwards u's incoming traffic to the CDE,
                        # no system upstream of u can be a witness through this route.
                        rec = relay.get((u, v))
                        extra = () if rec or (d[(u, v)]["seg"] == "restricted" and m.policy == "in_scope") else (("relay", u, "*"),)
                        if covered(u, inbound_ops.get(u, ()), f2 | frozenset(extra)):
                            continue
                    nxt.append((p2, f2, u2))
            frontier = nxt
    # If the largest budget still cut routes off, the search was not exhaustive: undecided systems that
    # can reach a change element are reported, never passed.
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

    def test(x, path, facts):
        ka, kb = _klass(under(after, "a", facts), x), _klass(under(before, "b", facts), x)
        if RANK[ka] > RANK[kb]:
            out[x] = (ka, path, list(facts), kb)
            return True
        return False
    def covered(u, ops_in, facts):
        sc = under(before, "b", facts)
        return u in sc.cde or all((u, op) in sc.nxt for op in ops_in)
    capped = _transit(after, dc, rc, want, test, covered)
    return out, capped


def _basis_removed(ops, bb, ab):
    removed = {frozenset((o["source"], o["target"])) for o in ops if o["op"] == "remove"}
    out = {}
    for n, f in bb.items():
        if n in ab and _klass(bb, n) == _klass(ab, n) and f.path:
            if any(frozenset(p) in removed for p in zip(f.path, f.path[1:])):
                out[n] = (f"basis removed ({f.rule}: {' -> '.join(f.path)}); class unchanged ({_klass(ab, n)}) "
                          f"through {ab[n].rule}: {' -> '.join(ab[n].path) or n}")
    return out


def evaluate(conn, ops, replaces=None):
    E.validate_graph(conn)
    ops, problems, notes = _normalize(ops)
    before = Model.from_conn(conn)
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
    bb, bw, ab, aw = scope_of(before, False), scope_of(before, True), scope_of(after, False), scope_of(after, True)
    cb = {n: (("CDE" if bb[n].category == "CDE" else "OTHER") if n in bb else ("UNRESOLVED" if n in bw else "OUT")) for n in before.zone}
    ca = {n: (("CDE" if ab[n].category == "CDE" else "OTHER") if n in ab else ("UNRESOLVED" if n in aw else "OUT")) for n in after.zone}
    entered = {k: v for k, v in ab.items() if k not in bb}
    moved = {k: v for k, v in ab.items() if k in bb and v.category == "CDE" and bb[k].category != "CDE"}
    reductions = sorted(n for n in before.zone if RANK[ca[n]] < RANK[cb[n]])
    review, review_groups, review_detail = {}, {}, {}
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
                anchor = next((n for n in path if n in endpoints), x)
                facts_txt = "; ".join(_fact_text(f) for f in facts) or "none"
                grouped.setdefault(anchor, []).append(
                    (x, path.index(anchor) if anchor in path else 0, f"{x} could go from {kb} to {ka} only because of this change ({' -> '.join(path)}); "
                        f"unresolved, together: {facts_txt}"))
            for x in capped:
                grouped.setdefault(x, []).append(
                    (x, 0, f"{x}: route search limit reached without a decision; treated as unresolved (fail-closed)"))
            for anchor, items in sorted(grouped.items()):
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
        verdict, summary = E.BLOCK, f"{len(entered)} system(s) enter scope, {len(moved)} move into the CDE"
    elif review:
        verdict, summary = E.REVIEW, f"{len(review)} system(s) gain access whose effect on the CDE depends on one unresolved fact"
    else:
        verdict, summary = E.PASS, E.PASS_TEXT
    r = Result(verdict, summary, entered, moved, review, [], [], [], {}, bb, ab, notes)
    r.review_groups = review_groups
    r.review_detail = review_detail
    r.basis_removed = _basis_removed(ops, bb, ab)
    r.reductions = reductions
    r.reduction_detail = {n: f"{cb[n]} -> {ca[n]} (pending validation)" for n in reductions}
    return r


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


_orig_load = cli.load_baseline


def load_baseline(path):
    if not path.lower().endswith(".json"):
        return _orig_load(path)
    spec = cli.load_json(path)
    conn = relate.connect(":memory:")
    if "graph" in spec:
        g = spec["graph"]
        for s in g["systems"]:
            conn.execute("CREATE (:System {name:$n, zone:$z, role:'', stores_pan:$s, processes_pan:$p, is_tokenizer:false})",
                         {"n": s["name"], "z": s["zone"], "s": bool(s.get("stores_pan")), "p": bool(s.get("processes_pan"))})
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
    from scopeguard import store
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
    cli.build_store_from_spec = build_store_from_spec
    E.compute_scope = compute_scope
    E.evaluate = evaluate
    Finding.reason = _finding_reason
    cli.load_baseline = load_baseline
