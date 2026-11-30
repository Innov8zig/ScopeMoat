"""Score prototype v5 against the frozen blind-review expectations, and run the v5 checks.

    .\\.venv\\Scripts\\python.exe blind\\v4\\run_v5.py

Patches the engine in memory only. Writes blind/v5/results.md and results.csv (S, M, B from the v4 fixtures (S, M, B unchanged)),
and blind/v5/results_store/ (B from the committed store, unchanged). Exit 0 only if every v4 check passes.
"""
import contextlib, io, os, runpy, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import proto_v5  # noqa: E402
proto_v5.install()
import scopeguard.engine as E  # noqa: E402


def score(out, b_path):
    os.makedirs(out, exist_ok=True)
    os.environ["SCORE_OUT"] = out
    g = runpy.run_path(os.path.join(ROOT, "blind", "score.py"), run_name="v4")
    g["compute_scope"], g["evaluate"] = E.compute_scope, E.evaluate
    FX4 = os.path.join(ROOT, "blind", "v4", "fixtures")
    g["BASELINES"].update({"S": os.path.join(FX4, "S.json"), "M": os.path.join(FX4, "M.json"), "B": b_path})
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = g["main"]()
    return code, [l for l in buf.getvalue().splitlines() if l.startswith("Part")]


code1, l1 = score(HERE, os.path.join(ROOT, "blind", "v4", "fixtures", "B.json"))
print("Frozen 17 cases, v4 fixtures (S, M, B):"); print("\n".join("  " + l for l in l1))
code2, l2 = score(os.path.join(HERE, "results_store"), os.path.join(ROOT, "graph", "brightline.rl"))
print("Frozen 17 cases, B from the committed store:"); print("\n".join("  " + l for l in l2))
print()
# Report shape: findings (heads) vs systems covered, per case
import json, glob  # noqa: E401
from scopeguard import cli  # noqa: E402
FX4 = os.path.join(ROOT, "blind", "v4", "fixtures")
print("Report shape per case (findings / systems covered / fail-closed):")
for p in sorted(glob.glob(os.path.join(ROOT, "blind", "cases", "C*.json"))):
    c = json.load(open(p))
    conn, _ = cli.load_baseline(os.path.join(FX4, c["baseline"] + ".json"))
    try:
        r = E.evaluate(conn, c["ops"])
    finally:
        conn.close()
    groups = getattr(r, "review_groups", {}) or {}
    covered = len(r.review) + sum(len(v) for v in groups.values())
    fc = sum("fail-closed" in f.reason() for f in r.review.values())
    print(f"  {os.path.basename(p)[:3]} {r.verdict:<15} {len(r.review)} / {covered} / {fc}  {sorted(r.review)}")
print()
# Membership: every system the report names (heads plus grouped members) against the frozen review lists.
# The heads-only match above can hide missing or extra members; this comparison does not.
import csv  # noqa: E402
exp = {r["case"]: r for r in csv.DictReader(open(os.path.join(ROOT, "blind", "expected_changes.csv"), newline=""))}
tot_exp = tot_hit = tot_extra = exact = 0
print("Membership (REVIEW cases; expected review list vs every system named):")
for p in sorted(glob.glob(os.path.join(ROOT, "blind", "cases", "C*.json"))):
    c = json.load(open(p))
    cid = os.path.basename(p)[:3]
    want = {n.strip() for n in exp[cid]["review"].replace(";", ",").split(",") if n.strip()}
    if exp[cid]["verdict"] != "REVIEW" and not want:
        continue
    conn, _ = cli.load_baseline(os.path.join(FX4, c["baseline"] + ".json"))
    try:
        r = E.evaluate(conn, c["ops"])
    finally:
        conn.close()
    named = set(r.review) | {m for v in (getattr(r, "review_groups", {}) or {}).values() for m in v}
    tot_exp += len(want)
    tot_hit += len(want & named)
    tot_extra += len(named - want)
    exact += named == want
    print(f"  {cid} expected {sorted(want)}; named {len(named)}; missing {sorted(want - named)}; extra {len(named - want)}")
print(f"Membership: {exact} cases exact; {tot_hit}/{tot_exp} expected systems named; {tot_extra} systems named beyond the lists")
print()
chk = subprocess.run([sys.executable, os.path.join(HERE, "checks_v5.py"), "--patch", os.path.join(HERE, "proto_v5.py")],
                     capture_output=True, text=True)
print(chk.stdout.strip().splitlines()[-1])
print("Prototype only; the engine is unchanged.")
sys.exit(0 if code1 == 0 and code2 == 0 and chk.returncode == 0 else 1)
