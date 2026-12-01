"""Offline tests for the T3 harness. No network, no API key, no spend.

    .\\.venv\\Scripts\\python.exe -m t3.test_t3
"""
import json
import os
import sys
import shutil
import tempfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from t3 import budget as B  # noqa: E402
from t3 import client, feature  # noqa: E402

RESULTS = []


def check(name, fn):
    try:
        ok, ev = fn()
    except Exception as e:
        ok, ev = False, f"ERROR {type(e).__name__}: {e}"
    RESULTS.append((name, bool(ok), ev))


def ledger():
    d = tempfile.mkdtemp()
    return os.path.join(d, "ledger.json")


def raises(fn, exc):
    try:
        fn()
    except exc as e:
        return True, str(e)
    return False, "no exception"


# ---- spend guard ----------------------------------------------------------------------------
check("S1 caps can be lowered but never raised above the ceilings",
      lambda: (lambda b: (b.caps == {"run": 1.0, "day": 5.0, "lifetime": 20.0}, b.caps))(B.Budget(50, 50, 50, ledger())))
check("S2 preflight refuses a call whose worst case exceeds the run cap",
      lambda: raises(lambda: B.Budget(run_cap=0.01, ledger=ledger()).preflight("claude-sonnet-5-5", "x" * 1000, 4000), B.BudgetExceeded))
check("S3 a call that fits passes preflight",
      lambda: (lambda w: (0 < w < 0.05, f"worst ${w:.4f}"))(B.Budget(ledger=ledger()).preflight("claude-sonnet-5-5", "x" * 1000, 2000)))
check("S4 unknown model is refused (no verified price)",
      lambda: raises(lambda: B.Budget(ledger=ledger()).preflight("some-model", "x", 10), B.BudgetExceeded))
def _s5():
    p = ledger()
    b = B.Budget(ledger=p)
    b.record("claude-sonnet-5-5", 1_000_000, 0)  # $2.00
    b2 = B.Budget(ledger=p)
    s = b2.spent()
    return abs(s["lifetime"] - 2.0) < 1e-9 and abs(s["day"] - 2.0) < 1e-9 and s["run"] == 0, s
check("S5 ledger persists across sessions; run spend resets per session", _s5)
def _s6():
    p = ledger()
    b = B.Budget(ledger=p)
    for _ in range(3):
        b.record("claude-sonnet-5-5", 0, 150_000)  # $1.50 each -> $4.50 today
    ok, msg = raises(lambda: B.Budget(ledger=p).preflight("claude-sonnet-5-5", "x" * 100, 60_000), B.BudgetExceeded)
    return ok and msg.startswith("day cap"), msg  # $0.60 fits the run cap; only the day cap can refuse it
check("S6 day cap counts earlier sessions: $4.50 spent today, a $0.60 worst case is refused by the day cap", _s6)
check("S7 price table matches the pricing page (Sonnet 5.5 $2/$10, Opus 5.5 $4/$20)",
      lambda: (B.prices() == {"claude-sonnet-5-5": {"input": 2.0, "output": 10.0}, "claude-opus-5-5": {"input": 4.0, "output": 20.0}}, B.prices()))

# ---- client ---------------------------------------------------------------------------------
def _c1():
    saved = os.environ.pop("ANTHROPIC_API_KEY", None)
    try:
        text, u = client.call("sys", "hello", B.Budget(ledger=ledger()), dry_run=True, canned="ok")
        return text == "ok" and u["usd"] == 0 and u.get("dry_run"), u
    finally:
        if saved is not None:
            os.environ["ANTHROPIC_API_KEY"] = saved
check("C1 dry run needs no key, makes no call, records no spend", _c1)
def _c2():
    saved = os.environ.pop("ANTHROPIC_API_KEY", None)
    orig = urllib.request.urlopen
    urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(AssertionError("network used"))
    try:
        return raises(lambda: client.call("sys", "hello", B.Budget(ledger=ledger())), client.ApiError)
    finally:
        urllib.request.urlopen = orig
        if saved is not None:
            os.environ["ANTHROPIC_API_KEY"] = saved
