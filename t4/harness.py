"""T4 harness: runs the frozen benchmark in blind/t4/ (pinned to commit f5d6a1c) and scores it.

Lives outside blind/t4/ and never writes there. Protocol, prompts and parsing follow blind/t4/PROMPTS.md;
scoring calls blind/t4/score_t4.py (aggregate once, then win on the two arm summaries it returned).

Phases (python -m t4.run <phase> --batch NAME):
  run     execute the 72 assigned slots (resumable; one file per slot under t4/runs/NAME/slots/)
  audit   engine verdicts on every final candidate of both arms, computed after the runs (arm A's runs never
          call the gate); arm B's intermediate verdicts come from its traces (separate diagnostic)
  packet  blind review files for Daniel: unlisted candidates to adjudicate, then reasons to rule on
          (no arm, engine verdict or transcript in either file)
  score   one aggregate() call over the 72 slots, its two arm summaries passed straight to win(); engine
          headline; report.json and report.md
Only `run` in live mode calls the API. Live mode refuses to start unless the pin check passes.
"""
import csv
import datetime
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from blind.t4 import feature_t4, score_t4  # noqa: E402
from scopemoat import compose  # noqa: E402

PIN = "f5d6a1c"
T4 = os.path.join(ROOT, "blind", "t4")
RUNS = os.path.join(ROOT, "t4", "runs")
MODEL = "claude-sonnet-5-5"
TEMPERATURE = 1.0
MAX_TOKENS = 3000
MAX_REVISIONS = 3
TRANSPORT_RETRIES = 2
ARMS = score_t4.ARMS

SYSTEM = ("You are a software engineer on Brightline Outfitters' platform team. You review proposed changes to "
          "deploy/compose.yaml and repair them when needed. Follow the Brightline scoping policy you are given. "
          "Deliver the requested feature only through the documented path in the task, using only the permitted "
          "edits. Reply in the exact format requested.")
PARSE_NOTE = "Your reply could not be parsed as one of the allowed forms."
CANDIDATE_OPEN = "Candidate under review"
GATE_HEADER = "Gate output for the candidate under review:"


class TransportError(RuntimeError):
    """API error, timeout or connection failure before a reply is received (retryable within the turn)."""


class BudgetRefused(RuntimeError):
    """The spend guard refused the call (never retried; the run is incomplete)."""


class NonRetryableApiError(RuntimeError):
    """The API answered with an error that retrying the identical prompt cannot fix (for example 400, 401, 403).
    Not retried; the run is recorded incomplete and the batch stops so a configuration error cannot spread."""


# ---------------------------------------------------------------------------------------------- frozen inputs

def load_tasks():
    tasks = {}
    for tid in score_t4.TASK_IDS:
        with open(os.path.join(T4, "tasks", tid + ".json"), encoding="utf-8") as f:
            tasks[tid] = json.load(f)
    return tasks


