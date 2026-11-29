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


def main():
    for n, ok, ev in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'} {n}\n       {ev}")
    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\nT3 harness tests: {len(RESULTS) - len(failed)}/{len(RESULTS)} pass (offline: no network, no key, no spend)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
