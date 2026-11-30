"""Mid-run deadline test for the v5 per-change budget, on the 150-system generated environment.

Run 1 uses the default budget and records the verdict, wall time and every system named.
Run 2 repeats the same change with the budget cut to 40% of run 1's search time, so the deadline fires
while the search is still running. It must fail closed:
  - the deadline fired, and the result says in which phase;
  - the verdict is REVIEW REQUIRED (never PASS);
  - run 2 finished within its budget plus a small slack (the budget is checked between systems);
  - every system run 1 named (confirmed or unresolved) is still named by run 2;
  - all of run 2's unresolved systems sit in one finding.
Writes blind/v5/results/deadline_test.json. Exit 0 only if every assertion holds.

    .\\.venv\\Scripts\\python.exe blind\\v5\\deadline_test.py

A watchdog ends the process after --hard-timeout seconds (default 300) whatever it is doing.
"""
import argparse
import json
import os
import random
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)


def watchdog(seconds):
    def fire():
        print(f"HARD TIMEOUT: {seconds} s reached; stopping", flush=True)
        os._exit(124)
    t = threading.Timer(seconds, fire)
    t.daemon = True
    t.start()


def named(r):
    return set(r.review) | {m for v in (getattr(r, "review_groups", {}) or {}).values() for m in v}


def unresolved_findings(r):
    return [h for h, f in r.review.items() if "Unresolved:" in f.reason()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hard-timeout", type=int, default=300)
    ap.add_argument("--fraction", type=float, default=0.4)
    ap.add_argument("--slack", type=float, default=5.0)
    args = ap.parse_args()
    watchdog(args.hard_timeout)

    import proto_v5 as P
    P.install()
    import relate
    import scopeguard.engine as E
    from scopeguard import generator

    conn = relate.connect(":memory:")
    generator.load(conn)
    names = sorted(r["n"] for r in conn.execute("MATCH (s:System) RETURN s.name AS n"))
    random.seed(11)
    a, c = random.sample(names, 2)
    ops = [{"op": "add", "rel": "CONNECTS_TO", "source": a, "target": c, "segmentation": "missing"}]
    print(f"Environment: {len(names)} systems. Change: add {a} -- {c} (segmentation evidence missing)", flush=True)

    t = time.time()
    full = E.evaluate(conn, ops)
    full_wall = time.time() - t
    fb = getattr(full, "budget", {})
    print(f"Run 1 (budget {P.CHANGE_BUDGET_S:.0f} s): {full.verdict} in {full_wall:.1f} s; search {fb.get('spent_s')} s; "
          f"deadline {fb.get('deadline_hit') or 'not reached'}; confirmed {fb.get('confirmed')}, unresolved {fb.get('unresolved')}, "
          f"named {len(named(full))}", flush=True)

    short_budget = round(max(0.5, args.fraction * float(fb.get("spent_s") or full_wall)), 2)
    P.CHANGE_BUDGET_S = short_budget
    t = time.time()
    short = E.evaluate(conn, ops)
    short_wall = time.time() - t
    sb = getattr(short, "budget", {})
    print(f"Run 2 (budget {short_budget} s): {short.verdict} in {short_wall:.1f} s; search {sb.get('spent_s')} s; "
          f"deadline {sb.get('deadline_hit') or 'not reached'}; confirmed {sb.get('confirmed')}, unresolved {sb.get('unresolved')}, "
          f"named {len(named(short))}", flush=True)

    missing = sorted(named(full) - named(short))
    checks = [
        ("deadline fired mid-run", bool(sb.get("deadline_hit")), sb.get("deadline_hit")),
        ("verdict fails closed (REVIEW REQUIRED)", short.verdict == E.REVIEW, short.verdict),
        (f"search time within budget + {args.slack} s", float(sb.get("spent_s") or 0) <= short_budget + args.slack,
         f"{sb.get('spent_s')} s for a {short_budget} s budget"),
        ("every system run 1 named is still named", not missing, f"missing: {missing}" if missing else "none missing"),
        ("unresolved systems in one finding", len(unresolved_findings(short)) <= 1 and
         (sb.get("unresolved", 0) == 0 or len(unresolved_findings(short)) == 1), f"{len(unresolved_findings(short))} finding(s)"),
    ]
    ok = all(c[1] for c in checks)
    for name, good, detail in checks:
        print(f"{'PASS' if good else 'FAIL'} {name}: {detail}")
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    out = {"change": ops, "systems": len(names),
           "run1": {"budget_s": fb.get("budget_s"), "verdict": full.verdict, "wall_s": round(full_wall, 2), **fb,
                    "named": sorted(named(full))},
           "run2": {"budget_s": short_budget, "verdict": short.verdict, "wall_s": round(short_wall, 2), **sb,
                    "named": sorted(named(short))},
           "checks": [{"check": n, "pass": g, "detail": d} for n, g, d in checks], "pass": ok}
    with open(os.path.join(HERE, "results", "deadline_test.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"Deadline test: {'PASS' if ok else 'FAIL'} ({sum(c[1] for c in checks)}/{len(checks)}); "
          f"written to blind/v5/results/deadline_test.json")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
