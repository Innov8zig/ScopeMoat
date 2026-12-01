"""T4 command line. Live mode spends money: it is never used by tests or the dry run.

    .\\.venv\\Scripts\\python.exe -m t4.run run    --batch live1 --hard-timeout 3600   (live; pin check first)
    .\\.venv\\Scripts\\python.exe -m t4.run audit  --batch live1                      (engine on final candidates)
    .\\.venv\\Scripts\\python.exe -m t4.run packet --batch live1                      (blind review files)
    .\\.venv\\Scripts\\python.exe -m t4.run score  --batch live1                      (aggregate once, then win)

`run` is resumable: rerun the same command to continue; finished slots are never rerun. It stops (without
starting a slot) when the next slot's worst-case cost would not fit the spend caps, or when fewer than 10 minutes
remain before --hard-timeout. The offline dry run is `python -m t4.dryrun`.
"""
import argparse
import datetime
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from t4 import harness  # noqa: E402

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"


from t3.budget import Budget, PACIFIC  # noqa: E402  (standard library only)

RETRYABLE_HTTP = (408, 429, 500, 502, 503, 504, 529)


class T4Budget(Budget):
    """t3.budget.Budget (same ledger, same caps) plus unconfirmed charges: when an attempt gets no usable
    response the provider may still have billed it, so its worst case is booked and counts against every cap."""

    def record_unconfirmed(self, model, usd, note=""):
        entries = self._entries()
        entries.append({"date": datetime.datetime.now(PACIFIC).date().isoformat(),
                        "time": datetime.datetime.now(PACIFIC).isoformat(timespec="seconds"),
                        "model": model, "input_tokens": None, "output_tokens": None,
                        "usd": round(usd, 6), "unconfirmed": True, "note": note})
        tmp = self.ledger + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(entries, f, indent=1)
        os.replace(tmp, self.ledger)
        self.run_spent += usd
        return usd
ATTEMPTS_PER_TURN = 1 + harness.TRANSPORT_RETRIES
TURNS_PER_RUN = 1 + harness.MAX_REVISIONS


def request_body(system, user):
    """The exact JSON body sent to the Messages API (frozen settings from PROMPTS.md)."""
    return {"model": harness.MODEL, "max_tokens": harness.MAX_TOKENS, "temperature": harness.TEMPERATURE,
            "system": system, "messages": [{"role": "user", "content": user}]}


def attempt_worst_usd(system, user):
    """Worst-case cost of one attempt, as t3.budget computes it (one token per 2 prompt characters + max_tokens)."""
    from t3.budget import cost, worst_case_input_tokens
    return cost(harness.MODEL, worst_case_input_tokens(system + "\n" + user), harness.MAX_TOKENS)


def live_model_call(budget_factory, urlopen=None):
    """Production client. Every attempt (retries included) passes t3.budget preflight first.
    - 200 reply: actual usage recorded in the ledger.
    - No HTTP response (timeout, connection reset, unreadable body): the provider may have accepted and billed
      the request, so the attempt's worst case is recorded in the ledger as an unconfirmed charge (never $0), and
      the attempt is retryable (TransportError with attempt_usd).
    - HTTP 408, 429, 5xx, 529: the provider answered with an error (no completion); recorded as a $0 entry with
      the status, retryable.
    - Any other HTTP error (400, 401, 403, 404, 413, ...): recorded as a $0 entry, NonRetryableApiError.
    The API key is sent only in the x-api-key header; it is scrubbed from every message and never written."""
    from t3.budget import BudgetExceeded
    state = {"budget": None}

    def call(system, user, note):
        opener = urlopen or urllib.request.urlopen
        budget = state["budget"]
        try:
            budget.preflight(harness.MODEL, system + "\n" + user, harness.MAX_TOKENS)
        except BudgetExceeded as e:
            raise harness.BudgetRefused(str(e)) from None
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise harness.NonRetryableApiError("ANTHROPIC_API_KEY is not set")
        req = urllib.request.Request(API_URL, data=json.dumps(request_body(system, user)).encode("utf-8"),
                                     method="POST", headers={"x-api-key": key, "anthropic-version": API_VERSION,
                                                             "content-type": "application/json"})
        worst = attempt_worst_usd(system, user)
        try:
            with opener(req, timeout=120) as resp:
                raw = resp.read()
            data = json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = harness.scrub(e.read().decode("utf-8", "replace")[:300])
            budget.record(harness.MODEL, 0, 0, f"{note} HTTP {e.code} (error response, no completion)")
            if e.code in RETRYABLE_HTTP:
                err = harness.TransportError(f"HTTP {e.code}: {detail}")
                err.attempt_usd = 0.0
                raise err from None
            raise harness.NonRetryableApiError(f"HTTP {e.code}: {detail}") from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            charged = budget.record_unconfirmed(harness.MODEL, worst, f"{note} {type(e).__name__}: no usable response")
            err = harness.TransportError(harness.scrub(f"{type(e).__name__}: {e} (worst case ${charged:.4f} booked as unconfirmed spend)"))
            err.attempt_usd = charged
            raise err from None
        u = data.get("usage", {})
        it, ot = int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0))
        usd = budget.record(harness.MODEL, it, ot, note)
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        return text, {"input_tokens": it, "output_tokens": ot, "usd": usd}

    def new_run():
        state["budget"] = budget_factory()
    return call, new_run


