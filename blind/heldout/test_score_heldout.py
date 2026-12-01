"""Offline tests for score_heldout.py. They use tuned cases (blind/cases C14, C17) under made-up ids and made-up
answer rows in a temporary folder. They never read blind/heldout/cases or expected_heldout.csv, so running them
does not score the held-out set.

    .\\.venv\\Scripts\\python.exe blind\\heldout\\test_score_heldout.py
"""
import csv
import io
import contextlib
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import score_heldout as S  # noqa: E402

HEADER = ["case", "baseline", "verdict", "enters_cde", "enters_other", "moves_to_cde", "review",
          "reductions_pending", "confidence", "notes", "before_system", "before_floor", "before_worst"]
results = []


def _snapshot(folder):
    """Every file under folder with its sha256 (None if the folder does not exist)."""
    import hashlib
    if not os.path.isdir(folder):
        return None
    snap = {}
    for dp, _, fns in os.walk(folder):
        for fn in fns:
            fp = os.path.join(dp, fn)
            snap[os.path.relpath(fp, folder)] = hashlib.sha256(open(fp, "rb").read()).hexdigest()
    return snap


# H-7 originally asserted that blind/heldout/results did not exist. The first score was committed there at 78e9dda,
# so the folder now exists by design; the check is that these tests leave it exactly as they found it.
RESULTS_BEFORE = _snapshot(os.path.join(HERE, "results"))


def check(name, ok, evidence=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} {name}\n       {evidence}")


def setup():
    d = tempfile.mkdtemp(prefix="heldout-test-")
    os.makedirs(os.path.join(d, "cases"))
    os.makedirs(os.path.join(d, "fixtures"))
    for src, dst in (("C14", "X01"), ("C17", "X02")):
        c = json.load(open(os.path.join(ROOT, "blind", "cases", src + ".json")))
        json.dump(c, open(os.path.join(d, "cases", dst + ".json"), "w"))
    for b in ("B", "M"):
        shutil.copy(os.path.join(ROOT, "blind", "v4", "fixtures", b + ".json"), os.path.join(d, "fixtures"))
    return d


