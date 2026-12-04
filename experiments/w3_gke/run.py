"""W3: classify Google's PCI on GKE blueprint with ScopeMoat's unchanged rules (see LABELS.md).

Builds two throwaway Relate stores in a temporary folder (nothing is written to the repo),
classifies every system with the v5 rules twice (Python transit search and the gate's Relate
provider), and compares the result with labels.json. Exit 0 when every label matches and both
providers agree, 1 otherwise.

Usage: python -m experiments.w3_gke.run
"""
import json
import os
import sys
import tempfile

import relate

from scopemoat import reach, rules_v5 as R, store

HERE = os.path.dirname(os.path.abspath(__file__))
L = json.load(open(os.path.join(HERE, "labels.json"), encoding="utf-8"))
IN = L["in_scope_published_by_google"]
OUT = L["out_of_scope_by_cluster_placement_our_inference"]
GW = L["unscored"][0]
VARIANTS = (("documented_controls", "validated"), ("out_to_in_denial_not_recorded", "missing"))


def build(path, out_to_in):
    c = relate.connect(path)
    for n in IN:
        c.execute("CREATE (:System {name:$n, zone:'gke-in-scope', role:'in-scope microservice', stores_pan:false, "
                  "processes_pan:true, is_tokenizer:false})", {"n": n})
    for n in OUT + [GW]:
        c.execute("CREATE (:System {name:$n, zone:'gke-out-of-scope', role:'out-of-scope service', stores_pan:false, "
                  "processes_pan:false, is_tokenizer:false})", {"n": n})
    for caller in ("frontend", "checkoutservice"):
        c.execute("MATCH (a:System {name:$a}), (b:System {name:$b}) "
                  "CREATE (a)-[:CONNECTS_TO {segmentation:'restricted', from_json:$f}]->(b)",
                  {"a": caller, "b": GW, "f": json.dumps({caller: "restricted", GW: out_to_in})})
    c.execute("MATCH (a:System {name:'frontend'}), (b:System {name:'checkoutservice'}) CREATE (a)-[:SENDS {data:'PAN'}]->(b)")
    c.execute("MATCH (a:System {name:'checkoutservice'}), (b:System {name:'paymentservice'}) CREATE (a)-[:SENDS {data:'PAN'}]->(b)")
    c.execute("CREATE (:Baseline {name:'gke-blueprint', description:$d, source:'experiments/w3_gke/run.py', "
              "schema_version:1, restricted_hops:'in_scope'})",
              {"d": "Google PCI on GKE blueprint (PCI DSS 3.2.1), out-to-in " + out_to_in + " (reconstructed from public documentation)"})
    c.close()


def classes_python(path):
    c = relate.connect(path, read_only=True)
    try:
        return R.classes(R.Model.from_conn(c))
    finally:
        c.close()


def classes_relate(path):
    c, _ = store.open_baseline(path)
    try:
        m = R.Model.from_conn(c)
        b = R.scope_of(m, False, transit=reach.Provider(c, "baseline"))
        w = R.scope_of(m, True)
        return {n: (("CDE" if b[n].category == "CDE" else "OTHER") if n in b else ("UNRESOLVED" if n in w else "OUT"))
                for n in m.zone}
    finally:
        c.close()


def main():
    tmp = tempfile.mkdtemp(prefix="scopemoat-w3-")
    ok = True
    print("W3: Google PCI on GKE blueprint (PCI DSS 3.2.1). Labels: experiments/w3_gke/LABELS.md")
    print(f"{'variant':32} {'Google in scope (3)':22} {'out of scope by placement (7)':32} {'gateway (unscored)':18} match")
    for name, oti in VARIANTS:
        path = os.path.join(tmp, name + ".rl")
        build(path, oti)
        cp, cr = classes_python(path), classes_relate(path)
        exp = L["expected"][name]
        ins = sorted({cp[n] for n in IN})
        outs = sorted({cp[n] for n in OUT})
        match = ins == [exp["in_scope"]] and outs == [exp["out_of_scope"]] and cp == cr
        ok = ok and match
        print(f"{name:32} {'/'.join(ins):22} {'/'.join(outs):32} {cp[GW]:18} {'yes' if match else 'NO'}")
        if cp != cr:
            print("  Python and Relate providers disagree:", {n: (cp[n], cr[n]) for n in cp if cp[n] != cr[n]})
    print("Result:", "PASS, every label matches and the Relate provider agrees" if ok else "FAIL")
    print("Scope model on a small public reference architecture; not a QSA assessment.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
