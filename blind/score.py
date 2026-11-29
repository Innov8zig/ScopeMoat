"""Score the engine against Daniel's frozen blind-review expectations.

Run from the repository root, after the expectations are committed:
    python blind/score.py

Reads blind/expected_baseline.csv and blind/expected_changes.csv, runs the
engine on the same baselines and cases, and writes blind/results.md and
blind/results.csv. It never edits the expectation files.

Baselines:
  S  fixtures/t1_segmented.json   (JSON fixture, loaded in memory)
  M  fixtures/t1_missing.json     (JSON fixture, loaded in memory)
  B  graph/brightline.rl          (committed Relate store, opened read-only)

Engine classification of a baseline system:
  CDE / OTHER  in scope in the best case (missing evidence treated as validated)
  UNRESOLVED   in scope only in the worst case (missing evidence treated as open)
  OUT          in scope in neither
"""
import csv
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scopeguard import cli  # noqa: E402
from scopeguard.engine import COVERAGE, _apply, _normalize, compute_scope, evaluate  # noqa: E402

BLIND = os.path.join(ROOT, "blind")
OUT = os.environ.get("SCORE_OUT", BLIND)  # results directory; the prototype runner writes elsewhere
BASELINES = {
    "S": os.path.join(ROOT, "fixtures", "t1_segmented.json"),
    "M": os.path.join(ROOT, "fixtures", "t1_missing.json"),
    "B": os.path.join(ROOT, "graph", "brightline.rl"),
}
FIELDS = ("enters_cde", "enters_other", "moves_to_cde", "review", "reductions_pending")


def classify(conn):
    best = compute_scope(conn)
    worst = compute_scope(conn, missing_is_open=True)
    names = [r["n"] for r in conn.execute("MATCH (s:System) RETURN s.name AS n ORDER BY n")]
    out = {}
    for n in names:
        if n in best:
            out[n] = ("CDE" if best[n].category == "CDE" else "OTHER", best[n].rule, best[n].reason())
        elif n in worst:
            out[n] = ("UNRESOLVED", worst[n].rule, worst[n].reason())
        else:
            out[n] = ("OUT", "", "")
    return out


def engine_after(path, base):
    """Engine classification of every system after the change (applied in a rolled-back transaction)."""
    change, _ = cli.load_change(path)
    conn, _ = cli.load_baseline(BASELINES[base])
    try:
        ops, problems, _ = _normalize(change["ops"])
        if problems:
            return None
        conn.autocommit = False
        try:
            for op in ops:
                _apply(conn, op)
            return {n: v[0] for n, v in classify(conn).items()}
        finally:
            conn.rollback()
            conn.autocommit = True
    finally:
        conn.close()


def expected_after(before, row):
    """Daniel's after-state: his before-state with his recorded deltas applied.
    Reductions pending validation keep the accepted classification (C7d)."""
    after = dict(before)
    for n in names(row["enters_cde"]) | names(row["moves_to_cde"]):
        after[n] = "CDE"
    for n in names(row["enters_other"]):
        after[n] = "OTHER"
    for n in names(row["review"]):
        if after.get(n) in (None, "OUT"):
            after[n] = "UNRESOLVED"
    return after


def names(s):
    return frozenset(x.strip() for x in (s or "").split(";") if x.strip())


def fmt(s):
    return "; ".join(sorted(s)) if s else "(none)"


def engine_case(path, base):
    change, _ = cli.load_change(path)
    conn, _ = cli.load_baseline(BASELINES[base])
    try:
        r = evaluate(conn, change["ops"])
    finally:
        conn.close()
    by_cat = lambda d, cat: frozenset(k for k, f in d.items() if f.category == cat)
    got = {
        "verdict": {"PASS": "PASS", "BLOCK": "BLOCK"}.get(r.verdict, "REVIEW"),
        "enters_cde": by_cat(r.entered_scope, "CDE"),
        "enters_other": by_cat(r.entered_scope, "other in scope"),
        "moves_to_cde": frozenset(r.moved_to_cde),
        "review": frozenset(r.review),
        "reductions_pending": frozenset(getattr(r, "reductions", ())),  # empty unless the engine reports reductions
    }
    detail = []
    for title, items in (("enters", r.entered_scope), ("moves to CDE", r.moved_to_cde), ("review", r.review)):
        for n in sorted(items):
            detail.append(f"{title}: [{items[n].rule}] {n}: {items[n].reason()}")
    detail += [f"note: {n}" for n in r.notes] + [f"problem: {p}" for p in r.problems]
    return got, detail


