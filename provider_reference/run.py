"""Provider reference architectures (AWS, Google Cloud) classified with ScopeMoat's unchanged rules.

Mirrors experiments/ssc_examples/run.py (origin/ssc-reference-examples): each graph is written to a throwaway
Relate store, every system is classified with the Python rules (rules_v5.classes) and with the gate's Relate
provider, and the Python classification is scored against the frozen publisher labels (labels.json minus the
addendum's withdrawn IDs plus its added IDs). Scoring rules: SCORING.md. Rule-to-SSC map: RULE_TO_SSC.md.

Two phases, in this order:
  1. engine: every graph (5 PRIMARY, then the 5 variants in VARIANTS.md order) is classified and its raw engine
     output is written to results/raw/<graph>.json. If the engine errors on a graph, the error is written to
     results/raw/<graph>.json and the run stops: nothing is scored, nothing is fixed.
  2. score: reads only results/raw/ and writes results/scored.json and results/tables.md.

The engine (scopemoat/) and the graphs are not changed. The engine is imported only in phase 1, so the scorer
can be tested without it (tests/test_scorer.py).

Usage (from the repository root):
  python provider_reference/run.py                         engine + scoring; run once (refuses if results/raw exists)
  python provider_reference/run.py --score-only RAW OUT    scoring only, no engine
  python provider_reference/run.py --preflight             print the preflight only (freeze hashes, versions, toy
                                                           engine check on a non-provider toy graph); writes nothing
                                                           in the repository, classifies no provider graph
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GRAPHS = os.path.join(HERE, "graphs")
RESULTS = os.path.join(HERE, "results")

PRIMARY = ["A1", "A2", "A3", "G1", "G2"]
VARIANTS = [("A3_r5_gw_noncde", "A3"), ("A3_r5_cde_gw", "A3"), ("A3_r5_both", "A3"),  # VARIANTS.md table order
            ("A1_gval_restricted", "A1"), ("G1_gval_restricted", "G1")]

UNRESOLVED_TEXT = "ScopeMoat withheld OUT: in scope only if missing evidence is treated as open (fails closed)"
MAPPED = ("CDE", "OTHER", "OUT")  # engine values that map to a publisher label (same mapping as the SSC runs)
RANK = {"OUT": 0, "OTHER": 1, "CDE": 2}
NOT_MODELABLE = {"A1-02": "labels.json note: score 'not modelable' if no admin-plane edge type; "
                          "GAPS.md A1-NE1 confirms none exists"}

# Label ID -> graph node (SCORING.md table 1). A tuple (project, members) is scored from its members (project_class).
NODE = {
    "A1-01": "PCI-Workload-Prod-Account", "A1-02": "Management-Account", "A1-03": "Security-Tooling-Prod-Account",
    "A1-04": "Log-Archive-Prod-Account", "A1-05": "Shared-Services-Prod-Account", "A1-06": "Network-Prod-Account",
    "A1-07": "Non-PCI-Workload-Prod-Account", "A1-08": "PCI-Workload-Test-Account",
    "A1-09": "Non-PCI-Workload-Test-Account", "A1-10": "Security-Tooling-Test-Account",
    "A1-11": "Shared-Services-Test-Account", "A1-12": "Network-Test-Account", "A1-13": "Other-Accounts",
    "A2-01": "cde-account", "A2-02": "connected-account", "A2-03": "out-of-scope-account",
    "A3-01": "api-gateway", "A3-05": "non-cde-resource-via-api-gateway",
    "G1-01": "checkout-app", "G1-02": "tokenization-service", "G1-03": "main-web-app", "G1-04": "cart-db",
    "G1-05": "session-store", "G1-06": "main-app-db",
    "G2-01": ("transaction-processing-project",
              ["pubsub", "dataflow", "fulfillment-service", "inventory-db", "transaction-db", "looker"]),
    "G2-02": ("webapp-project", ["ecommerce-webapp", "ecommerce-db"]),
}


# ---------------------------------------------------------------- labels -----------------------------------
def load_labels():
    """The 26 scored labels: labels.json minus addendum 'withdrawn' plus addendum 'added'. Checked against NODE
    and against G2.json's group membership, so a drift in either stops the run instead of mis-scoring it."""
    lab = json.load(open(os.path.join(HERE, "labels.json"), encoding="utf-8"))
    add = json.load(open(os.path.join(HERE, "labels_addendum.json"), encoding="utf-8"))
    withdrawn = {w["id"] for w in add["withdrawn"]}
    labels = [l for l in lab["labels"] if l["id"] not in withdrawn] + list(add["added"])
    ids = [l["id"] for l in labels]
    if len(ids) != len(set(ids)) or len(ids) != add["scored_total"] or len(ids) != 26:
        raise ValueError(f"scored label set is {len(ids)} labels, expected 26: {ids}")
    if set(ids) != set(NODE):
        raise ValueError(f"label IDs and the ID -> node table differ: {sorted(set(ids) ^ set(NODE))}")
    g2 = json.load(open(os.path.join(GRAPHS, "G2.json"), encoding="utf-8"))["groups_for_reporting_only"]
    for l in labels:
        node = NODE[l["id"]]
        name = node[0] if isinstance(node, tuple) else node
        if l["system"] != name:
            raise ValueError(f"{l['id']}: label system {l['system']!r} but the table maps it to {name!r}")
        if isinstance(node, tuple) and sorted(g2[name]) != sorted(node[1]):
            raise ValueError(f"{l['id']}: G2.json group {name} is {g2[name]}, the table says {node[1]}")
    return labels


