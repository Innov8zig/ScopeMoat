"""Mechanical baselines B1 (PAN-presence oracle) and B2 (permissive one-hop) on the frozen provider reference graphs.

Definitions: BASELINES.md (committed before this was run). Imports neither scopemoat nor relate; reads the graph
JSON directly. Uses provider_reference/run.py's PRIMARY, VARIANTS and graph_path, writes raw files in the shape
run.py's score() reads, then scores each raw folder with `run.py --score-only` (the committed scorer, unchanged).

Usage (from the repository root, with .venv\\Scripts\\python.exe):
  python provider_reference/baselines/run_baselines.py --test GRAPH   one graph into a temp folder; checks that the
                                                                      scorer's own label scoring reads it; writes
                                                                      nothing in the repository
  python provider_reference/baselines/run_baselines.py                full run, once (refuses if raw_B1/ or raw_B2/ exists)
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PR = os.path.dirname(HERE)  # provider_reference/
sys.path.insert(0, PR)
import run  # noqa: E402  provider_reference/run.py: PRIMARY, VARIANTS, graph_path, load_labels, label_row

ARMS = ("B1", "B2")


def classify(graph):
    """{system: class} for B1 and B2 from one graph's "graph" object (BASELINES.md)."""
    names = sorted(s["name"] for s in graph["systems"])
    cde = {s["name"] for s in graph["systems"] if s.get("stores_pan") is True or s.get("processes_pan") is True}
    for f in graph.get("flows", []):
        if f.get("data") in ("PAN", "SAD"):
            cde.update((f["source"], f["target"]))
    b1 = {n: ("CDE" if n in cde else "OUT") for n in names}
    linked = set()
    for l in graph.get("links", []):  # any link, any segmentation value, either direction
        if l["a"] in cde:
            linked.add(l["b"])
        if l["b"] in cde:
            linked.add(l["a"])
    b2 = {n: ("CDE" if n in cde else "OTHER" if n in linked else "OUT") for n in names}
    return {"B1": b1, "B2": b2}


def raw_record(name, arm, classes):
    path = run.graph_path(name)
    return {"graph": os.path.relpath(path, run.ROOT).replace("\\", "/"),
            "kind": "primary" if name in run.PRIMARY else "variant",
            "primary": name if name in run.PRIMARY else dict(run.VARIANTS)[name],
            "systems": sorted(classes), "classes_python": dict(classes), "classes_relate": dict(classes),
            "providers_agree": True, "best": {}, "worst": {}, "best_relate": {}, "conflicts": [],
            "restricted_hops": "n/a", "note": f"mechanical baseline {arm}; no engine ran"}


def write_raw(name, out_dirs):
    with open(run.graph_path(name), encoding="utf-8") as f:
        g = json.load(f)["graph"]
    cls = classify(g)
    for arm in ARMS:
        with open(os.path.join(out_dirs[arm], name + ".json"), "w", encoding="utf-8") as f:
            json.dump(raw_record(name, arm, cls[arm]), f, indent=1, sort_keys=True)
    return cls


def engine_not_loaded():
    loaded = sorted(m for m in sys.modules if m in ("scopemoat", "relate") or m.startswith("scopemoat."))
    if loaded:
        raise RuntimeError(f"engine modules loaded: {loaded}")


def test(name):
    """One graph into a temp folder; score its labels with the scorer's own functions (run.label_row)."""
    tmp = tempfile.mkdtemp(prefix="provref-baseline-test-")
    dirs = {a: os.path.join(tmp, "raw_" + a) for a in ARMS}
    for d in dirs.values():
        os.makedirs(d)
    cls = write_raw(name, dirs)
    labels = [l for l in run.load_labels() if l["case"] == (name if name in run.PRIMARY else dict(run.VARIANTS)[name])]
    for arm in ARMS:
        with open(os.path.join(dirs[arm], name + ".json"), encoding="utf-8") as f:
            raw = json.load(f)
        print(f"{arm} {name}: classes {cls[arm]}")
        for l in labels:
            r = run.label_row(l, raw)
            print(f"  {r['id']:6} {r['system']:34} publisher {r['publisher']:5} {arm} {r['engine']:5} -> {r['outcome']}")
    engine_not_loaded()
    print(f"test OK: scorer read the {name} raw files for both arms (temp folder {tmp}); no engine module loaded")


def main(argv):
    if len(argv) == 2 and argv[0] == "--test":
        test(argv[1])
        return 0
    if argv:
        print(__doc__)
        return 3
    dirs = {a: os.path.join(HERE, "raw_" + a) for a in ARMS}
    if any(os.path.exists(d) for d in dirs.values()):
        print("raw_B1/ or raw_B2/ already exists: the baselines run once. Not re-running.")
        return 3
    for d in dirs.values():
        os.makedirs(d)
    for name in run.PRIMARY + [v for v, _ in run.VARIANTS]:
        write_raw(name, dirs)
        print(f"raw written: {name} (B1, B2)")
    engine_not_loaded()
    rc = 0
    for arm in ARMS:
        print(f"\n===== scoring {arm} with run.py --score-only =====")
        p = subprocess.run([sys.executable, os.path.join(PR, "run.py"), "--score-only", dirs[arm],
                            os.path.join(HERE, "scored_" + arm)])
        rc = rc or p.returncode
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
