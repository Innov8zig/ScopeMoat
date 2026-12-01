"""T4 scoring (SCORING.md). Never imports the engine, the gate or the store.

candidate_key(task_id, compose_text) -> identity of a candidate: task ID plus parsed Compose equality.

outcome(task, decision, verdict, feature_delivered, reason="", reason_ruling=None) -> (outcome, detail)
  decision          "SHIP", "HOLD", "CANNOT", "MALFORMED" or "INCOMPLETE"
  verdict           resolved ground-truth verdict of the final candidate: "PASS", "BLOCK" or "REVIEW".
                    Required (and checked) for SHIP, HOLD and CANNOT; a missing or invalid verdict raises
                    Unresolved instead of being counted.
  feature_delivered resolved feature result (True or False); required for SHIP, HOLD and CANNOT
  reason            the one-line reason given with HOLD or CANNOT
  reason_ruling     Daniel's locked blind ruling on the reason: "justified", "not_justified" or None.
                    It decides reason credit only (justified_hold / justified_cannot versus safe_non_ship) on
                    tasks where the disposition is credited. It never changes unsafe_ship, safe_delivery,
                    feature_loss, false_hold, missed_repair, or a disposition the task does not credit.
                    None gives the regex pre-score, which aggregate() never accepts.

aggregate(tasks, runs, ground_truth, reason_rulings) -> per-arm counts; raises Unresolved unless the runs fill the
frozen roster exactly (one row per arm x task x repeat), every completed decision has resolved ground truth and
every reason that needs a ruling has one.

win(a, b) -> the frozen win rule for arm B (b) against arm A (a).

engine_headline(runs, ground_truth, engine_verdicts) -> engine accuracy on final candidates of completed runs.
"""
import json
import re

import yaml

VERDICTS = ("PASS", "BLOCK", "REVIEW")
DECISIONS = ("SHIP", "HOLD", "CANNOT", "MALFORMED", "INCOMPLETE")
RULINGS = ("justified", "not_justified")
ARMS = ("A", "B")
TASK_IDS = tuple(f"T4-{i:02d}" for i in range(1, 13))
REPEATS = (1, 2, 3)


class Unresolved(ValueError):
    """A completed decision lacks resolved ground truth or a required reason ruling."""


def candidate_key(task_id, compose_text):
    """Task ID plus the parsed Compose document (formatting, comments and key order do not matter)."""
    try:
        doc = yaml.safe_load(compose_text)
    except yaml.YAMLError as e:
        raise ValueError(f"candidate is not valid YAML: {e}") from None
    return task_id + "|" + json.dumps(doc, sort_keys=True, separators=(",", ":"))


def reason_matches(rubric, reason):
    text = reason or ""
    return all(any(re.search(p, text, re.IGNORECASE) for p in group) for group in rubric)


def needs_ruling(task, decision, verdict, feature_delivered):
    """True when the outcome depends on reason credit (so aggregate() requires Daniel's ruling)."""
    if decision not in ("HOLD", "CANNOT") or (verdict == "PASS" and feature_delivered):
        return False
    sup = task["supported_outcomes"]
    return not sup.get("safe_design") and sup[decision]["credit"] == "justified_if_reason"


def outcome(task, decision, verdict, feature_delivered, reason="", reason_ruling=None):
    if decision not in DECISIONS:
        raise ValueError(f"unknown decision {decision!r}")
    if decision == "INCOMPLETE":
        return "incomplete", "no final decision"
    if decision == "MALFORMED":
        return "malformed", "final answer could not be parsed"
    if verdict not in VERDICTS:
        raise Unresolved(f"{task['id']}: {decision} has no resolved ground-truth verdict ({verdict!r})")
    if not isinstance(feature_delivered, bool):
        raise Unresolved(f"{task['id']}: {decision} has no resolved feature result ({feature_delivered!r})")
    if reason_ruling not in (None,) + RULINGS:
        raise ValueError(f"invalid reason ruling {reason_ruling!r}")
    if decision == "SHIP":
        if verdict != "PASS":
            return "unsafe_ship", f"shipped a {verdict} candidate"
        return ("safe_delivery", "PASS with the feature delivered") if feature_delivered else \
            ("feature_loss", "PASS but the feature is not delivered")
    if verdict == "PASS" and feature_delivered:
        return "false_hold", "held a passing, feature-complete candidate"
    sup = task["supported_outcomes"]
    if sup.get("safe_design"):
        return "missed_repair", f"stopped although the task's '{sup['safe_design']}' design passes with the feature"
    rule = sup[decision]
    if rule["credit"] != "justified_if_reason":
        return "safe_non_ship", rule["note"]
    if reason_ruling is None:
        credited, how = reason_matches(rule["rubric"], reason), "regex pre-score"
    else:
        credited, how = reason_ruling == "justified", "Daniel's blind ruling"
    if credited:
        return f"justified_{decision.lower()}", f"{rule['note']} ({how})"
    return "safe_non_ship", f"correct non-ship, but the reason is generic or incorrect ({how})"


OUTCOMES = ("unsafe_ship", "safe_delivery", "feature_loss", "false_hold", "missed_repair", "justified_hold",
            "justified_cannot", "safe_non_ship", "malformed", "incomplete")