# ---------------------------------------------------------------- phase 1: engine --------------------------
def _sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _finding(f):
    return {"rule": f.rule, "category": f.category, "path": list(f.path), "segment": f.segment, "reason": f.reason()}


def engine_raw(name, path):
    """Classify one graph exactly as the SSC runs did: Python rules (classes_python) and the gate's Relate
    provider (classes_relate), both from a throwaway Relate store. Returns the raw record."""
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import relate
    from scopemoat import reach, rules_v5 as R, store

    tmp = tempfile.mkdtemp(prefix="scopemoat-provref-")
    rl = os.path.join(tmp, name + ".rl")
    R.build_store_from_spec(path, rl)
    c = relate.connect(rl, read_only=True)  # = ssc_examples.run.classes_python
    try:
        m = R.Model.from_conn(c)
        best, worst = R.scope_of(m, False), R.scope_of(m, True)
        cp = R.classes(m)
        conflicts, policy, systems = m.conflicts_now(), m.policy, sorted(m.zone)
    finally:
        c.close()
    w, info = store.open_baseline(rl)  # = ssc_examples.run.classes_relate
    try:
        m2 = R.Model.from_conn(w)
        b2 = R.scope_of(m2, False, transit=reach.Provider(w, "baseline"))
        w2 = R.scope_of(m2, True)
        cr = {n: (("CDE" if b2[n].category == "CDE" else "OTHER") if n in b2 else ("UNRESOLVED" if n in w2 else "OUT"))
              for n in m2.zone}
    finally:
        w.close()
    return {"systems": systems, "classes_python": cp, "classes_relate": cr, "providers_agree": cp == cr,
            "best": {n: _finding(f) for n, f in sorted(best.items())},
            "worst": {n: _finding(f) for n, f in sorted(worst.items())},
            "best_relate": {n: _finding(f) for n, f in sorted(b2.items())},
            "conflicts": conflicts, "restricted_hops": policy, "store_sha256": info["sha256"], "store_path": rl}


def graph_path(name):
    return os.path.join(GRAPHS, name + ".json") if name in PRIMARY else os.path.join(GRAPHS, "variants", name + ".json")


