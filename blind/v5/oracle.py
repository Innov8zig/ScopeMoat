"""Literal-rule oracle for v5: enumerate every resolution of the unknowns on small random graphs.
REVIEW iff some resolution R gives class_after(x, R) > class_before(x, R) for some x; BLOCK iff R = {} already does.
Usage: python blind/v5/oracle.py SEED CASES   (ORACLE_MODE=b for the harder generator; PROTO_DIR to test a copy)
Limit: the oracle shares v5's scope_of semantics. It tests the witness search, the prunes and the change
detection against the literal rule, not the scoping semantics themselves."""
import sys, json, random, itertools, os, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT); sys.path.insert(0, os.environ.get("PROTO_DIR", HERE))
import proto_v5 as P; P.install()
from scopeguard import cli
import scopeguard.engine as E

def facts_of(m):
    """Every unknown the rule may resolve: missing directions, forwarding per ingress-relay-egress step
    (one fact per system with a recorded common policy), unrecorded link operations, security impact."""
    d, relay = m.directions()
    out = set()
    for (a, b), v in d.items():
        if v["seg"] == "missing":
            out.add(("dir", a, b))
        if v["op"] == "unknown":
            out.add(("op", a, b))
    for (n, y), v in d.items():
        if v["seg"] == "validated":
            continue
        rec = relay.get((n, y))
        if rec and rec["status"] in ("none", "usable"):
            continue
        if v["seg"] == "restricted" and m.policy == "in_scope":
            continue
        for (u, n2), w in d.items():
            if n2 == n and u != y and w["seg"] != "validated":
                out.add(P._relay_fact(m, n, u, y))
    provs = {p for p, c in m.secures}
    for p in provs:
        for u in m.zone:
            if u != p and (u, p) in d and d[(u, p)]["seg"] != "validated":
                out.add(("sec", u, p))
    return out


def oracle(before, after):
    U = sorted(facts_of(before) | facts_of(after))
    if len(U) > 14:
        return None
    risers, block = set(), False
    for k in range(len(U) + 1):
        for R in itertools.combinations(U, k):
            sa, sb = P.scope_of(after, False, list(R)), P.scope_of(before, False, list(R))
            for x in after.zone:
                if P.RANK[P._klass(sa, x)] > P.RANK[P._klass(sb, x)]:
                    risers.add(x)
                    if k == 0:
                        block = True
    return ("BLOCK" if block else "REVIEW" if risers else "PASS"), risers, len(U)

MODE = os.environ.get("ORACLE_MODE", "a")
SEGS = ["none", "none", "restricted", "missing", "missing", "validated"]
def rand_graph(rng, n):
    names = [f"s{i}" for i in range(n)]
    zones = [f"z{rng.randrange(max(2, n - 2))}" for _ in names]
    systems = [{"name": nm, "zone": z, "stores_pan": i == 0, "processes_pan": i == 0} for i, (nm, z) in enumerate(zip(names, zones))]
    links, pairs = [], set()
    for _ in range(rng.randint(n - 1, n + 3)):
        a, b = rng.sample(names, 2)
        if frozenset((a, b)) in pairs: continue
        pairs.add(frozenset((a, b)))
        l = {"a": a, "b": b, "segmentation": rng.choice(SEGS)}
        if rng.random() < .3: l["from"] = {rng.choice([a, b]): rng.choice(SEGS)}
        if rng.random() < .4: l["relay"] = {rng.choice([a, b]): {"status": rng.choice(["usable", "none", "unknown"])}}
        if rng.random() < .15: l["operation"] = "token-push"
        links.append(l)
    flows = []
    if rng.random() < .3:
        a, b = rng.sample(names, 2); flows.append({"source": a, "target": b, "data": "TOKEN", "mechanism": rng.choice(["direct", "unknown", "offline"])})
    secures = [[rng.choice(names[1:]), names[0]]] if rng.random() < .4 else []
    return {"description": "random", "graph": {"systems": systems, "links": links, "flows": flows, "secures": secures}}, names, pairs

def rand_graph_b(rng, n):
    """Harder shapes: a relay chain toward the CDE, flat zones, recorded relays, a security provider."""
    names = [f"s{i}" for i in range(n)]
    zones = {nm: f"z{i}" for i, nm in enumerate(names)}
    for nm in rng.sample(names[1:], rng.randint(2, 4)):
        zones[nm] = "flat"
    systems = [{"name": nm, "zone": zones[nm], "stores_pan": i == 0, "processes_pan": i == 0} for i, nm in enumerate(names)]
    links, pairs = [], set()
    def add(a, b):
        if a == b or frozenset((a, b)) in pairs: return
        pairs.add(frozenset((a, b)))
        l = {"a": a, "b": b, "segmentation": rng.choice(["none", "none", "restricted", "missing", "validated"])}
        if rng.random() < .25: l["from"] = {rng.choice([a, b]): rng.choice(["validated", "missing", "none"])}
        r = {}
        for e in (a, b):
            if rng.random() < .55: r[e] = {"status": rng.choice(["usable", "usable", "none", "unknown"])}
        if r: l["relay"] = r
        if rng.random() < .1: l["operation"] = "token-push"
        links.append(l)
    chain = names[:]; rng.shuffle(chain[1:])
    for a, b in zip(chain, chain[1:]): add(a, b)
    for _ in range(rng.randint(1, 3)): add(*rng.sample(names, 2))
    secures = [[rng.choice(names[1:]), names[0]]] if rng.random() < .6 else []
    flows = [{"source": a, "target": b, "data": "TOKEN", "mechanism": rng.choice(["direct", "unknown"])} for a, b in [rng.sample(names, 2)]] if rng.random() < .3 else []
    return {"description": "random-b", "graph": {"systems": systems, "links": links, "flows": flows, "secures": secures}}, names, pairs

