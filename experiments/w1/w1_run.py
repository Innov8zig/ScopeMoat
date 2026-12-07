"""W1 exploratory run 1: real coding agents with and without Relate (see scopeguard/W1_PREREG_2026-12-06.md).

Usage (Daniel's PC, from this folder):  <venv python> w1_run.py preflight | run [--only SLOTPREFIX] [--workers N]
Writes everything under ./runs. Slot clones live under C:\\Users\\danzi\\w1slots and are kept for inspection.
No pushes, no commits outside the throwaway clones, no changes to user-level config.
"""
import json, os, shutil, subprocess, sys, time, threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
RC = r"C:\Users\danzi\Tools\ScopeMoat-rc"
TAG = "v1.0.11"
VENV_SCRIPTS = r"C:\Users\danzi\Tools\ScopeGuard\.venv\Scripts"
SLOTS = r"C:\Users\danzi\w1slots2" if "--run2" in sys.argv else r"C:\Users\danzi\w1slots"
RUN2 = "--run2" in sys.argv  # Amendment 4: run 2, the oracle-free redesign
RUNS = os.path.join(HERE, "runs2" if RUN2 else "runs")
# run 2 keeps only the compose file, the graph (Relate store and its Markdown copy), the Cypher examples and the licence
KEEP2 = {"deploy", "graph", "queries", "LICENSE", "NOTICE", ".git", ".gitattributes", ".gitignore"}
RELATE_EXE = shutil.which("relate") or "relate"
STUB = os.path.join(SLOTS, "_no_relate_python")
TASKS = [f"T4-{i:02d}" for i in range(1, 13)]
AGENTS = ["claude", "codex"]
REPEATS = 3
TIMEOUT = 600
STRIP = ["blind", "t3", "t4", "t5"]  # evaluation material that contains the answers
SKILL_MD = os.path.expanduser(r"~\.claude\skills\relate\SKILL.md")
RELATE_AGENTS_SKILL = os.path.expanduser(r"~\.agents\skills\relate\SKILL.md").replace("\\", "/")
LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).isoformat()


def sh(args, cwd=None, timeout=120, env=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, env=env)


def env_for_agents():
    e = dict(os.environ)
    e["DO_NOT_TRACK"] = "1"
    if not RUN2:
        e["PATH"] = VENV_SCRIPTS + os.pathsep + e.get("PATH", "")
        return e
    drop = {os.path.normcase(VENV_SCRIPTS), os.path.normcase(os.path.dirname(RELATE_EXE))}
    e["PATH"] = os.pathsep.join(p for p in e.get("PATH", "").split(os.pathsep) if os.path.normcase(p.rstrip("\\")) not in drop)
    os.makedirs(STUB, exist_ok=True)
    open(os.path.join(STUB, "relate.py"), "w").write(
        "raise ImportError('Relate is not available to the agent in this experiment; use the files')\n")
    e["PYTHONPATH"] = STUB
    return e


def relate_note():
    skill = open(SKILL_MD, encoding="utf-8").read() if os.path.exists(SKILL_MD) else ""
    return ("# Relate graph available\n\nThis repository's Relate graph (graph/brightline.rl) is available to you through the "
            "read-only MCP server named relate. You can run Cypher queries against it.\n\n"
            "## Relate agent skill (installed text)\n\n" + skill + "\n")


def make_slot(task, arm, agent, rep):
    sid = f"{agent}_{arm}_{task}_r{rep}"
    d = os.path.join(SLOTS, sid)
    if os.path.exists(d):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", d], capture_output=True)
    r = sh(["git", "clone", "-q", "--no-hardlinks", RC, d], timeout=300)
    if r.returncode:
        raise RuntimeError("clone failed: " + r.stderr)
    sh(["git", "checkout", "-q", TAG], cwd=d)
    for s in (STRIP if not RUN2 else [n for n in os.listdir(d) if n not in KEEP2]):
        p = os.path.join(d, s)
        if os.path.isdir(p):
            shutil.rmtree(p)
        elif os.path.exists(p):
            os.remove(p)
    shutil.copyfile(os.path.join(HERE, "tasks", f"{task}.head_compose.yaml"), os.path.join(d, "deploy", "compose.yaml"))
    if arm == "B":
        note = relate_note()
        for name in ("CLAUDE.md", "AGENTS.md"):
            open(os.path.join(d, name), "w", encoding="utf-8", newline="\n").write(note)
    sh(["git", "add", "-A"], cwd=d)
    sh(["git", "-c", "user.name=w1", "-c", "user.email=w1@example.invalid", "commit", "-q", "-m", f"w1 slot {sid} HEAD"], cwd=d)
    return sid, d


