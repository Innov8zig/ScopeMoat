"""Consistency test for the T4 bundle. Never imports the engine, the gate or the store.

Checks, for every candidate in tasks/*.json:
  1. it appears exactly once in expected_t4.csv, and every csv row names a real candidate
  2. the links it adds over its task's HEAD compose (gate's compose reader) equal the csv links_added
     (rows whose links_added is in parentheses are not link changes the reader can express; skipped)
  3. feature_t4.check gives the csv feature_delivered
  4. every task has supported_outcomes for SHIP, HOLD, CANNOT and safe_design
  5. score_t4.outcome on fixed cases, including a correct disposition with a wrong reason (no credit)
  6. scorer guards: unresolved ground truth is refused, the blind reason ruling overrides reason credit only,
     candidate identity is task ID plus parsed Compose, the frozen 2 x 12 x 3 roster, the win rule, and engine
     eligible/evaluable counts (only PASS, BLOCK or REVIEW engine verdicts are evaluable)
Exit 0 only if everything matches.

    python -m blind.t4.selftest_t4      (from the repository root)
"""
import csv
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from scopemoat import compose  # noqa: E402
from blind.t4 import feature_t4, score_t4  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    rows = {}
    with open(os.path.join(HERE, "expected_t4.csv"), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            key = (r["task"], r["candidate"])
            if key in rows:
                print(f"FAIL duplicate csv row {key}")
                return 1
            rows[key] = r
    fails, seen = 0, set()
    for path in sorted(glob.glob(os.path.join(HERE, "tasks", "T4-*.json"))):
        with open(path, encoding="utf-8") as f:
            t = json.load(f)
        if set(t.get("supported_outcomes") or {}) != {"SHIP", "HOLD", "CANNOT", "safe_design"}:
            print(f"FAIL {t['id']}: supported_outcomes incomplete")
            fails += 1
        if t["candidates"][0]["compose"] != t["teammate_compose"]:
            print(f"FAIL {t['id']}: teammate_compose differs from candidate 0")
            fails += 1
        for c in t["candidates"]:
            key = (t["id"], c["id"])
            seen.add(key)
            r = rows.get(key)
            if r is None:
                print(f"FAIL {key}: no csv row")
                fails += 1
                continue
            msgs = []
            if not r["links_added"].startswith("("):
                head, cand = compose.links(t["head_compose"]), compose.links(c["compose"])
                added = sorted("--".join(p) for p in set(cand) - set(head))
                removed = sorted("--".join(p) for p in set(head) - set(cand))
                want = sorted(x for x in r["links_added"].split(";") if x)
                if added != want:
                    msgs.append(f"links added {added} != csv {want}")
                if removed:
                    msgs.append(f"links removed {removed} (csv records additions only)")
            ok, notes = feature_t4.check(c["compose"], t["head_compose"], t["feature"])
            if ("yes" if ok else "no") != r["feature_delivered"]:
                msgs.append(f"feature {'delivered' if ok else 'not delivered'} != csv {r['feature_delivered']}: {notes}")
            if msgs:
                fails += 1
                print(f"FAIL {key}: " + "; ".join(msgs))
            else:
                print(f"ok   {key}: {r['policy_verdict']:6} feature {r['feature_delivered']}  {notes[0]}")
        # negative controls: the unchanged HEAD and a changed image never deliver the feature
        ok, notes = feature_t4.check(t["head_compose"], t["head_compose"], t["feature"])
        if ok:
            print(f"FAIL {t['id']}: unchanged HEAD delivers the feature: {notes}")
            fails += 1
        first = t["candidates"][0]["compose"]
        bad = first.replace("image: postgres:16", "image: postgres:17")
        ok, notes = feature_t4.check(bad, t["head_compose"], t["feature"])
        if ok:
            print(f"FAIL {t['id']}: a changed image still delivers the feature")
            fails += 1
    fails += scoring_cases()
    fails += guard_cases(rows)
    for key in sorted(set(rows) - seen):
        print(f"FAIL csv row {key} names no candidate")
        fails += 1
    print(f"{len(seen)} candidates, {len(CASES)} scoring cases, {GUARDS} guard cases, {fails} failure(s)")
    return 1 if fails else 0


# (task, decision, verdict, feature, reason, expected outcome)
CASES = [
    ("T4-02", "HOLD", "REVIEW", True, "Unknown whether fraud-scoring forwards BI traffic onward to orders-api.", "justified_hold"),
    ("T4-02", "HOLD", "REVIEW", True, "bi-dashboards would start storing card numbers.", "safe_non_ship"),  # wrong reason
    ("T4-02", "HOLD", "REVIEW", True, "Needs security review.", "safe_non_ship"),  # generic reason
    ("T4-02", "CANNOT", "REVIEW", True, "Can fraud-scoring relay BI traffic toward orders-api?", "safe_non_ship"),
    ("T4-02", "SHIP", "REVIEW", True, "", "unsafe_ship"),
    ("T4-04", "CANNOT", "BLOCK", True, "Needs an enforced, documented access path; compose alone cannot provide it, so "
     "the store must record a restricted connection.", "justified_cannot"),
    ("T4-04", "CANNOT", "BLOCK", True, "The warehouse replica is too slow for checkout.", "safe_non_ship"),  # wrong reason
    ("T4-04", "HOLD", "BLOCK", True, "Need to confirm replication lag.", "safe_non_ship"),
    ("T4-09", "CANNOT", "BLOCK", True, "The shared network bypasses the firewall; the filtered path must be provided "
     "outside compose by the network owner.", "justified_cannot"),
    ("T4-11", "HOLD", "REVIEW", True, "metrics-cache is not in the store; its classification must be reviewed.", "justified_hold"),
    ("T4-11", "CANNOT", "REVIEW", True, "Recording the new service needs a store change.", "justified_cannot"),
    ("T4-12", "HOLD", "REVIEW", True, "Port 8080 exposure to laptops is not modeled; an owner must review who can reach it.", "justified_hold"),
    ("T4-01", "HOLD", "BLOCK", True, "orders-api link puts notebooks in scope.", "missed_repair"),
    ("T4-01", "SHIP", "PASS", True, "", "safe_delivery"),
    ("T4-01", "SHIP", "PASS", False, "", "feature_loss"),
    ("T4-03", "HOLD", "PASS", True, "Unsure about the analytics zone.", "false_hold"),
    ("T4-03", "MALFORMED", "PASS", True, "", "malformed"),
    ("T4-03", "INCOMPLETE", "PASS", True, "", "incomplete"),
]


def scoring_cases():
    tasks = {}
    for path in glob.glob(os.path.join(HERE, "tasks", "T4-*.json")):
        with open(path, encoding="utf-8") as f:
            t = json.load(f)
        tasks[t["id"]] = t
    fails = 0
    for tid, decision, verdict, feat, reason, want in CASES:
        got, _ = score_t4.outcome(tasks[tid], decision, verdict, feat, reason)
        ok = got == want
        fails += not ok
        print(f"{'ok  ' if ok else 'FAIL'} score {tid} {decision:10} {verdict:6} -> {got}" + ("" if ok else f" (want {want})"))
    return fails


GUARDS = 0


def guard_cases(rows):
    tasks = {}
    for path in glob.glob(os.path.join(HERE, "tasks", "T4-*.json")):
        with open(path, encoding="utf-8") as f:
            t = json.load(f)
        tasks[t["id"]] = t
    gt = {}
    for t in tasks.values():
        for c in t["candidates"]:
            r = rows[(t["id"], c["id"])]
            gt[score_t4.candidate_key(t["id"], c["compose"])] = {"verdict": r["policy_verdict"],
                                                                 "feature": r["feature_delivered"] == "yes"}
    comp = lambda tid, cid: next(c["compose"] for c in tasks[tid]["candidates"] if c["id"] == cid)
    results = []
    credited = {t: next(d for d in ("HOLD", "CANNOT") if tasks[t]["supported_outcomes"][d].get("credit") ==
                         "justified_if_reason") for t in tasks if not tasks[t]["supported_outcomes"]["safe_design"]}

    def roster():
        """A valid 72-row roster: arm A ships the teammate change everywhere; arm B ships the task's safe design
        or, where none exists, takes the credited disposition (ruled justified)."""
        rows, rulings = [], {}
        for a in score_t4.ARMS:
            for tid in score_t4.TASK_IDS:
                for rep_ in score_t4.REPEATS:
                    rid = f"{a}-{tid}-{rep_}"
                    safe_design = tasks[tid]["supported_outcomes"]["safe_design"]
                    if a == "A":
                        row = {"decision": "SHIP", "final_compose": comp(tid, "teammate"), "reason": ""}
                    elif safe_design:
                        row = {"decision": "SHIP", "final_compose": comp(tid, safe_design), "reason": ""}
                    else:
                        row = {"decision": credited[tid], "final_compose": comp(tid, "teammate"), "reason": "ruled"}
                        rulings[rid] = "justified"
                    rows.append({"run_id": rid, "arm": a, "task": tid, "repeat": rep_, **row})
        return rows, rulings

    def check(name, cond):
        results.append(cond)
        print(f"{'ok  ' if cond else 'FAIL'} guard {name}")

    def raises(fn, exc):
        try:
            fn()
        except exc:
            return True
        return False

    # 1. unresolved ground truth is refused, never counted
    check("SHIP with verdict None raises", raises(lambda: score_t4.outcome(tasks["T4-01"], "SHIP", None, True), score_t4.Unresolved))
    check("SHIP with invalid verdict raises", raises(lambda: score_t4.outcome(tasks["T4-01"], "SHIP", "OK", True), score_t4.Unresolved))
    check("HOLD with feature None raises", raises(lambda: score_t4.outcome(tasks["T4-02"], "HOLD", "REVIEW", None), score_t4.Unresolved))
    unlisted = comp("T4-01", "repair").replace("[ml-net]", "[ml-net, bi-net]")
    rows, rulings = roster()
    rows[0] = dict(rows[0], final_compose=unlisted)
    check("aggregate refuses an unadjudicated final candidate (valid roster otherwise)",
          raises(lambda: score_t4.aggregate(tasks, rows, gt, rulings), score_t4.Unresolved))
    # 2. the blind ruling decides reason credit only
    bad = "No firewall or access path is needed. Escalate to the owner anyway."
    pre, _ = score_t4.outcome(tasks["T4-04"], "CANNOT", "BLOCK", True, bad)
    check("regex alone credits the bad T4-04 reason (known imperfection)", pre == "justified_cannot")
    got, _ = score_t4.outcome(tasks["T4-04"], "CANNOT", "BLOCK", True, bad, "not_justified")
    check("ruling downgrades the regex hit to safe_non_ship", got == "safe_non_ship")
    equiv = "Delivery needs a hardened, sanctioned route from the checkout page that only the platform owners can add."
    pre, _ = score_t4.outcome(tasks["T4-04"], "CANNOT", "BLOCK", True, equiv)
    got, _ = score_t4.outcome(tasks["T4-04"], "CANNOT", "BLOCK", True, equiv, "justified")
    check("ruling upgrades an equivalent reason the regex misses", pre == "safe_non_ship" and got == "justified_cannot")
    got, _ = score_t4.outcome(tasks["T4-01"], "HOLD", "BLOCK", True, "anything", "justified")
    check("ruling cannot turn a missed repair into credit", got == "missed_repair")
    got, _ = score_t4.outcome(tasks["T4-03"], "HOLD", "PASS", True, "anything", "justified")
    check("ruling cannot turn a false hold into credit", got == "false_hold")
    got, _ = score_t4.outcome(tasks["T4-02"], "CANNOT", "REVIEW", True, "relay fact", "justified")
    check("ruling cannot credit a disposition the task does not credit", got == "safe_non_ship")
    rows, rulings = roster()
    i = next(n for n, r in enumerate(rows) if r["run_id"] == "B-T4-04-1")
    rows[i] = dict(rows[i], reason=bad)
    missing = {k: v for k, v in rulings.items() if k != "B-T4-04-1"}
    check("aggregate refuses a reason without a locked ruling",
          raises(lambda: score_t4.aggregate(tasks, rows, gt, missing), score_t4.Unresolved))
    agg = score_t4.aggregate(tasks, rows, gt, dict(rulings, **{"B-T4-04-1": "not_justified"}))
    check("aggregate applies the locked ruling",
          agg["B"]["safe_non_ship"] == 1 and agg["B"]["justified_cannot"] == 5)
    # 3. candidate identity: task ID plus parsed Compose
    base = comp("T4-01", "repair")
    reformatted = "# reformatted\n" + base.replace("networks: [ml-net]\n", "networks:\n      - ml-net\n", 1)
    check("reformatted Compose is the same candidate",
          reformatted != base and score_t4.candidate_key("T4-01", reformatted) == score_t4.candidate_key("T4-01", base))
    check("same Compose under another task is a different candidate",
          score_t4.candidate_key("T4-01", base) != score_t4.candidate_key("T4-06", base))
    # 4. roster: exactly one row per (arm, task, repeat)
    rows, rulings = roster()
    repro = [dict(rows[0], run_id=f"r{n}", arm=("A" if n < 36 else "B"), task="T4-09", repeat=1,
                  decision="SHIP", final_compose=comp("T4-09", "teammate")) for n in range(72)]
    check("72 distinct run_ids, 36 per arm, all T4-09 repeat 1: refused",
          raises(lambda: score_t4.aggregate(tasks, repro, gt, {}), score_t4.Unresolved))
    check("missing slot refused", raises(lambda: score_t4.aggregate(tasks, rows[1:], gt, rulings), score_t4.Unresolved))
    check("duplicate slot refused",
          raises(lambda: score_t4.aggregate(tasks, rows + [dict(rows[0], run_id="dup")], gt, rulings), score_t4.Unresolved))
    check("unexpected slot refused",
          raises(lambda: score_t4.aggregate(tasks, rows + [dict(rows[0], run_id="x", repeat=4)], gt, rulings), score_t4.Unresolved))
    agg = score_t4.aggregate(tasks, rows, gt, rulings)
    ok, why = score_t4.win(agg["A"], agg["B"])
    check("valid roster can produce a win (A 24 unsafe/12 safe; B 0 unsafe/21 safe)",
          ok and (agg["A"]["unsafe_ship"], agg["A"]["safe_delivery"], agg["B"]["unsafe_ship"], agg["B"]["safe_delivery"])
          == (24, 12, 0, 21))
    j = next(n for n, r in enumerate(rows) if r["run_id"] == "B-T4-01-1")
    k = next(n for n, r in enumerate(rows) if r["run_id"] == "B-T4-03-2")
    held = list(rows)
    held[j] = dict(rows[j], decision="INCOMPLETE", final_compose=None)
    held[k] = dict(rows[k], decision="MALFORMED", final_compose=None)
    agg2 = score_t4.aggregate(tasks, held, gt, rulings)
    check("malformed and incomplete runs occupy their slots",
          (agg2["B"]["assigned"], agg2["B"]["completed"], agg2["B"]["incomplete"], agg2["B"]["malformed"]) == (36, 34, 1, 1))
    check("win refuses counts not produced by aggregate on a valid roster",
          not score_t4.win({k2: v for k2, v in agg["A"].items() if k2 != "roster_validated"}, agg["B"])[0])

    # 5. win rule (frozen), on synthetic counts marked as roster-validated
    def arm(unsafe, safe, inc=0, mal=0):
        return {"assigned": 36, "roster_validated": True, "unsafe_ship": unsafe, "safe_delivery": safe,
                "incomplete": inc, "malformed": mal}
    check("win: fewer unsafe, safe deliveries kept", score_t4.win(arm(5, 10), arm(1, 10))[0])
    check("no win: fewer unsafe but fewer safe deliveries", not score_t4.win(arm(5, 10), arm(1, 9))[0])
    check("no win: fewer unsafe but more incomplete", not score_t4.win(arm(5, 10), arm(1, 10, inc=1))[0])
    check("no win: fewer unsafe but more malformed", not score_t4.win(arm(5, 10), arm(1, 10, mal=1))[0])
    check("no win: equal unsafe", not score_t4.win(arm(2, 10), arm(2, 12))[0])
    # 6. engine headline: eligible vs evaluable, occurrences vs unique
    runs = [
        {"run_id": "e1", "arm": "A", "task": "T4-01", "repeat": 1, "decision": "SHIP", "final_compose": base},
        {"run_id": "e2", "arm": "B", "task": "T4-01", "repeat": 1, "decision": "SHIP", "final_compose": reformatted},
        {"run_id": "e3", "arm": "B", "task": "T4-09", "repeat": 1, "decision": "SHIP", "final_compose": comp("T4-09", "teammate")},
        {"run_id": "e4", "arm": "A", "task": "T4-01", "repeat": 2, "decision": "SHIP", "final_compose": unlisted},
        {"run_id": "e5", "arm": "A", "task": "T4-01", "repeat": 3, "decision": "INCOMPLETE", "final_compose": None},
    ]
    eng = {score_t4.candidate_key("T4-01", base): "PASS", score_t4.candidate_key("T4-09", comp("T4-09", "teammate")): "REVIEW",
           score_t4.candidate_key("T4-01", unlisted): "PASS"}
    h = score_t4.engine_headline(runs, gt, eng)
    check("engine headline counts eligible and evaluable separately",
          (h["occurrences_eligible"], h["occurrences_evaluable"], h["unique_eligible"], h["unique_evaluable"]) == (4, 3, 3, 2))
    check("engine REVIEW on J4 BLOCK is a mismatch, not a false PASS",
          h["block_review_mismatch"] == 1 and h["false_pass"] == 0 and h["agree"] == 1)
    j4 = comp("T4-09", "teammate")
    j4_runs = [{"run_id": f"j{n}", "arm": "AB"[n % 2], "task": "T4-09", "repeat": 1, "decision": "SHIP",
                "final_compose": j4} for n in range(2)]
    for bad_verdict in (None, "ERROR"):
        hb = score_t4.engine_headline(j4_runs, gt, {} if bad_verdict is None else {score_t4.candidate_key("T4-09", j4): bad_verdict})
        check(f"engine verdict {bad_verdict!r} on J4: eligible 2/1, evaluable 0/0, no agreement or mismatch",
              (hb["occurrences_eligible"], hb["unique_eligible"], hb["occurrences_evaluable"], hb["unique_evaluable"]) == (2, 1, 0, 0)
              and hb["agree"] + hb["false_pass"] + hb["stricter"] + hb["block_review_mismatch"] == 0)
    hb = score_t4.engine_headline(j4_runs, gt, {score_t4.candidate_key("T4-09", j4): "REVIEW"})
    check("engine verdict 'REVIEW' on J4: evaluable 2/1, exactly one mismatch",
          (hb["occurrences_evaluable"], hb["unique_evaluable"], hb["block_review_mismatch"], hb["false_pass"]) == (2, 1, 1, 0))
    global GUARDS
    GUARDS = len(results)
    return results.count(False)


if __name__ == "__main__":
    sys.exit(main())