def build_live(budget_factory, urlopen=None):
    """The model call and slot reservation main() uses for a live run (also driven by t4.test_client with a
    mocked transport). The reservation covers the whole slot's worst case: 4 turns x 3 attempts (retries
    included), each at the worst case of a prompt sized from the real turn-1 prompt plus room for revisions."""
    call, new_run = live_model_call(budget_factory, urlopen)

    def reserve(task, evidence):
        new_run()
        b = budget_factory()
        turn1 = harness.build_prompt(task, harness.load_policy(), evidence, task["teammate_compose"], 1,
                                     harness.MAX_REVISIONS, gate_out="x" * 4000)
        per_attempt = attempt_worst_usd(harness.SYSTEM, turn1 + "x" * 4000)
        worst = TURNS_PER_RUN * ATTEMPTS_PER_TURN * per_attempt
        spent = b.spent()
        for k in ("run", "day", "lifetime"):
            base = 0.0 if k == "run" else spent[k]
            if base + worst > b.caps[k]:
                return False, f"{k} cap ${b.caps[k]:.2f}: spent ${base:.4f} + slot worst case ${worst:.4f}"
        return True, f"reserved ${worst:.4f}"
    return call, reserve


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["run", "audit", "packet", "score"])
    ap.add_argument("--batch", required=True)
    ap.add_argument("--hard-timeout", type=int, default=3600)
    ap.add_argument("--max-runs", type=int, default=None)
    args = ap.parse_args(argv)
    batch_dir = os.path.join(harness.RUNS, args.batch)
    os.makedirs(batch_dir, exist_ok=True)

    def fire():
        print(f"HARD TIMEOUT: {args.hard_timeout} s reached; stopping", flush=True)
        os._exit(124)
    t = threading.Timer(args.hard_timeout, fire)
    t.daemon = True
    t.start()

    ok, details = harness.check_pin()
    print(("Pin:      OK " if ok else "Pin:      FAILED ") + "; ".join(details), flush=True)
    if not ok:
        return 3

    from t3 import repair
    engine_label = repair.install_engine("engine")  # the committed engine, never the prototype

    def gate_fn(head, candidate):
        verdict, _code, out = repair.judge(head, candidate)
        return verdict, out

    if args.phase == "run":
        model_call, reserve = build_live(T4Budget)
        manifest = {"pin": harness.PIN, "pin_check": details, "engine": engine_label, "model": harness.MODEL,
                    "temperature": harness.TEMPERATURE, "max_tokens": harness.MAX_TOKENS,
                    "store_sha256": repair.sha256(repair.STORE), "repo_head": repair.git_head(),
                    "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                    "dry_run": False}
        status = harness.run_batch(batch_dir, model_call, gate_fn,
                                   lambda task: repair.evidence(task["evidence_systems"]),
                                   reserve_fn=reserve, deadline=time.time() + args.hard_timeout - 600,
                                   max_runs=args.max_runs, manifest=manifest)
        print(f"Batch {args.batch}: {status}")
        return 0 if status in ("complete", "paused") else 4
    if args.phase == "audit":
        final, inter = harness.audit(batch_dir, gate_fn)
        print(f"Engine verdicts recorded for {len(final)} final and {len(inter)} arm B intermediate candidates "
              "(engine.json; do not open before the blind review is done)")
        return 0
    gt = harness.listed_ground_truth(harness.load_tasks())
    if args.phase == "packet":
        gt.update(harness.read_adjudications(batch_dir))
        print(json.dumps(harness.packet(batch_dir, gt)))
        return 0
    report = harness.score(batch_dir)
    print(json.dumps({"win": report["win"], "win_reason": report["win_reason"],
                      "engine_headline": report["engine_headline"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