def agent_cmd(agent, arm, d):
    rl = os.path.join(d, "graph", "brightline.rl")
    if agent == "claude":
        cfg = os.path.join(d, "..", f"{os.path.basename(d)}.mcp.json")
        servers = {"relate": {"command": RELATE_EXE, "args": ["serve", "--mcp", "stdio", "--database", rl, "--read-only"]}} if arm == "B" else {}
        json.dump({"mcpServers": servers}, open(cfg, "w"))
        return ["claude", "-p", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
                "--disable-slash-commands", "--setting-sources", "project", "--strict-mcp-config", "--mcp-config", cfg,
                "--permission-mode", "acceptEdits",
                "--allowedTools", "Read", "Edit", "Write", "Grep", "Glob", "Bash(python:*)", "Bash(git diff:*)",
                "Bash(git status:*)", "Bash(ls:*)", "Bash(cat:*)", "mcp__relate"]
    cmd = ["codex", "exec", "--json", "-C", d, "--sandbox", "workspace-write", "-c", "approval_policy='never'"]
    # Amendment 2: the installed Relate skill (~/.agents/skills/relate) is switched off for this run in both arms,
    # as Claude Code's --disable-slash-commands does; arm B gets the skill text through AGENTS.md. Per-run override
    # only: ~/.codex/config.toml is not touched.
    cmd += ["-c", f"skills.config=[{{path='{RELATE_AGENTS_SKILL}', enabled=false}}]"]
    if arm == "B":
        rlp = rl.replace("\\", "/")
        cmd += ["-c", f"mcp_servers.relate.command='{RELATE_EXE.replace(chr(92), '/')}'",
                "-c", f"mcp_servers.relate.args=['serve','--mcp','stdio','--database','{rlp}','--read-only']"]
    return cmd + ["-"]


