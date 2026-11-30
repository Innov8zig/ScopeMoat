"""Score the v5 prototype once against Daniel's frozen held-out answers.

    .\\.venv\\Scripts\\python.exe blind\\heldout\\score_heldout.py

Reads blind/heldout/cases, blind/heldout/fixtures and blind/heldout/expected_heldout.csv, runs the v5 prototype
(installed in memory, as run_v5.py does) on each case, and writes blind/heldout/results/ (results.md,
results.csv, results.json). It never edits the cases, fixtures or answers.

Score once: it refuses to run if the results folder already exists, or if any held-out input differs from
the committed HEAD. A later fix keeps this first score; the next independent check needs fresh cases.

Fields scored per case:
  verdict                       PASS / BLOCK / REVIEW (the engine's REVIEW REQUIRED counts as REVIEW)
  enters_cde, enters_other, moves_to_cde, reductions_pending   exact set match
  review                        exact set match on the report's findings (heads), and membership: every
                                system the report names, grouped members included, against the list
  before_floor, before_worst    where the sheet sets them: the system's class before the change in the
                                best case (floor) and the worst case (missing evidence open)
Before-states Daniel recorded in notes (H04, H06) are compared too and reported separately.
"""
import argparse
import csv
import glob
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
V5 = os.path.join(ROOT, "blind", "v5")
VERDICTS = ("PASS", "BLOCK", "REVIEW")
LISTS = ("enters_cde", "enters_other", "moves_to_cde", "review", "reductions_pending")
# Before-states Daniel wrote in the notes column of the frozen sheet (quoted there), compared as classes.
NOTE_BEFORE = {
    "H04": {"erp": "UNRESOLVED"},                                   # "BH before: erp is UNRESOLVED (possible OTHER)"
    "H06": {"data-warehouse": "UNRESOLVED", "ml-notebooks": "UNRESOLVED"},  # "BV before: ... both UNRESOLVED"
}


def names(s):
    return frozenset(x.strip() for x in (s or "").split(";") if x.strip())


def fmt(s):
    return "; ".join(sorted(s)) if s else "(none)"


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()[:12]


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True)