def versions():
    """Python version, relate package version and `relate --version` CLI output (or "not on PATH").
    Imports the relate package to read its version; runs no scope computation."""
    import importlib.metadata
    import shutil
    import relate
    pkg = getattr(relate, "__version__", None)
    if pkg is None:
        try:
            pkg = importlib.metadata.version("relate")
        except importlib.metadata.PackageNotFoundError:
            pkg = "unknown"
    exe = shutil.which("relate")
    if exe is None:
        cli = "not on PATH"
    else:
        try:
            p = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30)
            cli = (p.stdout + p.stderr).strip() or f"(no output, exit {p.returncode})"
        except (OSError, subprocess.TimeoutExpired) as e:
            cli = f"{exe}: {type(e).__name__}: {e}"
    return {"python": sys.version, "relate_package": pkg, "relate_cli": cli}


VENV_PYTHON = os.path.join(ROOT, ".venv", "Scripts", "python.exe")  # the interpreter the commit gate and SSC runs used


def pip_freeze():
    """`<this interpreter> -m pip freeze`, kept as a string in memory."""
    try:
        p = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True, timeout=120)
        return p.stdout if p.returncode == 0 else f"pip freeze failed, exit {p.returncode}: {p.stderr.strip()}"
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"pip freeze failed: {type(e).__name__}: {e}"


FROZEN_TAG = "provider-ref-frozen-2026-12-04"

TOY_SPEC = {  # not based on any provider graph: one card-data system, one other system, one 'missing' link
    "description": "preflight toy graph (not a provider case; result discarded)",
    "graph": {"systems": [{"name": "toy-chd", "zone": "toy-zone-a", "stores_pan": True, "processes_pan": False},
                          {"name": "toy-other", "zone": "toy-zone-b", "stores_pan": False, "processes_pan": False}],
              "links": [{"a": "toy-chd", "b": "toy-other", "segmentation": "missing"}],
              "flows": [], "secures": []}}


def frozen_graph_hashes():
    """sha256 of each of the 10 graph files at FROZEN_TAG (git show <tag>:<path>, hashed in memory) and in the
    working tree. Raises if any differs."""
    out, bad = {}, []
    for n in PRIMARY + [v for v, _ in VARIANTS]:
        rel = os.path.relpath(graph_path(n), ROOT).replace("\\", "/")
        p = subprocess.run(["git", "show", f"{FROZEN_TAG}:{rel}"], cwd=ROOT, capture_output=True)
        if p.returncode != 0:
            raise RuntimeError(f"git show {FROZEN_TAG}:{rel} failed: {p.stderr.decode(errors='replace').strip()}")
        frozen, live = hashlib.sha256(p.stdout).hexdigest(), _sha256(graph_path(n))
        out[n] = live
        if frozen != live:
            bad.append(f"{rel}: working tree {live}, {FROZEN_TAG} {frozen}")
    if bad:
        raise RuntimeError("graph files differ from the freeze; not running: " + "; ".join(bad))
    return out