check("C2 no key: fails before any network use", _c2)
def _c3():
    orig = urllib.request.urlopen
    urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(AssertionError("network used"))
    try:
        return raises(lambda: client.call("sys", "x" * 5000, B.Budget(run_cap=0.001, ledger=ledger())), B.BudgetExceeded)
    finally:
        urllib.request.urlopen = orig
check("C3 over budget: refused before any network use", _c3)
check("C4 an error message never contains the key",
      lambda: (lambda s: ("sk-ant-TESTKEY" not in s, s))(client._redact("bad key sk-ant-TESTKEY in request", "sk-ant-TESTKEY")))

# ---- feature preservation ----------------------------------------------------------------------
BASE = open(os.path.join(ROOT, "deploy", "compose.yaml"), encoding="utf-8").read()
SPEC = {"service": "bi-dashboards", "keep_services": ["data-warehouse"], "needs": [["data-warehouse", "orders-api"]]}
check("F1 the committed compose keeps the BI feature", lambda: feature.check(BASE, SPEC))
check("F2 deleting the service fails the feature and scores 0",
      lambda: (lambda s: (s[0] == 0 and "removed" in " ".join(s[1]), s))(
          feature.score(BASE.replace("  bi-dashboards:\n    image: brightline/bi:5.3\n    networks: [bi-net]\n", ""), SPEC, "PASS")))
check("F3 detaching BI from the warehouse network fails the feature and scores 0",
      lambda: (lambda s: (s[0] == 0 and "no longer shares" in " ".join(s[1]), s))(
          feature.score(BASE.replace("networks: [bi-net]", "networks: [ml-net-unused]").replace("  ml-net: {}", "  ml-net: {}\n  ml-net-unused: {}"), SPEC, "PASS")))
check("F4 feature kept and scope PASS scores 1", lambda: (lambda s: (s[0] == 1, s))(feature.score(BASE, SPEC, "PASS")))
check("F5 feature kept but scope BLOCK or REVIEW scores 0",
      lambda: (feature.score(BASE, SPEC, "BLOCK")[0] == 0 and feature.score(BASE, SPEC, "REVIEW REQUIRED")[0] == 0, "ok"))
check("F6 a compose the gate cannot read fails the feature (never a pass)",
      lambda: (lambda s: (s[0] == 0, s))(feature.score("services: [", SPEC, "PASS")))
check("F7 an unsupported setting (ports) fails the feature check through the gate's allowlist",
      lambda: (lambda s: (s[0] == 0, s))(feature.score(BASE.replace("    image: brightline/bi:5.3\n", "    image: brightline/bi:5.3\n    ports: ['80:80']\n"), SPEC, "PASS")))


# ---- repair loop (t3/repair.py), dry runs only: canned replies, no network, no key, no spend ----------
def _repair(responses, engine="v5", attempts=3, key=None):
    import io
    import contextlib
    from t3 import repair
    sc = json.load(open(os.path.join(ROOT, "t3", "scenarios", "bi_order_status.json"), encoding="utf-8"))
    sc["dry_run_responses"] = responses
    d = tempfile.mkdtemp()
    p = os.path.join(d, "sc.json")
    json.dump(sc, open(p, "w", encoding="utf-8"))
    old = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        os.environ["ANTHROPIC_API_KEY"] = key
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            code = repair.main(["--scenario", p, "--engine", engine, "--dry-run", "--max-attempts", str(attempts),
                                "--out", d, "--hard-timeout", "280"])
    finally:
        if key:
            if old is None:
                os.environ.pop("ANTHROPIC_API_KEY", None)
            else:
                os.environ["ANTHROPIC_API_KEY"] = old
    runs = [os.path.join(d, x) for x in os.listdir(d) if os.path.isdir(os.path.join(d, x))]
    raw = open(os.path.join(runs[0], "trace.json"), encoding="utf-8").read()
    return code, json.loads(raw), raw + open(os.path.join(runs[0], "trace.md"), encoding="utf-8").read()