def load_expected(path, case_ids, known):
    rows = list(csv.DictReader(open(path, newline="", encoding="utf-8-sig")))
    bad = []
    ids = [r["case"] for r in rows]
    if sorted(ids) != sorted(case_ids) or len(set(ids)) != len(ids):
        bad.append(f"answer rows {sorted(ids)} do not match the cases {sorted(case_ids)} one to one")
    for r in rows:
        v = (r.get("verdict") or "").strip().upper()
        if v not in VERDICTS:
            bad.append(f"{r['case']}: verdict {r.get('verdict')!r} is not one of {', '.join(VERDICTS)}")
        for k in LISTS + ("before_system",):
            for n in names(r.get(k)):
                if n not in known:
                    bad.append(f"{r['case']}: {k} names unknown system '{n}'")
        if bool((r.get("before_system") or "").strip()) != bool((r.get("before_floor") or "").strip()):
            bad.append(f"{r['case']}: before_system and before_floor must be set together")
    return rows, bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=os.path.join(HERE, "cases"))
    ap.add_argument("--fixtures", default=os.path.join(HERE, "fixtures"))
    ap.add_argument("--expected", default=os.path.join(HERE, "expected_heldout.csv"))
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    ap.add_argument("--no-git-check", action="store_true", help="tests only: skip the committed-inputs check")
    ap.add_argument("--note-before", default="frozen", choices=("frozen", "none"), help="tests only")
    a = ap.parse_args(argv)

    if os.path.exists(a.out):
        print(f"REFUSED: {a.out} already exists. The held-out set is scored once; keep the first score.")
        return 3
    inputs = sorted(glob.glob(os.path.join(a.cases, "*.json")) + glob.glob(os.path.join(a.fixtures, "*.json"))
                    + [a.expected])
    head = git("rev-parse", "--short", "HEAD").stdout.strip() or "unknown"
    if not a.no_git_check:
        rel = [os.path.relpath(p, ROOT) for p in inputs]
        dirty = git("status", "--porcelain", "--", *rel).stdout.strip()
        untracked = [p for p in rel if git("ls-files", "--error-unmatch", p).returncode != 0]
        if dirty or untracked:
            print(f"REFUSED: held-out inputs differ from HEAD {head} or are not committed:\n{dirty}\n{untracked}")
            return 3

    sys.path.insert(0, ROOT)
    sys.path.insert(0, V5)
    import proto_v5  # noqa: E402
    proto_v5.install()
    import scopeguard.engine as E  # noqa: E402
    from scopeguard import cli, environment  # noqa: E402

    known = {s[0] for s in environment.SYSTEMS}
    cases = {os.path.basename(p)[:-5]: json.load(open(p, encoding="utf-8"))
             for p in sorted(glob.glob(os.path.join(a.cases, "*.json")))}
    rows, bad = load_expected(a.expected, list(cases), known)
    for cid, c in cases.items():
        if not os.path.exists(os.path.join(a.fixtures, c["baseline"] + ".json")):
            bad.append(f"{cid}: baseline {c['baseline']} has no file in {a.fixtures}")
    if bad:
        print("REFUSED: the answer sheet or cases are invalid; nothing was scored.\n" + "\n".join(bad))
        return 3
    note_before = NOTE_BEFORE if a.note_before == "frozen" else {}

    results, csv_rows = [], []
    for r in sorted(rows, key=lambda r: r["case"]):
        cid, c = r["case"], cases[r["case"]]
        conn, _ = cli.load_baseline(os.path.join(a.fixtures, c["baseline"] + ".json"))
        try:
            m = proto_v5.Model.from_conn(conn)
            best, worst = proto_v5.scope_of(m, False), proto_v5.scope_of(m, True)
            cls = proto_v5.classes(m)
            res = E.evaluate(conn, c["ops"])
        finally:
            conn.close()
        cat = lambda s, n: ("CDE" if s[n].category == "CDE" else "OTHER") if n in s else "OUT"
        by_cat = lambda d, k: frozenset(n for n, f in d.items() if f.category == k)
        groups = getattr(res, "review_groups", {}) or {}
        got = {
            "verdict": {"PASS": "PASS", "BLOCK": "BLOCK"}.get(res.verdict, "REVIEW"),
            "enters_cde": by_cat(res.entered_scope, "CDE"),
            "enters_other": by_cat(res.entered_scope, "other in scope"),
            "moves_to_cde": frozenset(res.moved_to_cde),
            "review": frozenset(res.review),
            "reductions_pending": frozenset(getattr(res, "reductions", ()) or ()),
        }
        named = got["review"] | {x for v in groups.values() for x in v}
        want_v = r["verdict"].strip().upper()
        fields = [("verdict", want_v, got["verdict"], want_v == got["verdict"])]
        for k in LISTS:
            fields.append((k, fmt(names(r[k])), fmt(got[k]), names(r[k]) == got[k]))
        want_rev = names(r["review"])
        fields.append(("review membership", fmt(want_rev), fmt(named), want_rev == named))
        if (r.get("before_system") or "").strip():
            n = r["before_system"].strip()
            floor, top = cat(best, n), cat(worst, n)
            fields.append((f"before_floor {n}", r["before_floor"].strip(), floor, r["before_floor"].strip() == floor))
            if (r.get("before_worst") or "").strip():
                fields.append((f"before_worst {n}", r["before_worst"].strip(), top, r["before_worst"].strip() == top))
        notes_cmp = [(n, want, cls.get(n), want == cls.get(n)) for n, want in note_before.get(cid, {}).items()]
        detail = []
        for title, items in (("enters", res.entered_scope), ("moves to CDE", res.moved_to_cde), ("review", res.review)):
            for n in sorted(items):
                detail.append(f"{title}: [{items[n].rule}] {n}: {items[n].reason()}")
        detail += [f"grouped under {h}: {fmt(v)}" for h, v in sorted(groups.items())]
        detail += [f"reduction: {n} {d}" for n, d in sorted((getattr(res, 'reduction_detail', {}) or {}).items())]
        detail += [f"note: {x}" for x in res.notes] + [f"problem: {x}" for x in res.problems]
        results.append({"case": cid, "baseline": c["baseline"], "engine_verdict": res.verdict,
                        "fields": [{"field": f, "expected": e, "engine": g, "match": ok} for f, e, g, ok in fields],
                        "note_before": [{"system": n, "expected": e, "engine": g, "match": ok}
                                        for n, e, g, ok in notes_cmp],
                        "budget": getattr(res, "budget", None), "detail": detail})
        for f, e, g, ok in fields:
            csv_rows.append([cid, c["baseline"], f, e, g, "match" if ok else "DIFF"])
        for n, e, g, ok in notes_cmp:
            csv_rows.append([cid, c["baseline"], f"note before {n}", e, g, "match" if ok else "DIFF"])

    total = len(results)
    v_ok = sum(x["fields"][0]["match"] for x in results)
    full = sum(all(f["match"] for f in x["fields"] if f["field"] != "review membership") for x in results)
    mem = sum(next(f for f in x["fields"] if f["field"] == "review membership")["match"] for x in results)
    befores = [f for x in results for f in x["fields"] if f["field"].startswith("before_")]
    notes_all = [n for x in results for n in x["note_before"]]
    fail_open = [x["case"] for x in results if x["fields"][0]["expected"] in ("BLOCK", "REVIEW")
                 and x["fields"][0]["engine"] == "PASS"]
    summary = [
        f"Verdicts: {v_ok}/{total} match.",
        f"Every scored field (verdict, five lists on findings, before fields): {full}/{total} cases.",
        f"Review membership (every system the report names, grouped members included): {mem}/{total} cases exact.",
        f"Sheet before fields: {sum(f['match'] for f in befores)}/{len(befores)} match.",
        f"Before-states from notes: {sum(n['match'] for n in notes_all)}/{len(notes_all)} match.",
        f"Fail-open (expected BLOCK or REVIEW, engine PASS): {', '.join(fail_open) or 'none'}.",
    ]
    os.makedirs(a.out)
    proto_hash = sha(os.path.join(V5, "proto_v5.py"))
    meta = {"repo_head": head, "proto_v5_sha256": proto_hash,
            "inputs_sha256": {os.path.relpath(p, ROOT).replace("\\", "/"): sha(p) for p in inputs}}
    json.dump({"meta": meta, "summary": summary, "cases": results},
              open(os.path.join(a.out, "results.json"), "w", encoding="utf-8", newline="\n"), indent=2, default=list)
    with open(os.path.join(a.out, "results.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case", "baseline", "field", "expected", "engine", "result"])
        w.writerows(csv_rows)
    md = [f"# Held-out first score: v5 prototype vs Daniel's frozen answers", "",
          f"Repo HEAD {head}; proto_v5.py sha256 {proto_hash}. Inputs hashed in results.json.", "",
          *[f"- {s}" for s in summary], "", E.COVERAGE, ""]
    for x in results:
        md.append(f"## {x['case']} ({x['baseline']}): engine {x['engine_verdict']}")
        md.append("")
        md.append("| Field | Expected | Engine | Result |")
        md.append("|---|---|---|---|")
        for f in x["fields"]:
            md.append(f"| {f['field']} | {f['expected']} | {f['engine']} | {'match' if f['match'] else 'DIFF'} |")
        for n in x["note_before"]:
            md.append(f"| note before {n['system']} | {n['expected']} | {n['engine']} | "
                      f"{'match' if n['match'] else 'DIFF'} |")
        md.append("")
        md += [f"- {d}" for d in x["detail"]] + [""]
    open(os.path.join(a.out, "results.md"), "w", encoding="utf-8", newline="\n").write("\n".join(md))
    print("\n".join(summary))
    print(f"Written to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
