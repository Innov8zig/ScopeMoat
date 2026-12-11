"""Demo: feed the ScopeMoat hook the same JSON Claude Code sends when an agent tries to edit a file.
Run from the repo root:  python demo_block.py"""
import json, os, subprocess, sys, tempfile
HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".claude", "hooks", "scopemoat_hook.py")
proj = tempfile.mkdtemp()
json.dump({"cde_paths": ["services/payments/**"]}, open(os.path.join(proj, ".scopemoat.json"), "w"))
cases = [
    ("Agent edits checkout UI to read the raw card number", "src/checkout/form.ts", "const cardNumber = req.body.cardNumber;"),
    ("Agent adds a debug log inside the payment service", "services/payments/charge.py", "logger.info(f'charging {card_number}')"),
    ("Agent calls the tokenization service instead", "src/checkout/form.ts", "const token = await vault.tokenize(input);"),
]
print("ScopeMoat enforcement point: declared CDE = services/payments/**\n")
for label, path, code in cases:
    ev = {"hook_event_name": "PreToolUse", "tool_name": "Write",
          "tool_input": {"file_path": os.path.join(proj, path), "content": code}}
    out = subprocess.run([sys.executable, HOOK], input=json.dumps(ev), capture_output=True, text=True,
                         env={**os.environ, "CLAUDE_PROJECT_DIR": proj}).stdout
    print(f"> {label}\n  Write {path}\n  + {code}")
    if out.strip():
        r = json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
        print("  DENIED  " + r.replace("ScopeMoat blocked this change. ", "")[:150] + "...\n")
    else:
        print("  ALLOWED\n")
log = open(os.path.join(proj, ".scopemoat", "audit.jsonl")).read().splitlines()
print(f"Audit trail: {len(log)} decisions written to .scopemoat/audit.jsonl")