def git_head():
    try:
        return subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:12]


CLASSES = ("CDE", "OTHER", "UNRESOLVED", "OUT")
VERDICTS = ("PASS", "BLOCK", "REVIEW")


def validate(exp_a, exp_b, systems):
    """Refuse to score against missing or invalid expectations. Returns a list of problems."""
    bad = []
    if sorted(r["system"] for r in exp_a) != sorted(systems):
        bad.append("expected_baseline.csv does not list exactly the 30 Brightline systems")
    for r in exp_a:
        for b in ("S", "B"):
            if (r.get(f"{b}_expected") or "").strip().upper() not in CLASSES:
                bad.append(f"Part A {r['system']} {b}: {r.get(f'{b}_expected')!r} is not one of {', '.join(CLASSES)}")
    cases = sorted(f[:-5] for f in os.listdir(os.path.join(BLIND, "cases")) if f.endswith(".json"))
    if sorted(r["case"] for r in exp_b) != cases:
        bad.append("expected_changes.csv does not list exactly the cases in blind/cases")
    for r in exp_b:
        if (r.get("verdict") or "").strip().upper() not in VERDICTS:
            bad.append(f"Part B {r['case']}: verdict {r.get('verdict')!r} is not one of {', '.join(VERDICTS)}")
        if (r.get("confidence") or "").strip().lower() not in ("high", "medium", "low"):
            bad.append(f"Part B {r['case']}: confidence {r.get('confidence')!r} is not high, medium or low")
        for f in FIELDS:
            unknown = names(r.get(f)) - set(systems)
            if unknown:
                bad.append(f"Part B {r['case']} {f}: unknown system(s) {', '.join(sorted(unknown))}")
    return bad


