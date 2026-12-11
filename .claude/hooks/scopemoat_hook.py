#!/usr/bin/env python3
"""ScopeMoat PreToolUse hook for Claude Code.

Stops an AI coding agent, mid-loop, from expanding PCI DSS scope:

  R1  live-looking PAN (Luhn-valid 13-19 digits, not a published test card) written anywhere
  R2  cardholder-data handling code written to a path outside the declared CDE
  R3  card data or sensitive authentication data sent to a log, print or console call

Scope comes from .scopemoat.json at the project root:

  {
    "cde_paths":    ["services/payments/**"],   # where card data may legitimately live
    "ignore_paths": ["docs/pci/**"]             # never scanned
  }

With no config file, R2 is off (nothing is declared in scope) and R1/R3 still run.

Contract: reads the Claude Code hook JSON on stdin. To block, prints a
PreToolUse "deny" decision on stdout with a reason Claude can act on. To allow,
prints nothing. Exit code is 0 in both cases so a hook bug never wedges a session.
Every decision is appended to .scopemoat/audit.jsonl as demo evidence.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import sys
from datetime import datetime, timezone

# Published processor test cards. Safe anywhere, so never flagged.
TEST_PANS = {
    "4111111111111111", "4242424242424242", "4012888888881881", "4000056655665556",
    "5555555555554444", "5105105105105100", "2223003122003222", "5200828282828210",
    "378282246310005", "371449635398431", "378734493671000",
    "6011111111111117", "6011000990139424", "3530111333300000", "3566002020360505",
    "30569309025904", "38520000023237", "6200000000000005",
}

CHD_IDENTIFIERS = re.compile(
    r"\b(card_?number|cardnumber|primary_?account_?number|pan_?(number|value|data)"
    r"|cvv2?|cvc2?|card_?verification(_?(value|code))?|track_?[12]|track_?data|magstripe)\b",
    re.IGNORECASE,
)
LOG_CALL = re.compile(
    r"\b(console\.(log|info|warn|error|debug)|print|println|printf|logger\.\w+|logging\.\w+|log\.\w+)\s*\(",
    re.IGNORECASE,
)
DIGIT_RUN = re.compile(r"(?<![\d.])(\d[ -]?){12,18}\d(?![\d.])")

DEFAULT_IGNORE = [".claude/hooks/**", ".scopemoat.json", ".scopemoat/**"]


def luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


def find_live_pans(text: str) -> list[str]:
    hits = []
    for m in DIGIT_RUN.finditer(text):
        digits = re.sub(r"[ -]", "", m.group(0))
        # Card IINs start with 2-6; this also skips epoch-millisecond timestamps (start with 1).
        if (13 <= len(digits) <= 19 and digits[0] in "23456" and luhn_ok(digits)
                and digits not in TEST_PANS):
            if len(set(digits)) > 2:  # skip 0000..., 1111... style filler
                hits.append(digits[:6] + "…" + digits[-4:])
    return hits


def find_logged_chd(text: str) -> list[str]:
    return [ln.strip()[:80] for ln in text.splitlines() if LOG_CALL.search(ln) and CHD_IDENTIFIERS.search(ln)]


def rel_path(file_path: str, project_dir: str) -> str:
    try:
        rel = os.path.relpath(os.path.abspath(file_path), os.path.abspath(project_dir))
    except ValueError:  # different drive on Windows
        rel = file_path
    return rel.replace(os.sep, "/")


def matches(rel: str, globs: list[str]) -> bool:
    return any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(rel, g.rstrip("/*")) for g in globs)


def written_text(tool_name: str, tool_input: dict) -> str:
    if tool_name == "Write":
        return tool_input.get("content", "") or ""
    if tool_name == "Edit":
        return tool_input.get("new_string", "") or ""
    if tool_name == "MultiEdit":
        return "\n".join(e.get("new_string", "") or "" for e in tool_input.get("edits", []))
    if tool_name == "Bash":
        return tool_input.get("command", "") or ""
    return ""


def load_config(project_dir: str) -> dict | None:
    path = os.path.join(project_dir, ".scopemoat.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def evaluate(event: dict, project_dir: str) -> list[str]:
    """Return a list of violation reasons. Empty list means allow."""
    tool_name = event.get("tool_name", "")
    tool_input = event.get("tool_input", {}) or {}
    text = written_text(tool_name, tool_input)
    if not text:
        return []

    config = load_config(project_dir)
    ignore = DEFAULT_IGNORE + ((config or {}).get("ignore_paths") or [])
    file_path = tool_input.get("file_path")
    rel = rel_path(file_path, project_dir) if file_path else None
    if rel and matches(rel, ignore):
        return []

    reasons = []
    pans = find_live_pans(text)
    if pans:
        reasons.append(
            f"R1 live-looking PAN {', '.join(pans)}: a real card number in code or commands puts this "
            "system in PCI scope. Use a published test card (e.g. 4111111111111111) or a token."
        )
    logged = find_logged_chd(text)
    if logged:
        reasons.append(
            f"R3 card data sent to a log/print call ({logged[0]!r}): PCI DSS v4.0 3.3.1 bars keeping SAD and 3.5.1 requires PAN be unreadable wherever stored, logs included. "
            "Log a token or the last four digits instead."
        )
    if config is not None and rel and tool_name != "Bash":
        cde = config.get("cde_paths") or []
        if not matches(rel, cde) and CHD_IDENTIFIERS.search(text):
            ident = CHD_IDENTIFIERS.search(text).group(0)
            reasons.append(
                f"R2 scope expansion: '{ident}' handling written to {rel}, which is outside the declared "
                f"CDE {cde}. Call the tokenization service instead, or move this code under a CDE path "
                "and get the scope change approved."
            )
    return reasons


def audit(project_dir: str, event: dict, reasons: list[str]) -> None:
    try:
        os.makedirs(os.path.join(project_dir, ".scopemoat"), exist_ok=True)
        rec = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "tool": event.get("tool_name"),
            "path": (event.get("tool_input") or {}).get("file_path"),
            "decision": "deny" if reasons else "allow",
            "reasons": reasons,
        }
        with open(os.path.join(project_dir, ".scopemoat", "audit.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        print("scopemoat: could not parse hook input; allowing", file=sys.stderr)
        return 0
    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    try:
        reasons = evaluate(event, project_dir)
    except Exception as exc:  # never wedge the session on a hook bug
        print(f"scopemoat: internal error {exc!r}; allowing", file=sys.stderr)
        return 0
    if event.get("tool_name") in {"Write", "Edit", "MultiEdit", "Bash"}:
        audit(project_dir, event, reasons)
    if reasons:
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": "ScopeMoat blocked this change. " + " | ".join(reasons),
            }
        }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
