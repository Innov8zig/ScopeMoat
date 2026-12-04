"""Export the explorer's "Relate computes the scope" data (python -m explorer.build_classes [--check]).

For each state, records the inputs the Cypher implementation of the scoping rules reads
(experiments/relate_classes.py: systems, data flows, security services, per-direction REACH evidence),
its exact query plan, and the classes the shipped Python rules compute (rules_v5.classes). The page
explorer/scope.html runs that plan in Relate's WebAssembly build and compares every in-scope class with the
Python rules; explorer/classes_parity.mjs does the same in Node. UNRESOLVED is shown from the Python rules:
the worst case is not asked of Relate (README, "What Relate decides").

Writes explorer/data/classes.json only. Nothing here changes the engine.
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scopemoat import cli  # noqa: E402  (installs v5 over the engine and the loader)
from scopemoat import rules_v5 as V  # noqa: E402
from experiments import relate_classes as RC  # noqa: E402

OUT = os.path.join(ROOT, "explorer", "data", "classes.json")
LABEL = {"CDE": "CDE", "OTHER": "other in scope", "UNRESOLVED": "unresolved", "OUT": "out of scope"}


def _model(path):
    conn, _ = cli.load_baseline(path)
    try:
        return V.Model.from_conn(conn)
    finally:
        conn.close()


def _after(m, change):
    norm, problems, _ = V._normalize(json.load(open(change, encoding="utf-8"))["ops"])
    if problems:
        raise SystemExit(f"invalid change {change}: {problems}")
    m1 = m.copy()
    for o in norm:
        V._apply_model(m1, o)
    return m1


def _state(sid, title, source, m):
    py = V.classes(m)
    rel = RC.classes(m, V.scope_of(m, True))  # also proves the export matches before writing it
    if rel != py:
        raise SystemExit(f"{sid}: Relate queries and Python rules differ; not exporting")
    return {"id": sid, "title": title, "source": source, "inputs": RC.inputs(m),
            "python": {n: LABEL[k] for n, k in sorted(py.items())}}


def build(write=True):
    b = _model(os.path.join(ROOT, "graph", "brightline.rl"))
    change = os.path.join(ROOT, "changes", "bi_to_orders.json")
    seg = _model(os.path.join(ROOT, "fixtures", "t1_segmented.json"))
    states = [
        _state("brightline", "Brightline baseline (default policy)", "graph/brightline.rl", b),
        _state("brightline_change", "Brightline with the proposed change (BI joins the orders network)",
               "graph/brightline.rl + changes/bi_to_orders.json", _after(b, change)),
        _state("segmented_change", "Segmented variant with the same change (forwarding facts not recorded)",
               "fixtures/t1_segmented.json + changes/bi_to_orders.json", _after(seg, change)),
    ]
    from experiments.w3_gke import run as W3
    import relate
    d = tempfile.mkdtemp(prefix="scopemoat-classes-")
    titles = {"documented_controls": "Google PCI on GKE blueprint (reconstruction): documented controls",
              "out_to_in_denial_not_recorded": "Google PCI on GKE blueprint (reconstruction): out-to-in denial not recorded"}
    for name, oti in W3.VARIANTS:
        p = os.path.join(d, name + ".rl")
        W3.build(p, oti)
        c = relate.connect(p, read_only=True)
        try:
            m = V.Model.from_conn(c)
        finally:
            c.close()
        states.append(_state("w3_" + name, titles[name], "python -m experiments.w3_gke.run (" + name + ")", m))
    data = {"schema": 1, "plan": RC.plan(), "states": states}
    text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    if write:
        with open(OUT, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    return text, data


def check():
    text, _ = build(write=False)
    try:
        same = open(OUT, encoding="utf-8").read() == text
    except OSError as e:
        print(f"classes data: cannot read {os.path.relpath(OUT, ROOT)}: {e}")
        return 1
    print("classes data: current" if same else "classes data: STALE; rerun python -m explorer.build_classes")
    return 0 if same else 1


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(check())
    _, data = build()
    print(f"wrote {os.path.relpath(OUT, ROOT)}: {len(data['states'])} states")
    for s in data["states"]:
        k = list(s["python"].values())
        print(f"  {s['id']}: {len(k)} systems; CDE {k.count('CDE')}, other {k.count('other in scope')}, "
              f"unresolved {k.count('unresolved')}, out {k.count('out of scope')}")
