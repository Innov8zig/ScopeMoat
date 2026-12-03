import json, sys
def build(n):
    """n forwarding systems: s1 (restricted link to CDE s0) plus a flat clique s2..sn, all relays usable;
    x outside; the change attaches x to s3 (s2 when n == 2)."""
    sysl = [{"name": "s0", "zone": "cde", "stores_pan": True, "processes_pan": True}]
    sysl += [{"name": f"s{i}", "zone": "flat", "stores_pan": False, "processes_pan": False} for i in range(1, n + 1)]
    sysl.append({"name": "x", "zone": "out", "stores_pan": False, "processes_pan": False})
    rel = lambda *ns: {k: {"status": "usable"} for k in ns}
    links = [{"a": "s1", "b": "s0", "segmentation": "restricted", "relay": rel("s1")}]
    clique = [f"s{i}" for i in range(2, n + 1)]
    for i, a in enumerate(clique):
        for b in clique[i + 1:]:
            links.append({"a": a, "b": b, "segmentation": "none", "relay": rel(a, b)})
    links.append({"a": "s2", "b": "s1", "segmentation": "none", "relay": rel("s2", "s1")})
    g = {"description": f"forwarding clique, {n} forwarding systems", "graph": {"systems": sysl, "links": links, "flows": [], "secures": []}}
    target = "s3" if n >= 3 else "s2"
    chg = {"description": f"x joins {target}", "ops": [{"op": "add", "rel": "CONNECTS_TO", "source": "x", "target": target, "segmentation": "none"}]}
    return g, chg
if __name__ == "__main__":
    n = int(sys.argv[1]); g, c = build(n)
    out = sys.argv[2] if len(sys.argv) > 2 else "."
    json.dump(g, open(f"{out}/clique{n}.json", "w"), indent=1)
    json.dump(c, open(f"{out}/clique{n}_change.json", "w"), indent=1)
