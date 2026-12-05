"""Scorer test with hand-made fake engine output. Does not call or import the engine (checked at the end).

Usage (from the repository root): python provider_reference/tests/test_scorer.py
Writes only to a temporary directory; reads the frozen labels and the graphs' system names.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import run  # noqa: E402  provider_reference/run.py

# Publisher labels over the 25 modelable labels (A1-02 excluded), counted by hand from labels.json + addendum:
#   CDE   4: A1-01, A2-01, G1-01, G1-02
#   OTHER 7: A1-03, A1-04, A1-05, A1-06, A2-02, A3-01, G2-01
#   OUT  14: A1-07..A1-13 (7), A2-03, A3-05, G1-03..G1-06 (4), G2-02
N_CDE, N_OTHER, N_OUT = 4, 7, 14


def systems(name):
    with open(run.graph_path(name), encoding="utf-8") as f:
        return [s["name"] for s in json.load(f)["graph"]["systems"]]


def fake_raw(value_for, raw_dir):
    """value_for(graph, system) -> engine value. Writes one fake raw record per graph."""
    os.makedirs(raw_dir)
    for name in run.PRIMARY + [v for v, _ in run.VARIANTS]:
        ns = systems(name)
        cls = {n: value_for(name, n) for n in ns}
        best = {n: {"rule": "FAKE-" + v, "category": v, "path": [n], "segment": "", "reason": "fake " + v}
                for n, v in cls.items() if v in ("CDE", "OTHER")}
        worst = dict(best, **{n: {"rule": "FAKE-W", "category": "OTHER", "path": [n], "segment": "", "reason": "fake worst"}
                              for n, v in cls.items() if v == "UNRESOLVED"})
        rec = {"graph": name, "systems": ns, "classes_python": cls, "classes_relate": dict(cls), "providers_agree": True,
               "best": best, "worst": worst, "best_relate": best, "conflicts": [], "restricted_hops": "in_scope"}
        with open(os.path.join(raw_dir, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(rec, f)


def score_with(value_for, tag):
    tmp = tempfile.mkdtemp(prefix=f"provref-test-{tag}-")
    fake_raw(value_for, os.path.join(tmp, "raw"))
    return run.score(os.path.join(tmp, "raw"), os.path.join(tmp, "out"), echo=False)


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


def test_labels():
    print("\n== label set")
    labels = run.load_labels()
    ids = [l["id"] for l in labels]
    check(len(ids) == 26, "26 scored labels")
    check("A3-02" not in ids and "A3-03" not in ids and "A3-05" in ids, "A3-02/A3-03 withdrawn, A3-05 added")
    keys = [l["key"] for l in labels if l["id"] != "A1-02"]
    check((keys.count("CDE"), keys.count("OTHER"), keys.count("OUT")) == (N_CDE, N_OTHER, N_OUT),
          f"publisher labels over the 25: CDE {N_CDE}, OTHER {N_OTHER}, OUT {N_OUT}")


def test_all_out():
    print("\n== all OUT")
    out = score_with(lambda g, n: "OUT", "out")
    h = out["headline"]
    check(h["scored_labels"] == 26 and h["denominator"] == 25 and h["not_modelable"] == ["A1-02"],
          "26 scored, A1-02 not modelable, denominator 25")
    check((h["match"], h["stricter"], h["looser"], h["other"]) == (N_OUT, 0, N_CDE + N_OTHER, 0),
          f"match {N_OUT} (publisher OUT), looser {N_CDE + N_OTHER}, stricter 0, other 0")
    a102 = next(r for r in out["labels"] if r["id"] == "A1-02")
    check(a102["outcome"] == "not modelable" and a102["engine"] == "OUT", "A1-02 reported NOT MODELABLE with engine output shown")
    check(all(v == [] for v in out["variants"].values()), "variants identical to PRIMARY: no differing rows")


def test_all_cde():
    print("\n== all CDE")
    h = score_with(lambda g, n: "CDE", "cde")["headline"]
    check((h["match"], h["stricter"], h["looser"], h["other"]) == (N_CDE, N_OTHER + N_OUT, 0, 0),
          f"match {N_CDE} (publisher CDE), stricter {N_OTHER + N_OUT}, looser 0, other 0")


def test_unresolved_is_other():
    print("\n== all UNRESOLVED")
    out = score_with(lambda g, n: "UNRESOLVED", "unres")
    h = out["headline"]
    check((h["match"], h["stricter"], h["looser"], h["other"]) == (0, 0, 0, 25), "UNRESOLVED never mapped: other 25")
    r = next(r for r in out["labels"] if r["id"] == "A1-01")
    check(r["engine"] == "UNRESOLVED" and r["rules"].startswith("none (worst case"), "UNRESOLVED shows worst-case rule")
    check(r["basis"].startswith("ScopeMoat withheld OUT: in scope only if missing evidence is treated as open (fails closed)"),
          "UNRESOLVED basis uses the fixed sentence, unchanged")


def test_directions_and_projects():
    print("\n== stricter/looser per step, project rule")
    for eng, pub, want in [("OTHER", "OUT", "stricter"), ("CDE", "OUT", "stricter"), ("CDE", "OTHER", "stricter"),
                           ("OTHER", "CDE", "looser"), ("OUT", "CDE", "looser"), ("OUT", "OTHER", "looser"),
                           ("OUT", "OUT", "match"), ("UNRESOLVED", "OUT", "other"), ("ERROR", "CDE", "other"),
                           ("MISSING", "OTHER", "other")]:
        check(run.compare(eng, pub) == want, f"engine {eng} vs publisher {pub} -> {want}")
    pc = run.project_class
    check(pc(["a", "b"], {"a": "OUT", "b": "OTHER"}) == "OTHER", "project: OUT + OTHER -> OTHER")
    check(pc(["a", "b"], {"a": "CDE", "b": "UNRESOLVED"}) == "CDE", "project: CDE + UNRESOLVED -> CDE")
    check(pc(["a", "b"], {"a": "OUT", "b": "UNRESOLVED"}) == "UNRESOLVED", "project: OUT + UNRESOLVED -> UNRESOLVED (other)")
    check(pc(["a", "b"], {"a": "OUT"}) == "MISSING", "project: missing member -> MISSING (other)")
    check(pc(["a", "b"], {"a": "OUT", "b": "OUT"}) == "OUT", "project: all OUT -> OUT")

    # G2: one transaction-processing member OTHER -> G2-01 OTHER (match); ecommerce-db CDE -> G2-02 CDE (stricter)
    def mixed(g, n):
        return {"looker": "OTHER", "ecommerce-db": "CDE"}.get(n, "OUT") if g == "G2" else "OUT"
    rows = {r["id"]: r for r in score_with(mixed, "proj")["labels"]}
    check(rows["G2-01"]["engine"] == "OTHER" and rows["G2-01"]["outcome"] == "match", "G2-01 from members: OTHER, match")
    check(rows["G2-02"]["engine"] == "CDE" and rows["G2-02"]["outcome"] == "stricter", "G2-02 from members: CDE, stricter")


def test_variant_table_and_error():
    print("\n== variant differences, engine error record")

    def v(g, n):
        if g == "A3_r5_both" and n == "non-cde-resource-via-api-gateway":
            return "OTHER"
        return "OUT"
    out = score_with(v, "var")
    d = out["variants"]["A3_r5_both"]
    check(len(d) == 1 and d[0]["system"] == "non-cde-resource-via-api-gateway" and d[0]["label"] == "A3-05"
          and (d[0]["primary"], d[0]["variant"]) == ("OUT", "OTHER") and d[0]["outcome_variant"] == "stricter",
          "variant table lists only the differing system, with label and outcome change")
    check(all(out["variants"][k] == [] for k in out["variants"] if k != "A3_r5_both"), "other variants: no rows")
    check(out["headline"]["match"] == N_OUT, "variant does not change the PRIMARY headline")

    tmp = tempfile.mkdtemp(prefix="provref-test-err-")
    fake_raw(lambda g, n: "OUT", os.path.join(tmp, "raw"))
    with open(os.path.join(tmp, "raw", "A2.json"), "w", encoding="utf-8") as f:
        json.dump({"graph": "A2", "error": "ValueError: fake"}, f)
    rows = {r["id"]: r for r in run.score(os.path.join(tmp, "raw"), os.path.join(tmp, "out"), echo=False)["labels"]}
    check(all(rows[i]["engine"] == "ERROR" and rows[i]["outcome"] == "other" for i in ("A2-01", "A2-02", "A2-03")),
          "engine error on a graph -> ERROR, other, not matched")


def test_preflight_failure_stops_run():
    print("\n== preflight failure stops the run before results/raw exists")
    tmp = tempfile.mkdtemp(prefix="provref-test-pre-")
    saved = run.RESULTS, run.preflight, run.VENV_PYTHON
    called = []

    def boom():
        called.append(True)
        raise RuntimeError("fake preflight failure")
    try:
        run.RESULTS = os.path.join(tmp, "results")
        run.VENV_PYTHON = sys.executable  # so main() reaches preflight under any interpreter
        run.preflight = boom
        rc = run.main([])
    finally:
        run.RESULTS, run.preflight, run.VENV_PYTHON = saved
    check(called == [True], "main() called the (patched) preflight")
    check(rc != 0, f"main() returned non-zero ({rc})")
    check(not os.path.exists(os.path.join(tmp, "results", "raw")), "results/raw was not created")


if __name__ == "__main__":
    test_labels()
    test_all_out()
    test_all_cde()
    test_unresolved_is_other()
    test_directions_and_projects()
    test_variant_table_and_error()
    test_preflight_failure_stops_run()
    engine_loaded = sorted(m for m in sys.modules if m == "scopemoat" or m.startswith("scopemoat.") or m == "relate")
    check(engine_loaded == [], "engine never imported (no scopemoat or relate module loaded)")
    print("\nALL SCORER TESTS PASSED")
