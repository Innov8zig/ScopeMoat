"""Minimal Anthropic Messages API client for T3 (standard library only; no new dependency).

The key is read only from the ANTHROPIC_API_KEY environment variable and is never printed, logged or
written anywhere. Every call goes through Budget.preflight first; usage is recorded after.
dry_run=True never touches the network or the key and records no spend.
"""
import json
import os
import urllib.error
import urllib.request

from t3.budget import Budget, BudgetExceeded  # noqa: F401  (re-exported for callers)

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
DEFAULT_MODEL = "claude-sonnet-5-5"


class ApiError(RuntimeError):
    pass


def _redact(text, key):
    return text.replace(key, "[redacted]") if key else text


def call(system, user, budget, model=DEFAULT_MODEL, max_tokens=4000, dry_run=False, canned=None, note=""):
    """Return (text, usage). usage = {"input_tokens", "output_tokens", "usd"}."""
    prompt_text = system + "\n" + user
    budget.preflight(model, prompt_text, max_tokens)  # refuses before any network use
    if dry_run:
        return (canned or ""), {"input_tokens": 0, "output_tokens": 0, "usd": 0.0, "dry_run": True}
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise ApiError("ANTHROPIC_API_KEY is not set (set it as a user environment variable; never in a file)")
    body = json.dumps({"model": model, "max_tokens": max_tokens, "system": system,
                       "messages": [{"role": "user", "content": user}]}).encode("utf-8")
    req = urllib.request.Request(API_URL, data=body, method="POST", headers={
        "x-api-key": key, "anthropic-version": API_VERSION, "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:500]
        raise ApiError(f"HTTP {e.code}: {_redact(detail, key)}") from None
    except urllib.error.URLError as e:
        raise ApiError(f"network error: {_redact(str(e.reason), key)}") from None
    usage = data.get("usage", {})
    it, ot = int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
    usd = budget.record(model, it, ot, note)
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    return text, {"input_tokens": it, "output_tokens": ot, "usd": usd}