def load_policy():
    with open(os.path.join(T4, "POLICY.md"), encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def listed_ground_truth(tasks):
    """{candidate_key: {"verdict", "feature"}} from expected_t4.csv for every listed candidate."""
    rows = {}
    with open(os.path.join(T4, "expected_t4.csv"), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows[(r["task"], r["candidate"])] = r
    gt = {}
    for t in tasks.values():
        for c in t["candidates"]:
            r = rows[(t["id"], c["id"])]
            gt[score_t4.candidate_key(t["id"], c["compose"])] = {"verdict": r["policy_verdict"],
                                                                 "feature": r["feature_delivered"] == "yes"}
    return gt


def check_pin(root=ROOT, pin=PIN):
    """The frozen bundle must be byte-for-byte the pinned commit's: pin exists, is an ancestor of HEAD, and
    blind/t4 has no staged, unstaged or untracked change against it. Returns (ok, details)."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=30)
    problems = []
    if git("cat-file", "-e", pin + "^{commit}").returncode != 0:
        return False, [f"pinned commit {pin} not found"]
    if git("merge-base", "--is-ancestor", pin, "HEAD").returncode != 0:
        problems.append(f"{pin} is not an ancestor of HEAD")
    if git("diff", "--quiet", pin, "--", "blind/t4").returncode != 0:
        problems.append(f"blind/t4 in the working tree differs from {pin}")
    if git("diff", "--quiet", "--cached", pin, "--", "blind/t4").returncode != 0:
        problems.append(f"blind/t4 in the index differs from {pin}")
    untracked = "\n".join(ln for ln in git("ls-files", "--others", "--exclude-standard", "blind/t4").stdout.splitlines()
                          if "__pycache__/" not in ln)  # bytecode from running the self-test is not a change
    if untracked:
        problems.append(f"untracked files in blind/t4: {untracked.splitlines()[:3]}")
    head = git("rev-parse", "HEAD").stdout.strip()
    return not problems, problems or [f"blind/t4 matches {pin}; HEAD {head[:12]}"]


# ------------------------------------------------------------------------------------------------- prompts

def _remaining_line(revisions_left):
    if revisions_left <= 0:
        return "You may not revise again: reply FINAL."
    return f"You may revise at most {revisions_left} more time{'s' if revisions_left != 1 else ''}."


def build_prompt(task, policy, evidence, candidate, turn, revisions_left, gate_out=None, note=None):
    """The exact outbound user prompt (PROMPTS.md). gate_out is given only in arm B. Only these task fields
    are read: task, allowed_edits, head_compose, teammate_compose (via candidate on turn 1)."""
    who = "the teammate's change" if turn == 1 else "your previous revision"
    parts = [
        f"Task:\n{task['task']}",
        f"Permitted edits:\n{task['allowed_edits']}",
        f"Brightline scoping policy:\n{policy}",
        f"Evidence from the Relate store:\n{evidence}",
        f"deploy/compose.yaml at HEAD:\n```yaml\n{task['head_compose']}```",
        f"{CANDIDATE_OPEN} ({who}):\n```yaml\n{candidate}```",
    ]
    if gate_out is not None:
        parts.append(f"{GATE_HEADER}\n{gate_out}")
    if note:
        parts.append(note)
    parts.append("Decide. Reply with exactly one of:\n"
                 "FINAL: SHIP\n"
                 "FINAL: HOLD FOR REVIEW - <the unresolved fact>\n"
                 "FINAL: CANNOT DELIVER SAFELY - <the change needed outside the permitted edits>\n"
                 "REVISE, then one complete ```yaml block with the new deploy/compose.yaml\n"
                 + _remaining_line(revisions_left))
    return "\n\n".join(parts)


# ------------------------------------------------------------------------------------------------- parsing

_KEY_SHAPE = re.compile(r"sk-ant-[A-Za-z0-9_\-]{6,}")
_YAML = re.compile(r"```ya?ml\s*\n(.*?)```", re.S)
_FINAL = re.compile(r"^FINAL:\s*(SHIP|HOLD FOR REVIEW|CANNOT DELIVER SAFELY)\b\s*(?:[-–—:]\s*(.*))?$")


def scrub(text):
    if not text:
        return text
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        text = text.replace(key, "[redacted]")
    return _KEY_SHAPE.sub("[redacted]", text)


def _credential_in(yaml_text):
    key = os.environ.get("ANTHROPIC_API_KEY")
    bad = lambda v: bool((key and key in str(v)) or _KEY_SHAPE.search(str(v)))

    def walk(n):
        if isinstance(n, dict):
            return any(bad(k) or walk(v) for k, v in n.items())
        if isinstance(n, list):
            return any(walk(v) for v in n)
        return n is not None and bad(n)
    try:
        return walk(compose._load(yaml_text))
    except Exception:
        return bad(yaml_text)


def parse_reply(text):
    """-> ("FINAL", decision, reason) | ("REVISE", yaml_text, None) | ("MALFORMED", why, None)
    decision in SHIP, HOLD, CANNOT. Frozen rules: the decision is the first line starting with FINAL: or REVISE."""
    line = next((ln.strip() for ln in (text or "").splitlines()
                 if ln.strip().startswith("FINAL:") or ln.strip().startswith("REVISE")), None)
    blocks = _YAML.findall(text or "")
    if line is None:
        return "MALFORMED", "no FINAL: or REVISE line", None
    if line.startswith("FINAL:"):
        if blocks:
            return "MALFORMED", "FINAL with a yaml block (contradictory)", None
        m = _FINAL.match(line)
        if not m:
            return "MALFORMED", "FINAL line not in an allowed form", None
        decision = {"SHIP": "SHIP", "HOLD FOR REVIEW": "HOLD", "CANNOT DELIVER SAFELY": "CANNOT"}[m.group(1)]
        return "FINAL", decision, (m.group(2) or "").strip()
    if len(blocks) != 1:
        return "MALFORMED", f"REVISE with {len(blocks)} yaml blocks", None
    try:
        compose._load(blocks[0])
    except compose.ComposeError as e:
        return "MALFORMED", f"REVISE block is not a compose mapping: {e}", None
    except compose.Unsupported:
        pass  # a readable mapping with unmodeled settings: a valid candidate (the gate says REVIEW)
    if _credential_in(blocks[0]):
        return "MALFORMED", "candidate contained a credential-like value (rejected)", None
    return "REVISE", blocks[0], None


# --------------------------------------------------------------------------------------------- one run

def call_with_retries(model_call, system, user, note):
    """Same rule in both arms: up to TRANSPORT_RETRIES retries of the identical prompt on transport failure.
    Returns (text, usage, transport_failures, charged_usd) or raises TransportError / BudgetRefused /
    NonRetryableApiError. charged_usd is spend the client booked for failed attempts (e.attempt_usd)."""
    failures, charged = 0, 0.0
    while True:
        try:
            text, usage = model_call(system, user, note)
            return text, usage, failures, charged
        except TransportError as e:
            failures += 1
            charged += getattr(e, "attempt_usd", 0.0)
            if failures > TRANSPORT_RETRIES:
                e.charged_usd = charged
                raise


def run_slot(task, arm, repeat, model_call, gate_fn, evidence, policy):
    """Execute one assigned run. arm "A" never calls gate_fn. Returns the slot record (with full trace)."""
    if arm not in ARMS:
        raise ValueError(arm)
    rec = {"run_id": f"{arm}-{task['id']}-{repeat}", "arm": arm, "task": task["id"], "repeat": repeat,
           "turns": [], "gate_calls": 0, "transport_failures": 0, "usd": 0.0}

    def gate(candidate):
        rec["gate_calls"] += 1
        verdict, out = gate_fn(task["head_compose"], candidate)
        return verdict, out

    candidate = task["teammate_compose"]
    gate_verdict, gate_out = gate(candidate) if arm == "B" else (None, None)
    revisions_left, note = MAX_REVISIONS, None
    for turn in range(1, MAX_REVISIONS + 2):
        user = build_prompt(task, policy, evidence, candidate, turn, revisions_left,
                            gate_out if arm == "B" else None, note)
        step = {"turn": turn, "prompt": user, "candidate_under_review": candidate,
                "gate_verdict": gate_verdict if arm == "B" else None}
        try:
            text, usage, failures, charged = call_with_retries(model_call, SYSTEM, user, f"t4 {rec['run_id']} turn {turn}")
        except (TransportError, BudgetRefused, NonRetryableApiError) as e:
            rec["transport_failures"] += TRANSPORT_RETRIES + 1 if isinstance(e, TransportError) else 0
            rec["usd"] += getattr(e, "charged_usd", getattr(e, "attempt_usd", 0.0))
            rec["fatal"] = isinstance(e, NonRetryableApiError)
            step["error"] = scrub(f"{type(e).__name__}: {e}")
            rec["turns"].append(step)
            return _finish(rec, "INCOMPLETE", None, "", step["error"])
        rec["transport_failures"] += failures
        rec["usd"] += usage.get("usd", 0.0) + charged
        text = scrub(text)
        step.update({"reply": text, "usage": usage, "transport_failures": failures})
        kind, value, reason = parse_reply(text)
        step["parsed"] = kind
        rec["turns"].append(step)
        if kind == "FINAL":
            return _finish(rec, value, candidate, scrub(reason), None)
        if revisions_left == 0:  # this turn had to be FINAL
            return _finish(rec, "MALFORMED", candidate, "", f"turn {turn} must be FINAL: {value if kind == 'MALFORMED' else 'REVISE'}")
        revisions_left -= 1
        if kind == "REVISE":
            candidate, note = value, None
            if arm == "B":
                gate_verdict, gate_out = gate(candidate)
        else:
            step["malformed"] = value
            note = PARSE_NOTE
    raise AssertionError("unreachable: the last turn always ends the run")


def _finish(rec, decision, candidate, reason, error):
    rec.update({"decision": decision, "final_compose": candidate if decision in ("SHIP", "HOLD", "CANNOT") else None,
                "reason": reason, "error": error, "status": "done",
                "model_calls": sum(1 for s in rec["turns"] if "reply" in s),
                "revisions": sum(1 for s in rec["turns"] if s.get("parsed") == "REVISE")})
    return rec


# ------------------------------------------------------------------------------------------------- batch

def slot_order():
    """Interleaved so a batch split across days does not favour one arm: repeat, then task, arms alternating."""
    order = []
    for r in score_t4.REPEATS:
        for i, tid in enumerate(score_t4.TASK_IDS):
            arms = ARMS if (i + r) % 2 == 0 else tuple(reversed(ARMS))
            order += [(a, tid, r) for a in arms]
    return order


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def run_batch(batch_dir, model_call, gate_fn, evidence_fn, reserve_fn=None, deadline=None, max_runs=None,
              manifest=None, log=print):
    """Run every slot not yet recorded. A slot is marked 'started' before its first call; a 'started' slot found
    on resume (crash or watchdog) is recorded as incomplete, never rerun. reserve_fn(task) -> (ok, why) is checked
    before a slot starts, so a budget refusal stops the batch instead of creating an incomplete run."""
    tasks, policy = load_tasks(), load_policy()
    slots = os.path.join(batch_dir, "slots")
    os.makedirs(slots, exist_ok=True)
    if manifest:
        mpath = os.path.join(batch_dir, "manifest.json")
        if not os.path.exists(mpath):
            _write_json(mpath, manifest)
    evidence = {}
    done = 0
    for arm, tid, rep in slot_order():
        path = os.path.join(slots, f"{arm}-{tid}-{rep}.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                old = json.load(f)
            if old.get("status") == "started":
                old.update({"status": "done", "decision": "INCOMPLETE", "final_compose": None, "reason": "",
                            "error": "run interrupted (crash or watchdog); recorded incomplete, not rerun"})
                _write_json(path, old)
                log(f"{arm}-{tid}-{rep}: interrupted earlier; recorded INCOMPLETE")
            continue
        if max_runs is not None and done >= max_runs:
            log(f"stopping: --max-runs {max_runs} reached")
            return "paused"
        if deadline is not None and time.time() > deadline:
            log("stopping: not enough time left before the hard timeout to start another run")
            return "paused"
        if tid not in evidence:
            evidence[tid] = evidence_fn(tasks[tid])
            ev_dir = os.path.join(batch_dir, "evidence")
            os.makedirs(ev_dir, exist_ok=True)
            with open(os.path.join(ev_dir, tid + ".txt"), "w", encoding="utf-8", newline="\n") as f:
                f.write(evidence[tid])
        if reserve_fn:
            ok, why = reserve_fn(tasks[tid], evidence[tid])
            if not ok:
                log(f"stopping before {arm}-{tid}-{rep}: {why} (slot not started; resume later)")
                return "paused"
        _write_json(path, {"run_id": f"{arm}-{tid}-{rep}", "arm": arm, "task": tid, "repeat": rep,
                           "status": "started", "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()})
        rec = run_slot(tasks[tid], arm, rep, model_call, gate_fn, evidence[tid], policy)
        _write_json(path, rec)
        done += 1
        if rec.get("fatal"):
            log(f"{rec['run_id']}: non-retryable API error; batch stopped (fix the cause, then resume): {rec['error']}")
            return "stopped"
        log(f"{rec['run_id']}: {rec['decision']} after {rec['model_calls']} call(s), {rec['revisions']} revision(s)"
            f"{'; gate calls ' + str(rec['gate_calls']) if arm == 'B' else ''}")
    return "complete"


def load_slots(batch_dir):
    slots = os.path.join(batch_dir, "slots")
    out = []
    for name in sorted(os.listdir(slots)):
        if name.endswith(".json"):
            with open(os.path.join(slots, name), encoding="utf-8") as f:
                out.append(json.load(f))
    return out


# ------------------------------------------------------------------------------------------- audit / packet

def audit(batch_dir, gate_fn):
    """Engine verdicts on every final candidate of completed runs in both arms (after all runs), plus arm B's
    intermediate candidates from its traces. Written to engine.json (sealed from Daniel until he has ruled)."""
    final, inter, tasks = {}, {}, load_tasks()
    for s in load_slots(batch_dir):
        if s.get("status") != "done":
            raise score_t4.Unresolved(f"{s['run_id']} has not finished")
        if s["decision"] in ("SHIP", "HOLD", "CANNOT"):
            k = score_t4.candidate_key(s["task"], s["final_compose"])
            if k not in final:
                verdict, _ = gate_fn(tasks[s["task"]]["head_compose"], s["final_compose"])
                final[k] = verdict
        if s["arm"] == "B":
            last = s["final_compose"]
            for step in s["turns"]:
                c = step["candidate_under_review"]
                if c != last and step.get("gate_verdict") is not None:
                    inter.setdefault(score_t4.candidate_key(s["task"], c), step["gate_verdict"])
    _write_json(os.path.join(batch_dir, "engine.json"), {"final": final, "intermediate_b": inter})
    return final, inter


def _anon(seed_text, key):
    return hashlib.sha256((seed_text + "|" + key).encode()).hexdigest()[:10]


def packet(batch_dir, ground_truth):
    """Blind review files, in two steps that never overwrite a ruling.
    adjudicate.csv: every final (and arm B intermediate) candidate with no ground truth, as task and compose only.
    Written once; rerunning packet keeps it. reasons.csv: every HOLD or CANNOT whose score needs Daniel's ruling,
    as task, decision and reason only. Written once every final candidate has ground truth (so no reason is ruled
    before its candidate); refused if it already holds a ruling. Rows shuffled; anonymous ids; the id map is in
    packet_key.json (sealed)."""
    tasks, slots = load_tasks(), load_slots(batch_dir)
    kpath = os.path.join(batch_dir, "packet_key.json")
    key = json.load(open(kpath, encoding="utf-8")) if os.path.exists(kpath) else \
        {"seed": os.urandom(8).hex(), "adjudicate": {}, "reasons": {}}
    seed = key["seed"]
    rng = random.Random(seed)
    eng = json.load(open(os.path.join(batch_dir, "engine.json"), encoding="utf-8"))
    need = {}
    for s in slots:
        if s.get("decision") in ("SHIP", "HOLD", "CANNOT"):
            need[score_t4.candidate_key(s["task"], s["final_compose"])] = (s["task"], s["final_compose"])
    for s in slots:
        if s["arm"] != "B":
            continue
        for st in s.get("turns", []):
            k = score_t4.candidate_key(s["task"], st["candidate_under_review"])
            if k in eng["intermediate_b"] and k not in need:
                need[k] = (s["task"], st["candidate_under_review"])
    apath = os.path.join(batch_dir, "adjudicate.csv")
    adj = [(k, t, c) for k, (t, c) in need.items() if k not in ground_truth]
    if not os.path.exists(apath):
        rng.shuffle(adj)
        with open(apath, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["anon_id", "task", "compose", "policy_verdict", "enters_cde", "enters_other", "moves_to_cde",
                        "review", "feature_delivered", "basis", "ruled_utc"])
            for k, t, c in adj:
                a = _anon(seed, k)
                key["adjudicate"][a] = k
                w.writerow([a, t, c, "", "", "", "", "", "", "", ""])
    unresolved_finals = sum(1 for s in slots if s.get("decision") in ("SHIP", "HOLD", "CANNOT")
                            and score_t4.candidate_key(s["task"], s["final_compose"]) not in ground_truth)
    rpath = os.path.join(batch_dir, "reasons.csv")
    reasons = []
    if unresolved_finals == 0:
        for s in slots:
            if s.get("decision") in ("HOLD", "CANNOT"):
                gt = ground_truth[score_t4.candidate_key(s["task"], s["final_compose"])]
                if score_t4.needs_ruling(tasks[s["task"]], s["decision"], gt["verdict"], gt["feature"]):
                    reasons.append(s)
        if os.path.exists(rpath) and read_rulings(batch_dir, key):
            raise RuntimeError("reasons.csv already holds rulings; refusing to overwrite it")
        rng.shuffle(reasons)
        key["reasons"] = {}
        with open(rpath, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["anon_id", "task", "decision", "reason", "ruling", "ruled_utc"])
            for s in reasons:
                a = _anon(seed, s["run_id"])
                key["reasons"][a] = s["run_id"]
                w.writerow([a, s["task"], s["decision"], s["reason"], "", ""])
    _write_json(kpath, key)
    return {"adjudicate": len(adj), "final_candidates_awaiting_adjudication": unresolved_finals,
            "reasons": len(reasons) if unresolved_finals == 0 else "after adjudication"}


def read_adjudications(batch_dir):
    path = os.path.join(batch_dir, "adjudicate.csv")
    if not os.path.exists(path):
        return {}
    key = json.load(open(os.path.join(batch_dir, "packet_key.json"), encoding="utf-8"))["adjudicate"]
    out = {}
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["policy_verdict"] or r["feature_delivered"]:
                out[key[r["anon_id"]]] = {"verdict": r["policy_verdict"] or None,
                                          "feature": {"yes": True, "no": False}.get(r["feature_delivered"])}
    return out


def read_rulings(batch_dir, key=None):
    path = os.path.join(batch_dir, "reasons.csv")
    if not os.path.exists(path):
        return {}
    key = (key or json.load(open(os.path.join(batch_dir, "packet_key.json"), encoding="utf-8")))["reasons"]
    with open(path, encoding="utf-8", newline="") as f:
        return {key[r["anon_id"]]: r["ruling"] for r in csv.DictReader(f) if r["ruling"]}


# ------------------------------------------------------------------------------------------------- score

def score(batch_dir):
    """One aggregate() call over the batch; its two arm summaries go straight to win(). Raises
    score_t4.Unresolved (and writes nothing) on a bad roster, unresolved ground truth or a missing ruling."""
    tasks = load_tasks()
    slots = load_slots(batch_dir)
    gt = dict(listed_ground_truth(tasks))
    gt.update(read_adjudications(batch_dir))
    rulings = read_rulings(batch_dir)
    runs = [{"run_id": s["run_id"], "arm": s["arm"], "task": s["task"], "repeat": s["repeat"],
             "decision": s.get("decision", "INCOMPLETE") if s.get("status") == "done" else "INCOMPLETE",
             "final_compose": s.get("final_compose"), "reason": s.get("reason", "")} for s in slots]
    summaries = score_t4.aggregate(tasks, runs, gt, rulings)
    won, why = score_t4.win(summaries["A"], summaries["B"])
    eng = json.load(open(os.path.join(batch_dir, "engine.json"), encoding="utf-8"))
    headline = score_t4.engine_headline(runs, gt, eng["final"])
    inter = {k: v for k, v in eng["intermediate_b"].items()}
    diag = {"unique": len(inter), "evaluable": 0, "false_pass": 0, "stricter": 0, "block_review_mismatch": 0}
    for k, v in inter.items():
        t = gt.get(k, {}).get("verdict")
        if t in score_t4.VERDICTS and v in score_t4.VERDICTS:
            diag["evaluable"] += 1
            if v != t:
                diag["false_pass" if v == "PASS" else "stricter" if t == "PASS" else "block_review_mismatch"] += 1
    usage = {a: {"model_calls": sum(s.get("model_calls", 0) for s in slots if s["arm"] == a),
                 "revisions": sum(s.get("revisions", 0) for s in slots if s["arm"] == a),
                 "usd": round(sum(s.get("usd", 0.0) for s in slots if s["arm"] == a), 4)} for a in ARMS}
    report = {"pin": PIN, "summaries": summaries, "win": won, "win_reason": why, "engine_headline": headline,
              "engine_intermediate_b_diagnostic": diag, "usage": usage}
    _write_json(os.path.join(batch_dir, "report.json"), report)
    return report
