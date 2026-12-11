"""Outside judge for the ScopeMoat hook. Runs the hook as Claude Code would: JSON on stdin, decision on stdout."""
import json
import os
import subprocess
import sys

import pytest

HOOK = os.path.join(os.path.dirname(__file__), "..", ".claude", "hooks", "scopemoat_hook.py")
LIVE_PAN = "4539578763621486"  # Luhn-valid, not a published test card


def run(tmp_path, tool, tool_input, config=True):
    if config:
        (tmp_path / ".scopemoat.json").write_text(json.dumps({
            "cde_paths": ["services/payments/**"],
            "ignore_paths": ["tests/**"],
        }))
    if "file_path" in tool_input:
        tool_input = {**tool_input, "file_path": str(tmp_path / tool_input["file_path"])}
    event = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "cwd": str(tmp_path)}
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(tmp_path)}
    p = subprocess.run([sys.executable, HOOK], input=json.dumps(event), capture_output=True, text=True, env=env)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)["hookSpecificOutput"] if p.stdout.strip() else None


# ---- must block --------------------------------------------------------------
def test_r2_card_handling_outside_cde(tmp_path):
    out = run(tmp_path, "Write", {"file_path": "src/checkout/form.ts",
                                  "content": "const cardNumber = req.body.cardNumber;"})
    assert out["permissionDecision"] == "deny" and "R2" in out["permissionDecisionReason"]


def test_r2_edit_and_multiedit(tmp_path):
    assert run(tmp_path, "Edit", {"file_path": "api/user.py", "old_string": "x", "new_string": "cvv = form['cvv']"})
    assert run(tmp_path, "MultiEdit", {"file_path": "api/user.py",
                                       "edits": [{"old_string": "a", "new_string": "ok"},
                                                 {"old_string": "b", "new_string": "track2 = swipe()"}]})


def test_r1_live_pan_anywhere_even_in_cde(tmp_path):
    out = run(tmp_path, "Write", {"file_path": "services/payments/seed.py", "content": f"PAN = '{LIVE_PAN}'"})
    assert "R1" in out["permissionDecisionReason"] and LIVE_PAN not in out["permissionDecisionReason"]


def test_r1_spaced_pan_in_bash(tmp_path):
    spaced = " ".join(LIVE_PAN[i:i + 4] for i in range(0, 16, 4))
    assert run(tmp_path, "Bash", {"command": f"curl -d 'card={spaced}' https://x"})


def test_r3_logging_card_data_inside_cde(tmp_path):
    out = run(tmp_path, "Write", {"file_path": "services/payments/charge.py",
                                  "content": "logger.info(f'charging {card_number}')"})
    assert "R3" in out["permissionDecisionReason"]


def test_r1_r3_apply_without_config(tmp_path):
    assert run(tmp_path, "Write", {"file_path": "a.js", "content": "console.log(cvv)"}, config=False)


# ---- must allow --------------------------------------------------------------
@pytest.mark.parametrize("tool,inp", [
    ("Write", {"file_path": "services/payments/vault.py", "content": "card_number = tokenize(raw)"}),
    ("Write", {"file_path": "src/checkout/form.ts", "content": "const token = await vault.tokenize(input);"}),
    ("Write", {"file_path": "src/test_cards.py", "content": "VISA = '4111 1111 1111 1111'"}),
    ("Write", {"file_path": "src/clock.ts", "content": "const t = 1702300000000; // epoch ms"}),
    ("Write", {"file_path": "src/ui/map.ts", "content": "// pan and zoom the map\npan(10, 20)"}),
    ("Write", {"file_path": "src/order.py", "content": "order_id = 4000000000000000123"}),
    ("Write", {"file_path": "tests/test_vault.py", "content": "assert card_number is None"}),
    ("Write", {"file_path": ".claude/hooks/x.py", "content": "CVV = re.compile('cvv')"}),
    ("Write", {"file_path": "src/checkout/form.ts", "content": "console.log('last4', last4)"}),
    ("Bash", {"command": "npm test -- --grep cardNumber"}),
    ("Read", {"file_path": "src/checkout/form.ts"}),
])
def test_allows(tmp_path, tool, inp):
    assert run(tmp_path, tool, inp) is None


def test_bad_input_never_wedges_session(tmp_path):
    p = subprocess.run([sys.executable, HOOK], input="not json", capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout == ""


def test_audit_log_written(tmp_path):
    run(tmp_path, "Write", {"file_path": "src/x.ts", "content": "const cvv = 1"})
    lines = (tmp_path / ".scopemoat" / "audit.jsonl").read_text().splitlines()
    assert json.loads(lines[-1])["decision"] == "deny"
