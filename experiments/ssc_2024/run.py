"""PCI SSC 2024 modern-architectures examples classified with ScopeMoat's unchanged rules (labels.json).

One throwaway Relate store per example. Classifies every system with the Python rules and with the gate's Relate
provider and compares both with the SSC-derived labels, which were committed before this was run. Judgment-call
systems are reported, not scored. Exit 0 when every scored label matches and both providers agree.

Usage: python -m experiments.ssc_2024.run
"""
import json, os, sys, tempfile
import relate
from experiments.ssc_examples.run import link, classes_python, classes_relate

HERE = os.path.dirname(os.path.abspath(__file__))
L = json.load(open(os.path.join(HERE, "labels.json"), encoding="utf-8"))


def systems(c, spec):
    for n, (zone, pan, stores) in spec.items():
        c.execute("CREATE (:System {name:$n, zone:$z, role:$n, stores_pan:$s, processes_pan:$p, is_tokenizer:false})",
                  {"n": n, "z": zone, "p": pan, "s": stores})


def baseline(c, name):
    c.execute("CREATE (:Baseline {name:$n, description:$n, source:'experiments/ssc_2024/run.py', schema_version:1, "
              "restricted_hops:'in_scope'})", {"n": "ssc-2024 " + name})


def e1(c):
    systems(c, {"cde-app": ("cde", True, False), "proxy": ("boundary", False, False), "non-cde-app": ("corp", False, False)})
    link(c, "proxy", "cde-app", "restricted", "restricted", "restricted", {"proxy": {"status": "none"}})
    link(c, "non-cde-app", "proxy", "restricted", "restricted", "validated")


def e2(c):
    systems(c, {"cde-app": ("pci-vpc", True, False), "pci-shared": ("pci-shared-vpc", False, False),
                "managed-proxy": ("descoping-vpc", False, False), "descoped-app": ("descoped-vpc", False, False)})
    link(c, "pci-shared", "cde-app", "restricted", "restricted", "restricted")
    link(c, "managed-proxy", "cde-app", "restricted", "restricted", "restricted", {"managed-proxy": {"status": "none"}})
    link(c, "descoped-app", "managed-proxy", "restricted", "restricted", "validated")
    link(c, "descoped-app", "pci-shared", "validated", "validated", "validated")


def e3(c):
    systems(c, {"cde-app": ("cde", True, False), "function": ("serverless", False, False)})
    link(c, "function", "cde-app", "restricted", "restricted", "restricted")


def e4(c):
    systems(c, {"writer-app": ("pci-vpc", True, False), "bucket": ("managed-storage", False, True),
                "reader-app": ("analytics-vpc", False, False)})
    link(c, "writer-app", "bucket", "restricted", "restricted", "validated")
    c.execute("MATCH (a:System {name:'writer-app'}), (b:System {name:'bucket'}) CREATE (a)-[:SENDS {data:'PAN'}]->(b)")
    link(c, "reader-app", "bucket", "restricted", "restricted", "validated", {"bucket": {"status": "none"}})


def e5(c):
    systems(c, {"pci-workload": ("pci-namespace", True, False), "prod-uptime": ("prod-uptime-namespace", False, False)})
    link(c, "prod-uptime", "pci-workload", "restricted", "restricted", "validated")


def e6(c):
    systems(c, {"cde-app": ("cde", True, False), "pipeline": ("cicd", False, False), "code-repo": ("scm", False, False)})
    link(c, "pipeline", "cde-app", "restricted", "restricted", "validated")
    link(c, "code-repo", "pipeline", "restricted", "restricted", "validated")


BUILD = {"E1_proxy": e1, "E2_managed_proxy": e2, "E3_serverless": e3, "E4_intermediate_service": e4,
         "E5_mesh_authz": e5, "E6_cicd": e6}


def main():
    tmp = tempfile.mkdtemp(prefix="scopemoat-ssc2024-")
    ok, total, hits = True, 0, 0
    print("PCI SSC 2024 modern network architectures examples. Labels: experiments/ssc_2024/labels.json")
    for name, ex in L["examples"].items():
        path = os.path.join(tmp, name + ".rl")
        c = relate.connect(path)
        BUILD[name](c)
        baseline(c, name)
        c.close()
        cp, cr = classes_python(path), classes_relate(path)
        print(f"\n{name} (SSC {ex['section']}, p. {ex['pages']})")
        for n, lab in ex["labels"].items():
            m = cp.get(n) == lab
            total += 1; hits += m
            print(f"  {n:14} SSC {lab:6} Python {cp.get(n, '?'):10} Relate {cr.get(n, '?'):10} {'match' if m else 'MISMATCH'}")
        for n, why in ex.get("unscored", {}).items():
            print(f"  {n:14} judgment call, not scored: Python {cp.get(n, '?')}, Relate {cr.get(n, '?')}")
        agree = cp == cr
        print(f"  Python and Relate provider agree: {'yes' if agree else 'NO'}")
        ok = ok and agree
    ok = ok and hits == total
    print(f"\nResult: {hits}/{total} SSC-derived labels matched; {'PASS' if ok else 'FAIL'}")
    print("Scope model on the PCI SSC's illustrative examples; not a QSA assessment.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
