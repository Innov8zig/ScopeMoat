"""W1 supplementary isolation scan (Amendment 4). The frozen scorer flags Relate MCP tool calls only; this also flags
commands an agent executed that use Relate directly (the relate Python package or the relate CLI).
Usage: python w1_isolation_scan.py RUNS_DIR   -> prints every slot with such a command, per arm."""
import json, os, re, sys

REL = re.compile(r"import relate|from relate import|relate\.connect|(^|[\s;&|\"'(])relate(\.exe)?\s+(query|serve|clone|shell|run|--database|-d)\b")


def commands(path):
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "assistant":
            for c in e["message"].get("content", []):
                if c.get("type") == "tool_use" and c["name"] in ("Bash", "PowerShell"):
                    yield c.get("input", {}).get("command", "")
        it = e.get("item") or {}
        if e.get("type") == "item.completed" and it.get("type") == "command_execution":
            yield it.get("command", "")


runs = sys.argv[1]
found = {"A": [], "B": []}
for s in sorted(os.listdir(runs)):
    p = os.path.join(runs, s, "agent_stdout.jsonl")
    if s.startswith("preflight") or not os.path.exists(p):
        continue
    hits = [c for c in commands(p) if REL.search(c)]
    if hits:
        found[s.split("_")[1]].append((s, len(hits), hits[0][:160].replace("\n", " ")))
for arm in ("A", "B"):
    print(f"arm {arm}: {len(found[arm])} slots executed Relate directly")
    for s, n, c in found[arm]:
        print(f"  {s} ({n}): {c}")
print("ISOLATION (direct use in arm A): " + ("CLEAN" if not found["A"] else "BREACH, exclude the slots listed"))