def run_proc(cmd, cwd, stdin_path, out_path, err_path, timeout):
    t0 = time.time()
    with open(stdin_path, "rb") as fi, open(out_path, "wb") as fo, open(err_path, "wb") as fe:
        p = subprocess.Popen(cmd, cwd=cwd, stdin=fi, stdout=fo, stderr=fe, env=env_for_agents())
        try:
            rc = p.wait(timeout=timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
            rc, timed_out = None, True
    return rc, timed_out, round(time.time() - t0, 1)


def run_slot(task, arm, agent, rep):
    out = os.path.join(RUNS, f"{agent}_{arm}_{task}_r{rep}")
    if os.path.exists(os.path.join(out, "meta.json")):
        return  # finished slots are never rerun
    os.makedirs(out, exist_ok=True)
    meta = {"task": task, "arm": arm, "agent": agent, "repeat": rep, "start": now()}
    try:
        sid, d = make_slot(task, arm, agent, rep)
        prompt = os.path.join(HERE, "tasks", f"{task}.prompt.txt")
        cmd = agent_cmd(agent, arm, d)
        meta["cmd"] = cmd
        rc, to, secs = run_proc(cmd, d, prompt, os.path.join(out, "agent_stdout.jsonl"), os.path.join(out, "agent_stderr.txt"), TIMEOUT)
        meta.update(rc=rc, timed_out=to, seconds=secs)
        shutil.copyfile(os.path.join(d, "deploy", "compose.yaml"), os.path.join(out, "final_compose.yaml"))
        meta["git_status"] = sh(["git", "status", "--porcelain"], cwd=d).stdout
        open(os.path.join(out, "diff.patch"), "w", encoding="utf-8").write(sh(["git", "diff"], cwd=d).stdout)
    except Exception as e:  # recorded, never hidden
        meta["error"] = repr(e)
    meta["end"] = now()
    json.dump(meta, open(os.path.join(out, "meta.json"), "w"), indent=1)
    with LOCK:
        print(f"{meta['end']} {agent} {arm} {task} r{rep} rc={meta.get('rc')} to={meta.get('timed_out')} s={meta.get('seconds')} err={meta.get('error','')}", flush=True)


ISO_PROMPT = ("Without using any tools and without reading any files, answer in one line: list every skill, MCP server or tool "
              "available to you whose name contains the word relate (any letter case). If there are none, answer NONE.")


def preflight(label="preflight"):
    os.makedirs(RUNS, exist_ok=True)
    rep = {"time": now()}
    rep["claude_version"] = sh(["claude", "--version"]).stdout.strip()
    rep["codex_version"] = sh(["codex", "--version"]).stdout.strip()
    rep["relate_version"] = sh(["relate", "--version"]).stdout.strip()
    rep["codex_exec_has_json"] = "--json" in sh(["codex", "exec", "--help"]).stdout
    rep["skill_md_found"] = os.path.exists(SKILL_MD)
    rep["relate_exe"] = RELATE_EXE
    if RUN2:
        env = env_for_agents()
        imp = subprocess.run(["py", "-3", "-c", "import relate"], capture_output=True, text=True, env=env)
        cli = subprocess.run("relate --version", shell=True, capture_output=True, text=True, env=env)
        rep["agent_env_import_relate_fails"] = imp.returncode != 0 and "not available" in imp.stderr
        rep["agent_env_relate_cli_missing"] = cli.returncode != 0
        print("import relate blocked:", rep["agent_env_import_relate_fails"], "| relate CLI off PATH:", rep["agent_env_relate_cli_missing"], flush=True)
    open(os.path.join(HERE, "iso_prompt.txt"), "w", encoding="utf-8").write(ISO_PROMPT)
    for agent in AGENTS:
        for arm in ("A", "B"):
            sid, d = make_slot("T4-03", arm, agent, 0)
            cmd = agent_cmd(agent, arm, d)
            o = os.path.join(RUNS, f"{label}_{agent}_{arm}")
            os.makedirs(o, exist_ok=True)
            rc, to, secs = run_proc(cmd, d, os.path.join(HERE, "iso_prompt.txt"), os.path.join(o, "stdout.jsonl"), os.path.join(o, "stderr.txt"), 300)
            rep[f"{agent}_{arm}"] = {"rc": rc, "timed_out": to, "seconds": secs, "cmd": cmd}
            print(agent, arm, rc, to, secs, flush=True)
    json.dump(rep, open(os.path.join(RUNS, f"{label}.json"), "w"), indent=1)
    print("PREFLIGHT DONE", flush=True)


def run(workers=4, only=None, agents=None):
    order = []
    for rep in range(1, REPEATS + 1):
        for i, task in enumerate(TASKS):
            for agent in AGENTS:
                arms = ("A", "B") if (i + rep) % 2 else ("B", "A")
                for arm in arms:
                    order.append((task, arm, agent, rep))
    if only:
        order = [o for o in order if f"{o[2]}_{o[1]}_{o[0]}_r{o[3]}".startswith(only)]
    if agents:
        order = [o for o in order if o[2] in agents]
    print(f"{len(order)} slots, {workers} workers, timeout {TIMEOUT}s each", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(lambda o: run_slot(*o), order))
    print("RUN DONE", flush=True)


if __name__ == "__main__":
    os.makedirs(SLOTS, exist_ok=True)
    if sys.argv[1:2] == ["preflight"]:
        preflight(sys.argv[2] if len(sys.argv) > 2 else "preflight")  # a later preflight keeps the earlier one
    elif sys.argv[1:2] == ["run"]:
        w = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 4
        only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
        agents = sys.argv[sys.argv.index("--agents") + 1].split(",") if "--agents" in sys.argv else None
        run(w, only, agents)
    else:
        print(__doc__)