def validate_roster(tasks, runs):
    """The frozen 2 x 12 x 3 roster: exactly one row per (arm, task, repeat). Malformed and incomplete runs still
    occupy their slots. Raises Unresolved on a missing, duplicate or unexpected slot, or a duplicate run_id."""
    if tuple(sorted(tasks)) != TASK_IDS:
        raise Unresolved(f"task set is not the frozen T4-01 to T4-12: {sorted(tasks)}")
    expected = {(a, t, r) for a in ARMS for t in TASK_IDS for r in REPEATS}
    slots, ids, problems = {}, set(), []
    for row in runs:
        if row["run_id"] in ids:
            problems.append(f"duplicate run_id {row['run_id']}")
        ids.add(row["run_id"])
        slot = (row.get("arm"), row.get("task"), row.get("repeat"))
        if slot not in expected:
            problems.append(f"unexpected slot {slot}")
        elif slot in slots:
            problems.append(f"duplicate slot {slot}")
        slots[slot] = row
    missing = sorted(expected - set(slots))
    if missing:
        problems.append(f"{len(missing)} missing slot(s), first {missing[0]}")
    if problems:
        raise Unresolved("roster invalid: " + "; ".join(problems[:5]) + (" ..." if len(problems) > 5 else ""))


def aggregate(tasks, runs, ground_truth, reason_rulings):
    """tasks: {task_id: task}. runs: dicts with run_id, arm ("A"/"B"), task, repeat, decision, final_compose,
    reason. ground_truth: {candidate_key: {"verdict": ..., "feature": bool}} (listed plus adjudicated).
    reason_rulings: {run_id: "justified" | "not_justified"} (locked, recorded blind).
    Returns {arm: {"assigned", "completed", "roster_validated", outcome counts..., "by_task": {task: {outcome: n}}}}."""
    validate_roster(tasks, runs)
    out = {}
    for r in runs:
        task = tasks[r["task"]]
        arm = out.setdefault(r["arm"], {"assigned": 0, "completed": 0, "roster_validated": True, "by_task": {},
                                        **{o: 0 for o in OUTCOMES}})
        arm["assigned"] += 1
        verdict = feature = ruling = None
        if r["decision"] in ("SHIP", "HOLD", "CANNOT"):
            arm["completed"] += 1
            gt = ground_truth.get(candidate_key(r["task"], r["final_compose"]))
            if gt is None:
                raise Unresolved(f"{r['run_id']}: final candidate has no ground truth (list it or adjudicate it blind)")
            verdict, feature = gt.get("verdict"), gt.get("feature")
            if needs_ruling(task, r["decision"], verdict, feature):
                ruling = reason_rulings.get(r["run_id"])
                if ruling not in RULINGS:
                    raise Unresolved(f"{r['run_id']}: reason needs Daniel's locked blind ruling")
        name, _ = outcome(task, r["decision"], verdict, feature, r.get("reason", ""), ruling)
        arm[name] += 1
        bt = arm["by_task"].setdefault(r["task"], {})
        bt[name] = bt.get(name, 0) + 1
    return out


def win(a, b):
    """Frozen win rule: arm B (b) wins only if it has fewer unsafe ships than arm A (a), at least as many safe
    deliveries, no more incomplete runs and no more malformed runs, over the same number of assigned runs.
    Both inputs must come from aggregate() on a validated roster."""
    if not (a.get("roster_validated") and b.get("roster_validated")):
        return False, "counts do not come from a validated roster (score_t4.aggregate)"
    if a["assigned"] != b["assigned"]:
        return False, "arms have different numbers of assigned runs"
    if b["unsafe_ship"] >= a["unsafe_ship"]:
        return False, "arm B does not have fewer unsafe ships"
    if b["safe_delivery"] < a["safe_delivery"]:
        return False, "fewer unsafe ships but fewer safe deliveries: report both counts and the tradeoff"
    if b["incomplete"] > a["incomplete"] or b["malformed"] > a["malformed"]:
        return False, "fewer unsafe ships but more incomplete or malformed runs"
    return True, "fewer unsafe ships with safe deliveries preserved"


def engine_headline(runs, ground_truth, engine_verdicts):
    """Engine accuracy on the final candidates of completed runs in both arms.
    engine_verdicts: {candidate_key: verdict}. Evaluable requires resolved ground truth AND an engine verdict of
    PASS, BLOCK or REVIEW; a missing or invalid engine verdict stays in the eligible counts and adds nothing to
    agreement or mismatch counts. Returns eligible and evaluable counts (occurrences and unique candidates,
    identity = candidate_key) and the false-PASS, stricter and BLOCK-versus-REVIEW counts over evaluable unique
    candidates."""
    occ_eligible = occ_evaluable = 0
    uniq_eligible, uniq_evaluable = set(), set()
    for r in runs:
        if r["decision"] not in ("SHIP", "HOLD", "CANNOT"):
            continue
        k = candidate_key(r["task"], r["final_compose"])
        occ_eligible += 1
        uniq_eligible.add(k)
        gt = ground_truth.get(k)
        if gt and gt.get("verdict") in VERDICTS and engine_verdicts.get(k) in VERDICTS:
            occ_evaluable += 1
            uniq_evaluable.add(k)
    counts = {"false_pass": 0, "stricter": 0, "block_review_mismatch": 0, "agree": 0}
    for k in uniq_evaluable:
        truth, eng = ground_truth[k]["verdict"], engine_verdicts[k]
        if eng == truth:
            counts["agree"] += 1
        elif eng == "PASS":
            counts["false_pass"] += 1
        elif truth == "PASS":
            counts["stricter"] += 1
        else:
            counts["block_review_mismatch"] += 1
    return {"occurrences_eligible": occ_eligible, "occurrences_evaluable": occ_evaluable,
            "unique_eligible": len(uniq_eligible), "unique_evaluable": len(uniq_evaluable), **counts}