def write_rows(d, rows):
    with open(os.path.join(d, "answers.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, HEADER)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in HEADER})


def run(d, extra=(), out="out"):
    buf = io.StringIO()
    args = ["--cases", os.path.join(d, "cases"), "--fixtures", os.path.join(d, "fixtures"),
            "--expected", os.path.join(d, "answers.csv"), "--out", os.path.join(d, out),
            "--no-git-check", "--note-before", "none", *extra]
    try:
        with contextlib.redirect_stdout(buf):
            code = S.main(args)
    except Exception as e:  # a crash is a failed run, reported by the check that made it
        code = f"crash: {type(e).__name__}"
    res = None
    p = os.path.join(d, out, "results.json")
    if os.path.exists(p):
        res = json.load(open(p))
    return code, buf.getvalue(), res


def engine_rows(d):
    """Answer rows copied from the engine's own output (plumbing test: they must all match)."""
    sys.path.insert(0, os.path.join(ROOT, "blind", "v5"))
    import proto_v5
    proto_v5.install()
    import scopeguard.engine as E
    from scopeguard import cli
    rows = []
    for cid in ("X01", "X02"):
        c = json.load(open(os.path.join(d, "cases", cid + ".json")))
        conn, _ = cli.load_baseline(os.path.join(d, "fixtures", c["baseline"] + ".json"))
        try:
            r = E.evaluate(conn, c["ops"])
        finally:
            conn.close()
        j = lambda s: ";".join(sorted(s))
        rows.append({"case": cid, "baseline": c["baseline"],
                     "verdict": {"PASS": "PASS", "BLOCK": "BLOCK"}.get(r.verdict, "REVIEW"),
                     "enters_cde": j(n for n, f in r.entered_scope.items() if f.category == "CDE"),
                     "enters_other": j(n for n, f in r.entered_scope.items() if f.category == "other in scope"),
                     "moves_to_cde": j(r.moved_to_cde), "review": j(r.review),
                     "reductions_pending": j(getattr(r, "reductions", ()) or ()), "confidence": "high"})
    return rows


d = setup()
try:
    base = engine_rows(d)
    # 1. plumbing: rows equal to the engine's output score as full matches (review membership may differ when
    #    the report groups members; that is reported separately and not counted in the full match).
    write_rows(d, base)
    code, out, res = run(d, out="t1")
    full = [all(f["match"] for f in x["fields"] if f["field"] != "review membership") for x in res["cases"]]
    check("H-1 answers equal to the engine's output: every scored field matches; exit 0",
          code == 0 and all(full) and "Verdicts: 2/2 match." in out, out.strip().splitlines()[0])

    # 2. a wrong verdict and an extra system are each reported as DIFF, only on those fields
    rows = [dict(r) for r in base]
    rows[0]["verdict"] = "BLOCK" if rows[0]["verdict"] != "BLOCK" else "PASS"
    rows[0]["enters_other"] = ";".join(sorted(set(filter(None, rows[0]["enters_other"].split(";"))) | {"wiki"}))
    write_rows(d, rows)
    code, out, res = run(d, out="t2")
    diffs = [f["field"] for f in res["cases"][0]["fields"] if not f["match"] and f["field"] != "review membership"]
    check("H-2 a wrong verdict and an extra system are DIFF on exactly those two fields",
          sorted(diffs) == ["enters_other", "verdict"] and all(f["match"] for f in res["cases"][1]["fields"]
                                                               if f["field"] != "review membership"),
          f"DIFF fields {diffs}")

    # 3. fail-open is named: expected REVIEW where the engine says PASS
    rows = [dict(r) for r in base]
    pass_case = next((i for i, r in enumerate(rows) if r["verdict"] == "PASS"), None)
    if pass_case is None:
        check("H-3 fail-open detection (needs a PASS case among the probes)", False, "no PASS probe")
    else:
        rows[pass_case]["verdict"] = "REVIEW"
        write_rows(d, rows)
        code, out, res = run(d, out="t3")
        check("H-3 expected REVIEW where the engine PASSes is reported as fail-open, by case id",
              f"Fail-open (expected BLOCK or REVIEW, engine PASS): {rows[pass_case]['case']}." in out,
              [l for l in out.splitlines() if l.startswith("Fail-open")][0])

    # 4. before fields: M's documented before-state for orders-api is OTHER (best) / CDE (worst) (FORMAT.md);
    #    a wrong floor is DIFF
    rows = [dict(r) for r in base]
    x02 = next(r for r in rows if r["case"] == "X02")
    x02.update(before_system="orders-api", before_floor="OTHER", before_worst="CDE")
    write_rows(d, rows)
    code, out, res = run(d, out="t4")
    bf = [f for f in next(x for x in res["cases"] if x["case"] == "X02")["fields"] if f["field"].startswith("before_")]
    x02["before_floor"] = "CDE"
    write_rows(d, rows)
    code5, out5, res5 = run(d, out="t4b")
    bf5 = [f for f in next(x for x in res5["cases"] if x["case"] == "X02")["fields"] if f["field"].startswith("before_")]
    check("H-4 before fields: M orders-api OTHER/CDE matches; a wrong floor (CDE) is DIFF",
          [f["match"] for f in bf] == [True, True] and [f["match"] for f in bf5] == [False, True],
          f"{[(f['field'], f['engine']) for f in bf]}; wrong floor -> {[f['match'] for f in bf5]}")

    # 5. refusals: existing results folder; invalid verdict; unknown system; rows not one to one with cases
    write_rows(d, base)
    c_exist, o_exist, _ = run(d, out="t1")
    rows = [dict(r) for r in base]
    rows[0]["verdict"] = "REVIEW REQUIRED"
    write_rows(d, rows)
    c_bad, o_bad, r_bad = run(d, out="t5a")
    rows = [dict(r) for r in base]
    rows[0]["review"] = "not-a-system"
    write_rows(d, rows)
    c_unk, o_unk, r_unk = run(d, out="t5b")
    write_rows(d, base[:1])
    c_miss, o_miss, r_miss = run(d, out="t5c")
    check("H-5 refuses (exit 3, nothing written): results already exist; verdict 'REVIEW REQUIRED'; unknown "
          "system; answer rows not one to one with the cases",
          (c_exist, c_bad, c_unk, c_miss) == (3, 3, 3, 3) and "scored once" in o_exist
          and r_bad is None and r_unk is None and r_miss is None
          and not os.path.exists(os.path.join(d, "t5a")),
          f"exits {(c_exist, c_bad, c_unk, c_miss)}")

    # 6. inputs outside the repository's committed files are refused without --no-git-check
    write_rows(d, base)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        c_git = S.main(["--cases", os.path.join(d, "cases"), "--fixtures", os.path.join(d, "fixtures"),
                        "--expected", os.path.join(d, "answers.csv"), "--out", os.path.join(d, "t6")])
    check("H-6 uncommitted inputs are refused (exit 3) unless the test-only flag is given",
          c_git == 3 and "not committed" in buf.getvalue() and not os.path.exists(os.path.join(d, "t6")),
          f"exit {c_git}")

    # 7. the tests never touched the held-out set
    after = _snapshot(os.path.join(HERE, "results"))
    check("H-7 the held-out results folder is unchanged by these tests (absent stays absent; the committed first "
          "score stays byte-identical)", after == RESULTS_BEFORE,
          f"{len(after or {})} file(s) before and after" if after == RESULTS_BEFORE else "results folder changed")
finally:
    shutil.rmtree(d, ignore_errors=True)

print(f"\nHeld-out scorer tests: {sum(results)}/{len(results)} pass (tuned cases only; the held-out set is not read)")
sys.exit(0 if all(results) else 1)
