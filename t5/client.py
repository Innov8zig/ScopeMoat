"""Anthropic Messages API with tool use (standard library only). Spend goes through t3.budget, as in T3/T4.
dry_run uses a scripted model and never touches the network or the key."""
import json
import os
import urllib.error
import urllib.request

from t3.budget import Budget, BudgetExceeded  # noqa: F401

API_URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 12000  # amendment 5 (Dec 4): 4096 still truncated C01 arm A in pilot2 (thinking counts); amendment 1 raised 1500 to 4096


class ApiError(RuntimeError):
    pass


def post(body):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise ApiError("ANTHROPIC_API_KEY is not set")
    req = urllib.request.Request(API_URL, data=json.dumps(body).encode(), method="POST", headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise ApiError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:400].replace(key, '[redacted]')}") from None
    except urllib.error.URLError as e:
        raise ApiError(f"network error: {e.reason}") from None


def converse(system, user, tools, tool_fn, budget, note, max_turns=8, fake=None):
    """Run one conversation. Returns (final_text, turns, usage, transcript). The transcript records every
    stop_reason, so a reply cut off at the output cap is visible as such (stop_reason max_tokens)."""
    messages = [{"role": "user", "content": user}]
    transcript, usage = [], {"input_tokens": 0, "output_tokens": 0, "usd": 0.0}
    for turn in range(1, max_turns + 1):
        body = {"model": MODEL, "max_tokens": MAX_TOKENS, "system": system, "messages": messages}
        if tools:
            body["tools"] = tools
        budget.preflight(MODEL, system + json.dumps(messages), MAX_TOKENS)
        data = fake(body) if fake else post(body)
        u = data.get("usage", {})
        it, ot = int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0))
        usd = 0.0 if fake else budget.record(MODEL, it, ot, note)
        usage = {"input_tokens": usage["input_tokens"] + it, "output_tokens": usage["output_tokens"] + ot,
                 "usd": usage["usd"] + usd}
        content = data.get("content", [])
        transcript.append({"turn": turn, "content": content, "stop_reason": data.get("stop_reason")})
        messages.append({"role": "assistant", "content": content})
        calls = [b for b in content if b.get("type") == "tool_use"]
        if not calls or data.get("stop_reason") != "tool_use":
            return "".join(b.get("text", "") for b in content if b.get("type") == "text"), turn, usage, transcript
        results = []
        for c in calls:
            out = tool_fn(c.get("input", {}).get("query", ""))
            results.append({"type": "tool_result", "tool_use_id": c["id"], "content": out})
            transcript.append({"turn": turn, "tool_result": out[:2000]})
        if turn == max_turns - 1:
            results.append({"type": "text", "text": "This is your last turn: give your JSON answer now, without further tool calls."})
        messages.append({"role": "user", "content": results})
    return "", max_turns, usage, transcript
