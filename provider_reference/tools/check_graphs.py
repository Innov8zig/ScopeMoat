import json, sys, os
SEG = {"validated", "restricted", "none", "missing"}
DATA = {"PAN", "TOKEN", "OTHER"}
ok = True
paths = sys.argv[2:] or [os.path.join(sys.argv[1], c + ".json") for c in ("A1", "A2", "A3", "G1", "G2")]
for p in paths:
    case = os.path.splitext(os.path.basename(p))[0]
    g = json.load(open(p, encoding="utf-8"))["graph"]
    names = [s["name"] for s in g["systems"]]
    errs = []
    if len(set(names)) != len(names): errs.append("dup names")
    zones = [s["zone"] for s in g["systems"]]
    if len(set(zones)) != len(zones): errs.append("shared zone")
    for s in g["systems"]:
        if not s.get("source"): errs.append(f"no source {s['name']}")
        if not isinstance(s["stores_pan"], bool) or not isinstance(s["processes_pan"], bool): errs.append(f"pan {s['name']}")
    pairs = set()
    for l in g["links"]:
        if l["a"] not in names or l["b"] not in names: errs.append(f"endpoint {l}")
        if l["segmentation"] not in SEG: errs.append(f"seg {l['a']}-{l['b']}")
        for k, v in l.get("from", {}).items():
            if k not in (l["a"], l["b"]) or v not in SEG: errs.append(f"from {l['a']}-{l['b']}")
        for k, v in l.get("relay", {}).items():
            if k not in (l["a"], l["b"]) or v.get("status") not in ("none", "usable"): errs.append(f"relay {l['a']}-{l['b']}")
        if not l.get("source"): errs.append(f"no source {l['a']}-{l['b']}")
        fs = frozenset((l["a"], l["b"]))
        if fs in pairs: errs.append(f"dup link {fs}")
        pairs.add(fs)
    for f in g["flows"]:
        if f["source"] not in names or f["target"] not in names: errs.append(f"flow endpoint {f}")
        if f["data"] not in DATA: errs.append(f"flow data {f}")
        if not f.get("citation"): errs.append(f"flow cite {f}")
        if frozenset((f["source"], f["target"])) not in pairs: errs.append(f"flow without link {f}")
    if len(g["secures"]) != len(g.get("secures_sources", [])): errs.append("secures/sources mismatch")
    for (pv, c), ss in zip(g["secures"], g.get("secures_sources", [])):
        if pv not in names or c not in names or ss["provider"] != pv or ss["target"] != c or not ss.get("source"): errs.append(f"secures {pv}->{c}")
    print(f"{case}: nodes={len(names)} links={len(g['links'])} flows={len(g['flows'])} secures={len(g['secures'])} {'OK' if not errs else errs}")
    ok = ok and not errs
sys.exit(0 if ok else 1)