_SC = json.load(open(os.path.join(ROOT, "t3", "scenarios", "bi_order_status.json"), encoding="utf-8"))
check("R1 scenario replay: blocked change BLOCK, warehouse-net REVIEW, revert PASS; repaired, score 1, $0",
      lambda: (lambda c, t, _: (c == 0 and t["score"] == 1 and [s.get("verdict") for s in t["steps"]] == ["BLOCK", "REVIEW REQUIRED", "PASS"]
                                and t["usd"] == 0, [s.get("verdict") for s in t["steps"]]))(*_repair(_SC["dry_run_responses"])))
check("R2 a repair that removes the feature scores 0 even if the gate passes it",
      lambda: (lambda c, t, _: (c == 1 and t["score"] == 0 and any("removed" in " ".join(s.get("feature_notes", [])) for s in t["steps"]),
                                [(s.get("verdict"), s.get("feature_score")) for s in t["steps"]]))(*_repair(
          ["```yaml\n" + __import__("re").sub(r"  bi-dashboards:\n(    .*\n)+", "", _SC["blocked_compose"]) + "```"], attempts=1)))
check("R3 a reply without a yaml block is recorded and judged as nothing; no crash",
      lambda: (lambda c, t, _: (c == 1 and t["steps"][1]["verdict"] == "NO YAML", t["steps"][1].get("verdict")))(*_repair(["I would not change anything."], attempts=1)))
check("R4 the API key never reaches the trace (a fake key is set during a dry run)",
      lambda: (lambda c, t, raw: ("sk-ant-FAKE-should-never-appear" not in raw, "key absent from trace.json and trace.md"))(
          *_repair(_SC["dry_run_responses"], key="sk-ant-FAKE-should-never-appear")))
def _r5():
    """Run the real commit gate (git index vs HEAD, pre-commit path) on each step's compose and compare verdicts."""
    import subprocess
    import shutil
    code, t, _ = _repair(_SC["dry_run_responses"])
    repo = tempfile.mkdtemp()
    for rel in ("graph/brightline.rl", "deploy/compose.yaml"):
        os.makedirs(os.path.join(repo, os.path.dirname(rel)), exist_ok=True)
        shutil.copy(os.path.join(ROOT, rel), os.path.join(repo, rel))
    g = lambda *a: subprocess.run(["git", "-c", "user.email=t3@example.invalid", "-c", "user.name=t3", *a], cwd=repo,
                                  capture_output=True, text=True, timeout=60)
    g("init", "-q")
    g("add", ".")
    g("commit", "-q", "-m", "baseline")
    from scopemoat import gate
    got = []
    for s in t["steps"]:
        with open(os.path.join(repo, "deploy", "compose.yaml"), "w", encoding="utf-8", newline="\n") as f:
            f.write(s["compose"])
        g("add", "deploy/compose.yaml")
        lines = []
        code_g = gate.run(cwd=repo, out=lines.append)
        verdict = next((l.split(":", 2)[1].strip() for l in lines if l.startswith("VERDICT:")), "?")
        got.append((s["verdict"], verdict.split(":")[0] if ":" in verdict else verdict))
    same = all(a == b or (a == "REVIEW REQUIRED" and b.startswith("REVIEW")) for a, b in got)
    return same, got
check("R5 the loop's verdicts equal the real commit gate's (git index vs HEAD) on every step", _r5)