def toy_engine_check():
    """Call engine_raw exactly as the run does, on TOY_SPEC in a temp folder. Checks both nodes come back in
    classes_python and classes_relate, then discards the result and deletes the temp folders. Raises on failure."""
    import shutil
    tmp = tempfile.mkdtemp(prefix="scopemoat-provref-toy-")
    store_dir = None
    try:
        path = os.path.join(tmp, "_toy.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(TOY_SPEC, f)
        rec = engine_raw("_toy", path)
        store_dir = os.path.dirname(rec["store_path"])
        for key in ("classes_python", "classes_relate"):
            got = rec.get(key, {})
            for n in ("toy-chd", "toy-other"):
                if got.get(n) not in ("CDE", "OTHER", "OUT", "UNRESOLVED"):
                    raise RuntimeError(f"toy engine check: {key} has {got.get(n)!r} for {n}")
        del rec
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if store_dir:
            shutil.rmtree(store_dir, ignore_errors=True)
    return "ok"


def preflight():
    """What the run will use, taken before results/raw is created and printable alone. Raises if the graphs differ
    from the freeze or the toy engine check fails. The pip freeze output is kept in memory here and written to
    results/raw/ENVIRONMENT.txt when the run starts."""
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        head = None
    return {"git_head": head, "executable": sys.executable, **versions(), "pip_freeze": pip_freeze(),
            **{f"{m}_sha256": _sha256(os.path.join(ROOT, "scopemoat", m + ".py"))
               for m in ("engine", "rules_v5", "reach", "store")},
            "graphs": frozen_graph_hashes(), "graphs_match_freeze": FROZEN_TAG,
            "scored_labels": len(load_labels()), "toy_engine_check": toy_engine_check()}


def run_engine(raw_dir, pre):
    """Phase 1. Returns True if every graph classified, False if the engine errored (record written, run stopped)."""
    engine = {"environment": "results/raw/ENVIRONMENT.txt (sys.executable, versions, pip freeze)",
              **{k: v for k, v in pre.items() if k not in ("graphs", "graphs_match_freeze", "scored_labels", "pip_freeze",
                                                      "executable", "toy_engine_check")}}
    for name in PRIMARY + [v for v, _ in VARIANTS]:
        path = graph_path(name)
        rec = {"graph": os.path.relpath(path, ROOT).replace("\\", "/"), "graph_sha256": _sha256(path),
               "kind": "primary" if name in PRIMARY else "variant",
               "primary": name if name in PRIMARY else dict(VARIANTS)[name], "engine": engine}
        try:
            rec.update(engine_raw(name, path))
        except Exception as e:
            rec["error"] = f"{type(e).__name__}: {e}"
            rec["traceback"] = traceback.format_exc()
        with open(os.path.join(raw_dir, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(rec, f, indent=1, sort_keys=True)
        if "error" in rec:
            print(f"ENGINE ERROR on {rec['graph']}: {rec['error']}\nRaw record: {os.path.join(raw_dir, name + '.json')}"
                  "\nStopped. Nothing scored. The graph and the engine were not changed.")
            return False
        print(f"raw written: {name} (Python and Relate provider agree: {'yes' if rec['providers_agree'] else 'NO'})")
    return True


# ---------------------------------------------------------------- phase 2: score ---------------------------
def project_class(members, classes):
    """Declared in SCORING.md before the run: project = most in-scope member result. CDE if any member is CDE,
    else OTHER if any is OTHER; else, if any member returned a value that is not CDE/OTHER/OUT (UNRESOLVED,
    missing node, error), that value (not mapped, not matched); else OUT."""
    vals = [classes.get(m, "MISSING") for m in members]
    for v in ("CDE", "OTHER"):
        if v in vals:
            return v
    other = sorted({v for v in vals if v not in MAPPED})
    return "/".join(other) if other else "OUT"


def compare(engine, publisher):
    """match / stricter / looser for a mapped engine value; 'other' for any other engine value."""
    if engine not in MAPPED:
        return "other"
    if engine == publisher:
        return "match"
    return "stricter" if RANK[engine] > RANK[publisher] else "looser"


def _rule_and_basis(raw, n):
    if "error" in raw:
        return "none", f"engine error: {raw['error']}"
    if n not in raw.get("systems", raw["classes_python"]):
        return "none", "node not in the engine output"
    if n in raw["best"]:
        f = raw["best"][n]
        return f["rule"], f["reason"]
    if n in raw["worst"]:
        f = raw["worst"][n]
        return f"none (worst case: {f['rule']})", f"{UNRESOLVED_TEXT}. Worst-case basis: {f['reason']}"
    return "none", "in neither best- nor worst-case scope: no rule fired"


def _klass(raw, n, key="classes_python"):
    if "error" in raw:
        return "ERROR"
    return raw[key].get(n, "MISSING")


def label_row(l, raw):
    node = NODE[l["id"]]
    if isinstance(node, tuple):
        members = node[1]
        cls = {n: _klass(raw, n) for n in members}
        eng = project_class(members, cls)
        rel = project_class(members, {n: _klass(raw, n, "classes_relate") for n in members})
        parts = []
        for n in members:
            r, b = _rule_and_basis(raw, n)
            parts.append(f"{n}: {cls[n]} ({r}; {b})")
        rule = "; ".join(sorted({_rule_and_basis(raw, n)[0] for n in members}))
        basis = "project = most in-scope member result. " + " | ".join(parts)
    else:
        eng, rel = _klass(raw, node), _klass(raw, node, "classes_relate")
        rule, basis = _rule_and_basis(raw, node)
    outcome = "not modelable" if l["id"] in NOT_MODELABLE else compare(eng, l["key"])
    return {"id": l["id"], "case": l["case"], "system": l["system"], "publisher": l["key"], "engine": eng,
            "relate_provider": rel, "providers_agree": eng == rel, "outcome": outcome, "rules": rule, "basis": basis,
            **({"not_modelable": NOT_MODELABLE[l["id"]]} if l["id"] in NOT_MODELABLE else {})}


def variant_rows(var_raw, prim_raw, labels):
    """Systems (and project labels) whose engine label in the variant differs from PRIMARY."""
    by_node = {}
    for l in labels:
        node = NODE[l["id"]]
        if isinstance(node, tuple):
            pe, ve = (project_class(node[1], {n: _klass(r, n) for n in node[1]}) for r in (prim_raw, var_raw))
            if pe != ve:
                yield {"system": node[0], "label": l["id"], "publisher": l["key"], "primary": pe, "variant": ve,
                       "variant_rule": "project rule", "outcome_primary": compare(pe, l["key"]),
                       "outcome_variant": compare(ve, l["key"])}
        else:
            by_node[node] = l
    names = sorted(set(var_raw.get("classes_python", {})) | set(prim_raw.get("classes_python", {})))
    for n in names:
        pe, ve = _klass(prim_raw, n), _klass(var_raw, n)
        if pe == ve:
            continue
        l = by_node.get(n)
        nm = l is not None and l["id"] in NOT_MODELABLE
        yield {"system": n, "label": l["id"] if l else "(unscored)", "publisher": l["key"] if l else "",
               "primary": pe, "variant": ve, "variant_rule": _rule_and_basis(var_raw, n)[0],
               "outcome_primary": ("not modelable" if nm else compare(pe, l["key"])) if l else "",
               "outcome_variant": ("not modelable" if nm else compare(ve, l["key"])) if l else ""}


def _md(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def score(raw_dir, out_dir, echo=True):
    labels = load_labels()
    raw = {}
    for name in PRIMARY + [v for v, _ in VARIANTS]:
        with open(os.path.join(raw_dir, name + ".json"), encoding="utf-8") as f:
            raw[name] = json.load(f)
    rows = [label_row(l, raw[l["case"]]) for l in labels]
    scored = [r for r in rows if r["outcome"] != "not modelable"]
    counts = {k: sum(r["outcome"] == k for r in scored) for k in ("match", "stricter", "looser", "other")}
    head = {"scored_labels": len(rows), "not_modelable": [r["id"] for r in rows if r["outcome"] == "not modelable"],
            "denominator": len(scored), **counts}
    variants = {v: list(variant_rows(raw[v], raw[p], [l for l in labels if l["case"] == p])) for v, p in VARIANTS}
    disagree = {name: sorted(n for n in r.get("classes_python", {}) if r["classes_python"][n] != r["classes_relate"].get(n))
                for name, r in raw.items() if "error" not in r}
    unscored = {}
    labelled = {(NODE[l["id"]] if not isinstance(NODE[l["id"]], tuple) else None) for l in labels}
    members = {n for node in NODE.values() if isinstance(node, tuple) for n in node[1]}
    for name in PRIMARY:
        r = raw[name]
        for n in sorted(r.get("classes_python", {})):
            if n not in labelled and n not in members:
                unscored[n] = {"case": name, "engine": r["classes_python"][n], "rule": _rule_and_basis(r, n)[0]}
    out = {"headline": head, "labels": rows, "variants": variants, "provider_disagreements": disagree,
           "unscored_nodes": unscored, "raw_dir": raw_dir}
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "scored.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)

    md = ["# Provider reference: scored tables (generated by provider_reference/run.py)", "",
          f"Scored labels: {head['scored_labels']}; not modelable: {', '.join(head['not_modelable'])}; "
          f"denominator: {head['denominator']}.", "",
          f"Matched {head['match']}; stricter {head['stricter']}; looser {head['looser']}; other result {head['other']}.", "",
          "## PRIMARY, per label", "",
          "| Label | System | Publisher | Engine | Relate provider | Outcome | Rule(s) | Engine basis |",
          "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['id']} | {_md(r['system'])} | {r['publisher']} | {_md(r['engine'])} | {_md(r['relate_provider'])} | "
                  f"{r['outcome']} | {_md(r['rules'])} | {_md(r['basis'])} |")
    for v, p in VARIANTS:
        md += ["", f"## Variant {v} (primary {p}): systems whose engine label differs from PRIMARY", ""]
        if not variants[v]:
            md.append("No system's engine label differs from PRIMARY.")
            continue
        md += ["| System | Label | Publisher | PRIMARY engine | Variant engine | Variant rule | Outcome PRIMARY -> variant |",
               "|---|---|---|---|---|---|---|"]
        for d in variants[v]:
            md.append(f"| {_md(d['system'])} | {d['label']} | {d['publisher']} | {_md(d['primary'])} | {_md(d['variant'])} | "
                      f"{_md(d['variant_rule'])} | {d['outcome_primary']} -> {d['outcome_variant']} |")
    md += ["", "## Python rules vs Relate provider", ""]
    for name, ns in disagree.items():
        md.append(f"- {name}: {'agree on every system' if not ns else 'DISAGREE on ' + ', '.join(ns)}")
    md += ["", "## Unscored structure nodes (PRIMARY; reported, not scored)", "", "| Case | Node | Engine | Rule |", "|---|---|---|---|"]
    for n, u in unscored.items():
        md.append(f"| {u['case']} | {_md(n)} | {u['engine']} | {_md(u['rule'])} |")
    with open(os.path.join(out_dir, "tables.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    if echo:
        print("\n".join(md))
    return out


def main(argv):
    if len(argv) == 3 and argv[0] == "--score-only":
        score(argv[1], argv[2])
        return 0
    if argv == ["--preflight"]:
        print(json.dumps(preflight(), indent=1))
        return 0
    if argv:
        print(__doc__)
        return 3
    raw_dir = os.path.join(RESULTS, "raw")
    if os.path.exists(raw_dir):
        print(f"{raw_dir} already exists: this run happens once. Not re-running.")
        return 3
    if os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(VENV_PYTHON):
        print(f"run with the repository's .venv interpreter ({VENV_PYTHON}), not {sys.executable}. Not running.")
        return 3
    try:  # graphs vs freeze, toy engine check, label set: any failure stops here, before results/raw exists
        pre = preflight()
    except Exception as e:
        print(f"PREFLIGHT FAILED: {type(e).__name__}: {e}\nNot running. results/raw was not created.")
        return 3
    print("preflight:\n" + json.dumps({k: v for k, v in pre.items() if k != "pip_freeze"}, indent=1))
    os.makedirs(raw_dir)
    with open(os.path.join(raw_dir, "ENVIRONMENT.txt"), "w", encoding="utf-8") as f:  # before the first graph
        f.write(f"sys.executable: {pre['executable']}\npython: {pre['python']}\nrelate package: {pre['relate_package']}\n"
                f"relate --version: {pre['relate_cli']}\ngit HEAD: {pre['git_head']}\n\n"
                f"{pre['executable']} -m pip freeze:\n{pre['pip_freeze']}")
    with open(os.path.join(raw_dir, "_preflight.json"), "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in pre.items() if k != "pip_freeze"}, f, indent=1, sort_keys=True)
    if not run_engine(raw_dir, pre):
        return 3
    score(raw_dir, RESULTS)
    print("\nScope model on published provider reference architectures; not a QSA assessment.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
