"""Offline test of the production T4 client in t4/run.py with the API transport mocked.

    .\\.venv\\Scripts\\python.exe -m t4.test_client

No network, no real API key, no engine, no Relate: urlopen is replaced by a scripted fake (and the real
urllib.request.urlopen is booby-trapped), the key is a fake value, and the ledger is a temporary file.
Checks:
  C1  outbound request: URL, POST, headers, timeout, and the exact body (model, temperature 1.0, max_tokens
      3000, frozen system prompt, the harness's turn-1 prompt)
  C2  normal reply: text returned, actual usage booked in the ledger
  C3  retryable timeout: retried with the identical request; the timed-out attempt's worst case is booked as
      unconfirmed spend (never $0) and counted in the run's spend
  C4  retryable HTTP 529 three times: 3 attempts, $0 entries with the status, run incomplete
  C5  non-retryable HTTP 400: 1 attempt, run incomplete, batch stops before the next slot
  C6  the $5 day cap accounts for retries: a slot is reserved for 4 turns x 3 attempts; an attempt whose worst
      case does not fit is refused before any request is sent; unconfirmed timeout charges reduce headroom
  C7  the API key never appears in the ledger, slot records or error text
Exit 0 only if every check passes.
"""
import io
import json
import os
import shutil
import socket
import sys
import tempfile
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from t4 import harness, run  # noqa: E402

FAKE_KEY = "sk-ant-test-" + "Q" * 24


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeTransport:
    """Scripted urlopen: each item is "ok", "timeout", "reset", or an HTTP status int."""

    def __init__(self, script):
        self.script, self.requests = list(script), []

    def __call__(self, req, timeout=None):
        self.requests.append({"url": req.full_url, "method": req.get_method(), "headers": dict(req.header_items()),
                              "body": json.loads(req.data.decode("utf-8")), "timeout": timeout})
        step = self.script.pop(0) if self.script else "ok"
        if step == "ok":
            return FakeResponse(json.dumps({"content": [{"type": "text", "text": "FINAL: SHIP"}],
                                            "usage": {"input_tokens": 2400, "output_tokens": 40}}).encode())
        if step == "timeout":
            raise socket.timeout("timed out")
        if step == "reset":
            raise urllib.error.URLError(ConnectionResetError("connection reset by peer"))
        raise urllib.error.HTTPError(req.full_url, step, "error", {},
                                     io.BytesIO(json.dumps({"error": {"message": f"status {step}"}}).encode()))