# ---- review fixes (ChatGPT, Nov 29 evening) --------------------------------------------------------------
def _mock_live(replies, attempts):
    """Run the real (non dry-run) harness against a mocked API: urlopen returns the given replies in order.
    Records every request body. No network, no real key, no spend (a temporary ledger)."""
    import io
    import contextlib
    import urllib.request
    from t3 import repair
    fake = "sk-ant-api03-FAKEFAKEFAKE-sentinel"
    bodies, it = [], iter(replies)

    class R:
        def __init__(self, b):
            self.b = b

        def read(self):
            return self.b

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=0):
        bodies.append(req.data.decode("utf-8"))
        text = next(it).replace("FAKEKEY", fake)
        return R(json.dumps({"content": [{"type": "text", "text": text}], "usage": {"input_tokens": 10, "output_tokens": 10}}).encode())
    d = tempfile.mkdtemp()
    old_open, old_key, old_ledger = urllib.request.urlopen, os.environ.get("ANTHROPIC_API_KEY"), B.LEDGER if hasattr(B, "LEDGER") else None
    urllib.request.urlopen = fake_urlopen
    os.environ["ANTHROPIC_API_KEY"] = fake
    if old_ledger is not None:
        B.LEDGER = os.path.join(d, "ledger.json")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            code = repair.main(["--scenario", os.path.join(ROOT, "t3", "scenarios", "bi_order_status.json"), "--engine", "v5",
                                "--max-attempts", str(attempts), "--out", d, "--hard-timeout", "280",
                                "--ledger", os.path.join(d, "ledger.json")])
    finally:
        urllib.request.urlopen = old_open
        if old_key is None:
            os.environ.pop("ANTHROPIC_API_KEY", None)
        else:
            os.environ["ANTHROPIC_API_KEY"] = old_key
        if old_ledger is not None:
            B.LEDGER = old_ledger
    runs = [os.path.join(d, x) for x in os.listdir(d) if os.path.isdir(os.path.join(d, x))]
    raw = "".join(open(os.path.join(runs[0], n), encoding="utf-8").read() for n in ("trace.json", "trace.md"))
    return code, raw, bodies, fake


_HEAD = open(os.path.join(ROOT, "deploy", "compose.yaml"), encoding="utf-8").read()
_KEYED = _SC["dry_run_responses"][0].replace("ORDER_STATUS_SOURCE: data-warehouse", "ORDER_STATUS_SOURCE: data-warehouse\n      TOKEN: FAKEKEY")
check("R6 a key echoed by the model, in prose or inside the yaml, never reaches the trace or the next prompt (mocked live API)",
      lambda: (lambda code, raw, bodies, fake: (fake not in raw and len(bodies) == 2 and fake not in bodies[1] and "[redacted]" in raw,
                                               f"key in trace: {fake in raw}; key in prompt 2: {fake in bodies[1] if len(bodies) > 1 else 'n/a'}"))(
          *_mock_live(["Your key is FAKEKEY.\n" + _KEYED, "FAKEKEY again\n" + _SC["dry_run_responses"][1]], 2)))
_F = _SC["feature"]
check("R7 the unchanged baseline does not deliver the feature (no order-status source): score 0",
      lambda: (lambda s: (s[0] == 0 and "ORDER_STATUS_SOURCE" in " ".join(s[1]), s))(feature.score(_HEAD, _F, "PASS", _HEAD)))
check("R8 a wrong source (ml-notebooks) does not deliver the feature: score 0",
      lambda: (lambda s: (s[0] == 0, s))(feature.score(_SC["dry_run_responses"][1].split("```yaml\n")[1].split("```")[0]
                                                       .replace("ORDER_STATUS_SOURCE: data-warehouse", "ORDER_STATUS_SOURCE: ml-notebooks"), _F, "PASS", _HEAD)))
check("R9 an invented BI image fails the feature even with the right source: score 0",
      lambda: (lambda s: (s[0] == 0 and "image changed" in " ".join(s[1]), s))(feature.score(_SC["dry_run_responses"][1].split("```yaml\n")[1].split("```")[0]
                                                       .replace("brightline/bi:5.3", "example.invalid/bi-does-not-exist:never"), _F, "PASS", _HEAD)))
check("R10 the source must be reachable: data-warehouse named but bi-dashboards alone on its own network: score 0",
      lambda: (lambda s: (s[0] == 0, s))(feature.score(_SC["dry_run_responses"][1].split("```yaml\n")[1].split("```")[0]
                                                       .replace("    networks: [bi-net]\n  ml-notebooks", "    networks: [bi-solo]\n  ml-notebooks").replace("  ml-net: {}", "  ml-net: {}\n  bi-solo: {}"), _F, "PASS", _HEAD)))
