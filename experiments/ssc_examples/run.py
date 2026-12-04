"""PCI SSC worked examples (scoping guidance v1.1, Examples 1 and 2) classified with ScopeMoat's unchanged rules.

Labels come from the PCI SSC document (labels.json), written before this model was run. Data only; the engine
is unchanged. Builds throwaway Relate stores, classifies every system with the Python rules and with the gate's
Relate provider, and compares both with the labels. Exit 0 when every label matches and both providers agree.

Usage: python -m experiments.ssc_examples.run
"""
import json, os, sys, tempfile
import relate
from scopemoat import reach, rules_v5 as R, store

HERE = os.path.dirname(os.path.abspath(__file__))
L = json.load(open(os.path.join(HERE, "labels.json"), encoding="utf-8"))
VARIANTS = ("segmentation_verified", "verification_not_recorded")
SYSTEMS = {"cde-app": ("cde", True), "shared-svc": ("shared-services", False), "jump-box": ("shared-services", False),
           "admin-ws": ("corporate-lan", False), "corp-pc": ("corporate-lan", False)}


def link(c, a, b, seg, from_a, from_b, relay=None):
    c.execute("MATCH (x:System {name:$a}), (y:System {name:$b}) "
              "CREATE (x)-[:CONNECTS_TO {segmentation:$s, from_json:$f, relay_json:$r}]->(y)",
              {"a": a, "b": b, "s": seg, "f": json.dumps({a: from_a, b: from_b}), "r": json.dumps(relay) if relay else None})


def build(path, variant):
    c = relate.connect(path)
    for n, (z, pan) in SYSTEMS.items():
        c.execute("CREATE (:System {name:$n, zone:$z, role:$n, stores_pan:false, processes_pan:$p, is_tokenizer:false})",
                  {"n": n, "z": z, "p": pan})
    verified = variant == "segmentation_verified"
    # Forwarding is recorded on the egress link, keyed by the forwarding system (rules_v5: relay[(n, y)]).
    # Example 1: shared services connect to and serve the CDE. Whether they pass Corporate LAN traffic on to the
    # CDE is the segmentation control the SSC says must be tested and verified.
    link(c, "shared-svc", "cde-app", "restricted", "restricted", "restricted",
         {"shared-svc": {"status": "none"}} if verified else None)
    # Corporate LAN reaches shared services only on designated ports.
    link(c, "corp-pc", "shared-svc", "restricted", "restricted", "validated")
    # Corporate LAN traffic into the CDE is actively blocked.
    link(c, "corp-pc", "cde-app", "validated", "validated", "validated")
    # Example 2: the jump box exists to forward admin sessions to the CDE; DLP and monitoring block CDE-to-jump-box transfer.
    link(c, "jump-box", "cde-app", "restricted", "restricted", "validated", {"jump-box": {"status": "usable"}})
    # Admin workstation reaches the jump box only (MFA, designated personnel). Other Corporate LAN systems share its
    # network (same zone); that it does not relay their traffic to the jump box is the control the SSC says is verified.
    link(c, "admin-ws", "jump-box", "restricted", "restricted", "validated",
         {"admin-ws": {"status": "none"}} if verified else None)
    c.execute("CREATE (:Baseline {name:'ssc-examples', description:$d, source:'experiments/ssc_examples/run.py', "
              "schema_version:1, restricted_hops:'in_scope'})", {"d": "PCI SSC scoping guidance v1.1 Examples 1-2, " + variant})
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


def expected(variant):
    return {n: v.get("label") or v["label_by_variant"][variant] for n, v in L["labels"].items()}


def main():
    tmp = tempfile.mkdtemp(prefix="scopemoat-ssc-")
    ok, total, hits, looser = True, 0, 0, 0
    rank = {"OUT": 0, "UNRESOLVED": 1, "OTHER": 2, "CDE": 3}
    print("PCI SSC scoping guidance v1.1, Examples 1 and 2. Labels: experiments/ssc_examples/labels.json")
    for v in VARIANTS:
        path = os.path.join(tmp, v + ".rl")
        build(path, v)
        cp, cr, exp = classes_python(path), classes_relate(path), expected(v)
        print(f"\n{v}")
        for n in SYSTEMS:
            m = cp.get(n) == exp[n]
            total += 1; hits += m
            looser += rank.get(cp.get(n), -1) < rank[exp[n]]
            print(f"  {n:11} SSC {exp[n]:10} Python {cp.get(n, '?'):10} Relate {cr.get(n, '?'):10} {'match' if m else 'MISMATCH'}")
        agree = cp == cr
        print(f"  Python and Relate provider agree: {'yes' if agree else 'NO'}")
        ok = ok and agree
    ok = ok and hits == total
    print(f"\nResult: {hits}/{total} SSC labels matched; {'PASS' if ok else 'FAIL'}")
    print(f"Looser than the SSC: {looser}; stricter: {total - hits - looser}")
    print("Scope model on the PCI SSC's illustrative examples; not a QSA assessment.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