def main():
    results = []

    def check(name, cond, detail=""):
        results.append(bool(cond))
        print(f"{'ok  ' if cond else 'FAIL'} {name}" + (f": {detail}" if detail and not cond else ""))

    def trap(*a, **k):
        raise AssertionError("real urllib.request.urlopen was called")
    real_urlopen, urllib.request.urlopen = urllib.request.urlopen, trap
    old_key = os.environ.get("ANTHROPIC_API_KEY")
    os.environ["ANTHROPIC_API_KEY"] = FAKE_KEY
    tmp = tempfile.mkdtemp(prefix="t4_client_")
    try:
        tasks, policy = harness.load_tasks(), harness.load_policy()
        task, evidence = tasks["T4-03"], "TEST EVIDENCE (no store read)"

        def setup(script, prefill_usd=0.0):
            ledger = os.path.join(tmp, f"ledger_{len(os.listdir(tmp))}.json")
            if prefill_usd:
                import datetime
                today = datetime.datetime.now(run.PACIFIC).date().isoformat()
                json.dump([{"date": today, "time": "", "model": harness.MODEL, "input_tokens": 0,
                            "output_tokens": 0, "usd": prefill_usd, "note": "prefill"}], open(ledger, "w"))
            fake = FakeTransport(script)
            call, reserve = run.build_live(lambda: run.T4Budget(ledger=ledger), urlopen=fake)
            return call, reserve, fake, ledger

        entries = lambda ledger: json.load(open(ledger)) if os.path.exists(ledger) else []

        # C1, C2: normal reply through run_slot (production client, harness protocol)
        call, reserve, fake, ledger = setup(["ok"])
        ok, why = reserve(task, evidence)
        rec = harness.run_slot(task, "A", 1, call, None, evidence, policy)
        r = fake.requests[0]
        expected_user = harness.build_prompt(task, policy, evidence, task["teammate_compose"], 1, harness.MAX_REVISIONS)
        check("C1 request: POST to the Messages API with version header, 120 s timeout",
              r["url"] == run.API_URL and r["method"] == "POST" and r["timeout"] == 120
              and r["headers"].get("Anthropic-version") == run.API_VERSION
              and r["headers"].get("X-api-key") == FAKE_KEY, {k: v for k, v in r.items() if k != "body"} | {"headers": list(r["headers"])})
        b = r["body"]
        check("C1 body: model, temperature 1.0, max_tokens 3000, frozen system prompt, harness turn-1 prompt",
              b == {"model": "claude-sonnet-5-5", "max_tokens": 3000, "temperature": 1.0, "system": harness.SYSTEM,
                    "messages": [{"role": "user", "content": expected_user}]}
              and isinstance(b.get("temperature"), float), {k: b.get(k) for k in ("model", "max_tokens", "temperature")})
        e = entries(ledger)
        check("C2 normal reply: SHIP decided, 1 attempt, actual usage booked",
              rec["decision"] == "SHIP" and len(fake.requests) == 1 and len(e) == 1
              and e[0]["input_tokens"] == 2400 and e[0]["output_tokens"] == 40 and not e[0].get("unconfirmed")
              and abs(rec["usd"] - e[0]["usd"]) < 1e-9, (rec["decision"], e))

        # C3: timeout then success
        call, reserve, fake, ledger = setup(["timeout", "ok"])
        reserve(task, evidence)
        rec = harness.run_slot(task, "B", 1, call, lambda h, c: ("PASS", "TEST GATE (no engine)"), evidence, policy)
        e = entries(ledger)
        worst = run.attempt_worst_usd(harness.SYSTEM, fake.requests[0]["body"]["messages"][0]["content"])
        check("C3 timeout: retried with the identical request body",
              len(fake.requests) == 2 and fake.requests[0]["body"] == fake.requests[1]["body"])
        check("C3 timeout: worst case booked as unconfirmed spend, not $0",
              len(e) == 2 and e[0].get("unconfirmed") is True and abs(e[0]["usd"] - round(worst, 6)) < 1e-9
              and e[0]["usd"] > 0, e)
        check("C3 timeout: run completes; its spend includes the unconfirmed charge",
              rec["decision"] == "SHIP" and rec["transport_failures"] == 1
              and abs(rec["usd"] - (e[0]["usd"] + e[1]["usd"])) < 1e-6, (rec["decision"], rec["usd"]))
        call, reserve, fake, ledger = setup(["reset", "reset", "reset"])
        reserve(task, evidence)
        rec = harness.run_slot(task, "A", 2, call, None, evidence, policy)
        e = entries(ledger)
        check("C3 connection reset x3: incomplete after 3 attempts, 3 unconfirmed worst-case charges in ledger and run",
              rec["decision"] == "INCOMPLETE" and len(fake.requests) == 3 and len(e) == 3
              and all(x.get("unconfirmed") and x["usd"] > 0 for x in e)
              and abs(rec["usd"] - sum(x["usd"] for x in e)) < 1e-6, (rec["decision"], rec["usd"], len(e)))

        # C4: retryable HTTP 529 x3
        call, reserve, fake, ledger = setup([529, 529, 529])
        reserve(task, evidence)
        rec = harness.run_slot(task, "A", 3, call, None, evidence, policy)
        e = entries(ledger)
        check("C4 HTTP 529 x3: 3 attempts, $0 entries naming the status, run incomplete",
              rec["decision"] == "INCOMPLETE" and len(fake.requests) == 3 and len(e) == 3
              and all(x["usd"] == 0 and "HTTP 529" in x["note"] for x in e), (rec["decision"], e))

        # C5: non-retryable HTTP 400 through run_batch: 1 attempt, batch stops
        call, reserve, fake, ledger = setup([400])
        batch = os.path.join(tmp, "batch400")
        status = harness.run_batch(batch, call, lambda h, c: ("PASS", "TEST GATE (no engine)"), lambda t: evidence,
                                   reserve_fn=reserve, log=lambda m: None)
        slots = harness.load_slots(batch)
        check("C5 HTTP 400: 1 attempt, first slot incomplete, batch stopped before the next slot",
              status == "stopped" and len(fake.requests) == 1 and len(slots) == 1
              and slots[0]["decision"] == "INCOMPLETE" and "NonRetryableApiError" in slots[0]["error"],
              (status, len(fake.requests), len(slots)))
        e = entries(ledger)
        check("C5 HTTP 400: one $0 ledger entry naming the status", len(e) == 1 and e[0]["usd"] == 0 and "HTTP 400" in e[0]["note"], e)

        # C6: cap accounting
        call, reserve, fake, ledger = setup(["ok"])
        turn1 = harness.build_prompt(task, policy, evidence, task["teammate_compose"], 1, harness.MAX_REVISIONS,
                                     gate_out="x" * 4000)
        per = run.attempt_worst_usd(harness.SYSTEM, turn1 + "x" * 4000)
        ok, why = reserve(task, evidence)
        check("C6 slot reservation = 4 turns x 3 attempts x per-attempt worst case",
              ok and why == f"reserved ${12 * per:.4f}" and run.TURNS_PER_RUN * run.ATTEMPTS_PER_TURN == 12, why)
        call, reserve, fake, ledger = setup(["ok"], prefill_usd=5.0 - 12 * per + 0.01)
        ok, why = reserve(task, evidence)
        check("C6 day spend leaving less than the slot's retry-inclusive worst case: slot not started",
              not ok and "day cap $5.00" in why, why)
        call, reserve, fake, ledger = setup(["ok"], prefill_usd=4.995)
        reserve_ok, _ = reserve(task, evidence)
        rec = harness.run_slot(task, "A", 1, call, None, evidence, policy)
        check("C6 attempt whose worst case does not fit the day cap: refused before any request",
              rec["decision"] == "INCOMPLETE" and "BudgetRefused" in rec["error"] and len(fake.requests) == 0,
              (rec["decision"], rec["error"], len(fake.requests)))
        call, reserve, fake, ledger = setup(["timeout"] * 40, prefill_usd=4.5)
        reserve(task, evidence)
        attempts = 0
        refused = False
        for i in range(40):
            try:
                call(harness.SYSTEM, expected_user, f"t4 cap-test {i}")
            except harness.TransportError:
                attempts += 1
            except harness.BudgetRefused as e:
                refused = "day cap $5.00" in str(e)
                break
        booked = sum(x["usd"] for x in entries(ledger) if x.get("unconfirmed"))
        check("C6 repeated timeouts book worst-case charges until the $5 cap refuses further attempts",
              refused and 0 < attempts < 40 and 4.5 + booked <= 5.0 + 1e-9 and 4.5 + booked + per > 5.0 - 1e-9,
              (attempts, round(booked, 4)))

        # C7: key never written
        texts = []
        for root, _, files in os.walk(tmp):
            for f in files:
                texts.append(open(os.path.join(root, f), encoding="utf-8").read())
        check("C7 the API key appears in no ledger, slot record or error text", all(FAKE_KEY not in t for t in texts))
    finally:
        urllib.request.urlopen = real_urlopen
        if old_key is None:
            os.environ.pop("ANTHROPIC_API_KEY", None)
        else:
            os.environ["ANTHROPIC_API_KEY"] = old_key
        shutil.rmtree(tmp, ignore_errors=True)
    fails = results.count(False)
    print(f"client test: {len(results)} checks, {fails} failure(s); 0 network calls, 0 engine calls, 0 Relate calls")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