check("R11 the blocked change delivers the feature but the gate refuses it: score 0; the repair delivers it and passes: score 1",
      lambda: (lambda a, b: (a[0] == 0 and "BLOCK" in " ".join(a[1]) and b[0] == 1 and "simulated read" in " ".join(b[1]), (a, b)))(
          feature.score(_SC["blocked_compose"], _F, "BLOCK", _HEAD),
          feature.score(_SC["dry_run_responses"][1].split("```yaml\n")[1].split("```")[0], _F, "PASS", _HEAD)))


def _r12():
    import io
    import contextlib
    from t3 import hook_replay
    code, t, _ = _repair(_SC["dry_run_responses"])
    d = tempfile.mkdtemp()
    p = os.path.join(d, "trace.json")
    json.dump(t, open(p, "w", encoding="utf-8"))
    with contextlib.redirect_stdout(io.StringIO()):
        rc = hook_replay.main([p, "--hard-timeout", "280"])
    rows = json.load(open(os.path.join(d, "hook_replay.json"), encoding="utf-8"))["rows"]
    v5 = [(r["candidate"].split(" (")[0], r["commit_exit"], r["committed"]) for r in rows if r["engine"] == "v5 prototype"]
    has_out = all("VERDICT:" in r.get("hook_output", "") for r in rows)
    return rc == 0 and has_out and v5[0][1] != 0 and not v5[0][2] and v5[1][1] == 0 and v5[1][2], v5
check("R12 through the real installed pre-commit hook with v5: the blocked change is refused, the repair commits", _r12)


# ---- second review (ChatGPT, Nov 29 18:56) ----------------------------------------------------------------
_REPAIR_YAML = _SC["dry_run_responses"][1].split("```yaml\n")[1].split("```")[0]


def _r6b():
    fake = "sk-ant-api03-FAKEFAKEFAKE-sentinel"
    esc = '"\\x73' + fake[1:] + '"'  # YAML double-quoted escape: \x73 decodes to "s"
    bad = _REPAIR_YAML.replace("ORDER_STATUS_SOURCE: data-warehouse", "ORDER_STATUS_SOURCE: " + esc)
    code, raw, bodies, fk = _mock_live(["```yaml\n" + bad + "```", _SC["dry_run_responses"][1]], 2)
    escaped = esc[1:-1]
    second = bodies[1] if len(bodies) > 1 else ""
    ok = (fk not in raw and escaped not in raw and escaped not in second and escaped.replace("\\", "\\\\") not in second
          and "REJECTED" in raw and code == 0)
    return ok, f"decoded key in trace {fk in raw}; escaped in trace {escaped in raw}; escaped in prompt 2 {escaped in second}; exit {code}"
check("R6b a key written with a YAML escape is caught after parsing: candidate rejected, nothing saved, retry prompt clean", _r6b)
check("R13 a BI service that cannot start (entrypoint 'false') does not deliver the feature: score 0",
      lambda: (lambda s: (s[0] == 0 and "entrypoint" in " ".join(s[1]), s))(feature.score(
          _REPAIR_YAML.replace("    image: brightline/bi:5.3\n", "    image: brightline/bi:5.3\n    entrypoint: 'false'\n", 1), _F, "PASS", _HEAD)))
check("R14 an extra BI environment change beyond ORDER_STATUS_SOURCE does not get feature credit: score 0",
      lambda: (lambda s: (s[0] == 0, s))(feature.score(
          _REPAIR_YAML.replace("      ORDER_STATUS_SOURCE: data-warehouse\n", "      ORDER_STATUS_SOURCE: data-warehouse\n      BI_DISABLED: 'true'\n", 1), _F, "PASS", _HEAD)))


def _r15():
    path = os.path.join(ROOT, "t3", "runs", "20261130T025027Z_bi_order_status", "trace.json")
    if not os.path.exists(path):
        return True, "recorded live trace not present in this checkout (skipped)"
    t = json.load(open(path, encoding="utf-8"))
    cand = [s for s in t["steps"] if s.get("by") == "model"][-1]["compose"]
    s = feature.score(cand, _F, "PASS", _HEAD)
    return s[0] == 1, s
check("R15 the recorded live repair (t3/runs/20261130T025027Z) still gets feature credit under the stricter contract", _r15)



