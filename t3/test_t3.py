"""Offline tests for the T3 harness. No network, no API key, no spend.

    .\\.venv\\Scripts\\python.exe -m t3.test_t3
"""
import json
import os
import sys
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
          ["```yaml\n" + _SC["blocked_compose"].replace("  bi-dashboards:\n    image: brightline/bi:5.3\n    networks: [bi-net, orders-db-net]\n", "") + "```"], attempts=1)))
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
    from scopeguard import gate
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


def main():
    for n, ok, ev in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'} {n}\n       {ev}")
    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\nT3 harness tests: {len(RESULTS) - len(failed)}/{len(RESULTS)} pass (offline: no network, no key, no spend)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