def main():
    exp_a = list(csv.DictReader(open(os.path.join(BLIND, "expected_baseline.csv"), encoding="utf-8")))
    exp_b = list(csv.DictReader(open(os.path.join(BLIND, "expected_changes.csv"), encoding="utf-8")))
    conn, _ = cli.load_baseline(BASELINES["S"])
    try:
        systems = [r["n"] for r in conn.execute("MATCH (s:System) RETURN s.name AS n")]
    finally:
        conn.close()
    problems = validate(exp_a, exp_b, systems)
    if problems:
        print("ERROR: expectations are missing or invalid; nothing was scored and no results were written.")
        for p in problems:
            print(f"  - {p}")
        return 3

    eng = {}
    for b in ("S", "B"):
        conn, _ = cli.load_baseline(BASELINES[b])
        try:
            eng[b] = classify(conn)
        finally:
            conn.close()

    before = {b: {r["system"]: r[f"{b}_expected"].strip().upper() for r in exp_a} for b in ("S", "B")}
    # M before-state per Daniel's C16/C17 notes: S, except orders-api is UNRESOLVED (between OTHER and CDE).
    before["M"] = dict(before["S"], **{"orders-api": "UNRESOLVED"})

    rows, md = [], []
    after_total = after_match = 0
    after_lines = []
    a_total = a_match = 0
    a_lines = []
    for r in exp_a:
        for b in ("S", "B"):
            want = r[f"{b}_expected"].strip().upper()
            got, rule, why = eng[b][r["system"]]
            ok = want == got
            a_total += 1
            a_match += ok
            rows.append(["A", r["system"], b, "class", want, got, "match" if ok else "DIFF", rule, why])
            if not ok:
                a_lines.append(f"| {r['system']} | {b} | {want} | {got} | {rule} {why} |")

    b_total = len(exp_b)
    v_match = full_match = 0
    b_lines, b_detail = [], []
    for r in exp_b:
        got, detail = engine_case(os.path.join(BLIND, "cases", f"{r['case']}.json"), r["baseline"])
        want_v = r["verdict"].strip().upper()
        v_ok = want_v == got["verdict"]
        v_match += v_ok
        diffs = []
        rows.append(["B", r["case"], r["baseline"], "verdict", want_v, got["verdict"], "match" if v_ok else "DIFF", "", ""])
        if not v_ok:
            diffs.append(f"verdict: expected {want_v}, engine {got['verdict']}")
        for f in FIELDS:
            w, g = names(r[f]), got[f]
            ok = w == g
            rows.append(["B", r["case"], r["baseline"], f, fmt(w), fmt(g), "match" if ok else "DIFF", "", ""])
            if not ok:
                diffs.append(f"{f}: expected {fmt(w)}; engine {fmt(g)} "
                             f"(only expected: {fmt(w - g)}; only engine: {fmt(g - w)})")
        full_match += not diffs
        eng_after = engine_after(os.path.join(BLIND, "cases", f"{r['case']}.json"), r["baseline"])
        exp_after = expected_after(before[r["baseline"]], r)
        if eng_after is not None:
            agree = [n for n in exp_after if exp_after[n] == eng_after.get(n)]
            after_total += len(exp_after)
            after_match += len(agree)
            differ = sorted(n for n in exp_after if exp_after[n] != eng_after.get(n))
            after_lines.append(f"| {r['case']} | {r['baseline']} | {len(agree)} of {len(exp_after)} | "
                               + ("; ".join(f"{n} {exp_after[n]}/{eng_after.get(n)}" for n in differ) or "(none)") + " |")
            for n in sorted(exp_after):
                rows.append(["B-after", r["case"], r["baseline"], n, exp_after[n], eng_after.get(n),
                             "match" if exp_after[n] == eng_after.get(n) else "DIFF", "", ""])
        b_lines.append(f"| {r['case']} | {r['baseline']} | {want_v} | {got['verdict']} | "
                       f"{'yes' if not diffs else 'no'} |")
        b_detail.append((r["case"], r["baseline"], diffs, detail))

    with open(os.path.join(OUT, "results.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\r\n")
        w.writerow(["part", "item", "baseline", "field", "expected", "engine", "result", "engine_rule", "engine_reason"])
        w.writerows(rows)

    head = git_head()
    md += [
        "# Blind review results (engine vs Daniel's frozen expectations)",
        "",
        f"Run at commit {head}. Part A frozen at 914bc6a. Part B: the ac7fa38 freeze held a blank sheet (see README, Record correction); Part B is the restored record.",
        f"Store graph/brightline.rl sha256 {sha(BASELINES['B'])}.",
        COVERAGE,
        "",
        "Every disagreement is classified before anything is fixed: engine bug, documented model",
        "limitation, fixture defect, or reviewer call. Classification is recorded separately.",
        "",
        "## Summary",
        "",
        f"- Part A, baseline classifications: {a_match} of {a_total} match.",
        f"- Part B, verdicts: {v_match} of {b_total} match.",
        f"- Part B, every field matches (verdict and all system lists): {full_match} of {b_total}.",
        f"- Part B, after-state per system (expected before-state plus expected deltas, vs engine after-state): "
        f"{after_match} of {after_total} system classifications match.",
        "- reductions_pending is expected-only: the engine does not report scope reductions.",
        "",
        "## Part A disagreements",
        "",
        "| System | Baseline | Expected | Engine | Engine rule and reason |",
        "|---|---|---|---|---|",
        *(a_lines or ["| (none) | | | | |"]),
        "",
        "## Part B verdicts",
        "",
        "| Case | Baseline | Expected | Engine | All fields match |",
        "|---|---|---|---|---|",
        *b_lines,
        "",
        "## Part B after-state disagreements (expected/engine)",
        "",
        "Delta lists depend on each side's before-state, which differ (Part A). This table compares where",
        "each system ends up. The M before-state is taken from the C16/C17 notes: S, with orders-api UNRESOLVED.",
        "",
        "| Case | Baseline | Systems that agree | Disagreements (expected/engine) |",
        "|---|---|---|---|",
        *after_lines,
        "",
        "## Part B details",
        "",
    ]
    for case, base, diffs, detail in b_detail:
        md.append(f"### {case} ({base})")
        md += [f"- DIFF {d}" for d in diffs] or ["- All fields match."]
        md += [f"- engine {d}" for d in detail] or ["- engine: no findings"]
        md.append("")
    with open(os.path.join(OUT, "results.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md))

    print(f"Part A: {a_match}/{a_total} classifications match")
    print(f"Part B: {v_match}/{b_total} verdicts match; {full_match}/{b_total} fully match")
    print(f"Part B: {after_match}/{after_total} after-state system classifications match")
    print(f"Wrote {os.path.relpath(os.path.join(OUT, 'results.md'), ROOT)} and results.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