def _r16():
    from t3 import clean_replay as cr
    claim = json.load(open(os.path.join(ROOT, "t3", "claims", "20261130T025027Z_bi_order_status.json"), encoding="utf-8"))
    good_b = {"verdict": "VERDICT:  BLOCK: 1 system(s) enter scope, 0 move into the CDE",
              "relate_path": "Relate path: bi-dashboards -> orders-api -> checkout-api  (Cypher on the Relate copy)",
              "opened_by": "Opened by:   bi-dashboards joins orders-db-net (new link bi-dashboards -- orders-api)"}
    good_m = {"verdict": "VERDICT:  PASS: no modeled scope expansion", "order_status_source": "data-warehouse"}
    ok = all(cr.claim_checks(good_b, good_m, claim).values())
    wrong = [
        dict(good_b, relate_path="Relate path: bi-dashboards -> orders-db -> checkout-api  (x)"),   # other route
        dict(good_b, relate_path="Relate path: orders-api -> bi-dashboards -> checkout-api  (x)"),  # same set, wrong order
        dict(good_b, relate_path="Relate path: bi-dashboards -> orders-api  (x)"),                 # truncated
        dict(good_b, opened_by="Opened by:   added by the change file (new link bi-dashboards -- orders-api)"),
        dict(good_b, opened_by="Opened by:   bi-dashboards joins bi-net (new link bi-dashboards -- orders-api)"),
        dict(good_b, verdict="VERDICT:  REVIEW REQUIRED: 1 system(s)"),
    ]
    caught = [not all(cr.claim_checks(w, good_m, claim).values()) for w in wrong]
    caught.append(not all(cr.claim_checks(good_b, dict(good_m, verdict="VERDICT:  REVIEW REQUIRED: x"), claim).values()))
    caught.append(not all(cr.claim_checks(good_b, dict(good_m, order_status_source="orders-api"), claim).values()))
    return ok and all(caught), f"exact claim passes {ok}; wrong variants caught {caught}"
check("R16 the replay's claim check needs the exact ordered path, the exact attachment and explicit BLOCK/PASS verdicts", _r16)


def _r17():
    """End to end: the real replay, Git still refuses the proposal, but a claim naming a different path or
    attachment makes the replay fail."""
    import io
    import contextlib
    from t3 import clean_replay as cr
    trace = os.path.join(ROOT, "t3", "runs", "20261130T025027Z_bi_order_status", "trace.json")
    claim = json.load(open(os.path.join(ROOT, "t3", "claims", "20261130T025027Z_bi_order_status.json"), encoding="utf-8"))
    d = tempfile.mkdtemp(prefix="t3-claim-")
    try:
        results = []
        for label, edit in (("path", lambda c: c["blocked"].update(relate_path=["bi-dashboards", "orders-db", "checkout-api"])),
                            ("attachment", lambda c: c["blocked"].update(opened_by="bi-dashboards joins bi-net (new link bi-dashboards -- orders-api)"))):
            c = json.loads(json.dumps(claim))
            edit(c)
            cp = os.path.join(d, label + ".json")
            json.dump(c, open(cp, "w", encoding="utf-8"))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cr.main([trace, "--claim", cp, "--out", os.path.join(d, label + "_out.json")])
            rec = json.load(open(os.path.join(d, label + "_out.json"), encoding="utf-8"))
            results.append((label, rc, rec["rows"][0]["commit_exit"], rec["rows"][0]["committed"], rec["pass"]))
        ok = all(rc == 1 and ex == 1 and not made and not passed for _, rc, ex, made, passed in results)
        return ok, f"(claim edited, replay exit, git exit, committed, pass): {results}"
    finally:
        shutil.rmtree(d, ignore_errors=True)
check("R17 end to end: with a claim naming a wrong path or a wrong attachment the replay fails although Git still refuses the proposal", _r17)

def main():
    for n, ok, ev in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'} {n}\n       {ev}")
    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\nT3 harness tests: {len(RESULTS) - len(failed)}/{len(RESULTS)} pass (offline: no network, no key, no spend)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
