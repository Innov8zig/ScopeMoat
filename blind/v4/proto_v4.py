"""PROTOTYPE v4 (blind review). Implements blind/v4/FORMAT.md. NOT the engine.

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

    def copy(self):
        c = Model()
        c.zone, c.pan, c.policy = dict(self.zone), set(self.pan), self.policy
        c.links = [json.loads(json.dumps(l)) for l in self.links]
        c.flows = [dict(f) for f in self.flows]
        c.secures = list(self.secures)
        return c

    # directions: {(x, y): {"seg", "op", "src"}}; relay: {(n, y): {"status", "ops"}} for n forwarding toward y
    def directions(self):
        if getattr(self, "_dir_cache", None) is not None:
            d, relay = self._dir_cache
            return dict(d), dict(relay)  # shallow copies: callers replace values, never mutate them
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
                if cur is None or cur["seg"] in ("missing", "validated"):
                    d[(s, t)] = {"seg": "restricted", "op": (cur or {}).get("op", "transfer"), "src": "flow:direct"}
            elif cur is None:
                d[(s, t)] = {"seg": "missing", "op": "transfer", "src": f"flow:{f['mechanism']}"}
            if d.get((t, s)) is None:
                d[(t, s)] = {"seg": "missing", "op": "transfer", "src": "flow:reverse"}
        return d, relay


# ---------------------------------------------------------------- scope -----------------------------
def scope_of(m, worst, extra=None):
    """Best (worst=False) or worst (worst=True) case scope as {system: Finding}.
    extra: one resolved fact {"kind": "dir", "x", "y"} | {"kind": "relay", "n", "y"} | {"kind": "sec", "x", "p"}."""
    d, relay = m.directions()
    extra = extra or {}
    if extra.get("kind") == "dir" and (extra["x"], extra["y"]) in d:  # resolve only evidence present in this state
        d[(extra["x"], extra["y"])] = dict(d[(extra["x"], extra["y"])], seg="none")
    if extra.get("kind") == "relay":
        relay[(extra["n"], extra["y"])] = {"status": "usable", "ops": ["any"]}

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
            ok = worst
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
            if possible(u, p) and (worst or (extra.get("kind") == "sec" and extra["x"] == u and extra["p"] == p)):
                scope[u] = Finding(u, "R3U", [u, p], ", ".join(sorted(providers[p])))
                break
    return scope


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


def _facts(m, worst_scope):
    d, relay = m.directions()
    facts = []
    order = {"flow:unknown": 0, "flow:mediated": 0, "flow:offline": 0, "link": 1, "zone": 1, "flow:reverse": 2}
    missing = [(order.get(v["src"], 1), x, y) for (x, y), v in d.items() if v["seg"] == "missing"]
    for _, x, y in sorted(missing):  # a flow's stated direction first, its reverse last
        facts.append(({"kind": "dir", "x": x, "y": y}, f"segmentation evidence on {x} -> {y} (none recorded)"))
    for p, c in sorted(set(m.secures)):
        for u in sorted(m.zone):
            if (u, p) in d and u != p:
                facts.append(({"kind": "sec", "x": u, "p": p}, None))
    for (x, y), v in sorted(d.items()):
        rec = relay.get((x, y))
        if x in worst_scope and (not rec or rec["status"] == "unknown"):
            facts.append(({"kind": "relay", "n": x, "y": y}, f"whether {x} can forward traffic onward to {y} (onward access not recorded)"))
    return facts


def _reason(x, fact, desc, f_after, providers, endpoints):
    if fact["kind"] == "sec":
        p = fact["p"]
        return (f"{x} can now reach {p}, which provides security services to {', '.join(providers.get(p, []))}. "
                f"Missing fact: whether {x} can affect identities, access or the other security services {p} provides "
                f"for those systems (C2c, C2d).")
    path = " -> ".join(f_after.path) if f_after and f_after.path else x
    if x in endpoints:
        return f"{x} gains access through this change ({path}). Missing fact: {desc}. If it is resolved, {x} is in scope (C7b)."
    return (f"{x} is affected by this change without being part of it ({path}). Missing fact: {desc}. "
            f"If it is resolved, {x} is in scope (C7b, C7c).")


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
    review = {}
    if not entered and not moved:
        providers = {}
        for p, c in after.secures:
            if c in ab and ab[c].category == "CDE":
                providers.setdefault(p, []).append(c)
        candidates = [n for n in after.zone if n not in ab]
        endpoints = {op[k] for op in ops for k in ("source", "target")}
        for fact, desc in _facts(after, aw):
            if fact["kind"] == "sec" and fact["p"] not in providers:
                continue
            fa = scope_of(after, False, fact)
            if not any(x in fa and x not in review for x in candidates):
                continue  # this fact adds nothing after the change: no need to evaluate the before state
            fb = scope_of(before, False, fact)
            for x in candidates:
                if x not in review and x in fa and x not in fb:
                    review[x] = Finding(x, "RD", [x], _reason(x, fact, desc, fa.get(x), providers, endpoints))
    if entered or moved:
        verdict, summary = E.BLOCK, f"{len(entered)} system(s) enter scope, {len(moved)} move into the CDE"
    elif review:
        verdict, summary = E.REVIEW, f"{len(review)} system(s) gain access whose effect on the CDE depends on one unresolved fact"
    else:
        verdict, summary = E.PASS, E.PASS_TEXT
    r = Result(verdict, summary, entered, moved, review, [], [], [], {}, bb, ab, notes)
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


def install():
    E.compute_scope = compute_scope
    E.evaluate = evaluate
    Finding.reason = _finding_reason
    cli.load_baseline = load_baseline