def rand_ops(rng, names, pairs, g):
    ops = []
    for _ in range(1 if rng.random() < (.7 if MODE == "a" else .5) else 2):
        r = rng.random()
        if r < .6:
            a, b = rng.sample(names, 2)
            if frozenset((a, b)) not in pairs:
                ops.append({"op": "add", "rel": "CONNECTS_TO", "source": a, "target": b, "segmentation": rng.choice(["none", "restricted", "missing"])})
        elif r < .8 and g["graph"]["links"]:
            l = rng.choice(g["graph"]["links"]); ops.append({"op": "remove", "rel": "CONNECTS_TO", "source": l["a"], "target": l["b"]})
        else:
            a, b = rng.sample(names, 2); ops.append({"op": "add", "rel": "SENDS", "source": a, "target": b, "data": "TOKEN"})
    return ops

def run(seed, N):
    rng = random.Random(seed); stats = {"cases": 0, "skipped": 0, "verdict_mismatch": [], "set_mismatch": [], "U": []}
    t0 = time.time()
    while stats["cases"] < N:
        n = rng.randint(4, 7) if MODE == "a" else rng.randint(5, 7)
        g, names, pairs = (rand_graph if MODE == "a" else rand_graph_b)(rng, n)
        ops = rand_ops(rng, names, pairs, g)
        if not ops: continue
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as t: json.dump(g, t)
        try:
            conn, _ = cli.load_baseline(t.name)
        except Exception:
            os.remove(t.name); continue
        try:
            r = E.evaluate(conn, ops)
            if r.problems:
                continue
            before = P.Model.from_conn(conn); after = before.copy()
            nops, _, _ = P._normalize(ops)
            for op in nops: P._apply_model(after, op)
            o = oracle(before, after)
            if o is None:
                stats["skipped"] += 1; continue
            ov, orisers, nU = o; stats["U"].append(nU); stats["cases"] += 1
            if stats["cases"] % 20 == 0:
                print(f"  {stats['cases']}/{N} cases, {time.time() - t0:.0f}s, mismatches so far "
                      f"{len(stats['verdict_mismatch'])}", flush=True)
            stats.setdefault("mix", {}); stats["mix"][ov] = stats["mix"].get(ov, 0) + 1
            v = {"PASS": "PASS", "BLOCK": "BLOCK", E.REVIEW: "REVIEW"}.get(r.verdict, r.verdict)
            flagged = set(r.review) | {m for vs in getattr(r, "review_groups", {}).values() for m in vs}
            if v != ov:
                stats["verdict_mismatch"].append((seed, stats["cases"], v, ov, g, ops, sorted(orisers)))
                if os.environ.get("STOP_FIRST"):
                    break
            elif v == "REVIEW" and flagged != orisers:
                stats["set_mismatch"].append((seed, stats["cases"], sorted(flagged), sorted(orisers), g, ops))
        finally:
            conn.close(); os.remove(t.name)
    stats["secs"] = time.time() - t0
    return stats

if __name__ == "__main__":
    print(f"oracle: seed {sys.argv[1]}, {sys.argv[2]} cases, generator {MODE}; each case tries every "
          f"combination of up to 14 unknowns (about 35 s per 200 cases on the build machine)", flush=True)
    s = run(int(sys.argv[1]), int(sys.argv[2]))
    vm, sm = s["verdict_mismatch"], s["set_mismatch"]
    print(f"cases {s['cases']} (skipped {s['skipped']} with >14 unknowns), unknowns per case max {max(s['U'])} mean {sum(s['U'])/len(s['U']):.1f}, {s['secs']:.0f}s")
    print(f"verdict mismatches {len(vm)}; flagged-set mismatches {len(sm)}")
    from collections import Counter
    print("kinds:", Counter((m[2], m[3]) for m in vm))
    print("oracle verdict mix:", s.get("mix"))
    json.dump({"vm": vm[:20], "sm": sm[:20]}, open(os.path.join(os.environ.get("ORACLE_OUT", "."), f"oracle_mismatches_{sys.argv[1]}.json"), "w"))
