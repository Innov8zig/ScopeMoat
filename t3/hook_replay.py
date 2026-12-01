"""Replay a T3 trace through the real installed pre-commit hook.

For the scenario's blocked change and the model's final candidate from a trace, this makes a temporary git
repo holding graph/brightline.rl, deploy/compose.yaml at HEAD and blind/v5, installs the ScopeMoat hook
(`python -m scopemoat install-hook`) and runs a real `git commit` for each candidate, once with the committed
engine and once with the v5 prototype selected through SCOPEMOAT_ENGINE_PATCH. It records each commit's exit
code, the hook's VERDICT and Engine lines, and the feature contract result (t3/feature.py; a simulation of the
documented BI wiring, not a container run).

    .\\.venv\\Scripts\\python.exe -m t3.hook_replay t3\\runs\\<run>\\trace.json

Writes hook_replay.json next to the trace. Exit 0 only if, with v5, the blocked change is refused (hook exit 1,
commit not made) and the model's candidate commits (exit 0) with the feature contract met. A watchdog ends the
run after --hard-timeout seconds (default 300).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from t3 import feature  # noqa: E402

GIT_ID = ["-c", "user.name=ScopeMoat Replay", "-c", "user.email=replay@example.invalid", "-c", "commit.gpgsign=false"]


def watchdog(seconds):
    def fire():
        print(f"HARD TIMEOUT: {seconds} s reached; stopping", flush=True)
        os._exit(124)
    t = threading.Timer(seconds, fire)
    t.daemon = True
    t.start()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("trace")
    ap.add_argument("--hard-timeout", type=int, default=300)
    args = ap.parse_args(argv)
    watchdog(args.hard_timeout)
    with open(args.trace, encoding="utf-8") as f:
        t = json.load(f)
    with open(os.path.join(ROOT, "t3", "scenarios", t["scenario"] + ".json"), encoding="utf-8") as f:
        sc = json.load(f)
    with open(os.path.join(ROOT, "deploy", "compose.yaml"), encoding="utf-8") as f:
        head = f.read()
    final = [s for s in t["steps"] if s.get("by") == "model" and s.get("compose")]
    if not final:
        print("trace has no model candidate to replay")
        return 1
    candidates = [("blocked change (trace attempt 0)", t["steps"][0]["compose"]),
                  (f"model candidate (attempt {final[-1]['attempt']})", final[-1]["compose"])]

    repo = tempfile.mkdtemp(prefix="scopemoat-replay-")
    rows = []
    try:
        for rel in ("graph/brightline.rl", "deploy/compose.yaml", ".gitattributes"):
            src = os.path.join(ROOT, rel)
            if os.path.exists(src):
                os.makedirs(os.path.join(repo, os.path.dirname(rel) or "."), exist_ok=True)
                shutil.copy(src, os.path.join(repo, rel))
        shutil.copytree(os.path.join(ROOT, "blind", "v5"), os.path.join(repo, "blind", "v5"))
        env = dict(os.environ, PYTHONPATH=ROOT)
        env.pop("SCOPEMOAT_ENGINE_PATCH", None)
        env.pop("SCOPEGUARD_ENGINE_PATCH", None)  # pre-rename name

        def git(*a, extra=None):
            e = dict(env, **(extra or {}))
            return subprocess.run(["git", *GIT_ID, *a], cwd=repo, capture_output=True, text=True, encoding="utf-8",
                                  env=e, timeout=200)
        git("init", "-q")
        git("config", "core.hooksPath", ".git/hooks")
        git("add", "-A")
        git("commit", "-q", "--no-verify", "-m", "baseline")
        inst = subprocess.run([sys.executable, "-m", "scopemoat", "install-hook"], cwd=repo, capture_output=True,
                              text=True, env=env, timeout=60)
        if inst.returncode != 0:
            print(f"install-hook failed: {inst.stdout}{inst.stderr}")
            return 1
        base = git("rev-parse", "HEAD").stdout.strip()
        for engine, extra in (("committed engine", None),
                              ("v5 prototype", {"SCOPEMOAT_ENGINE_PATCH": os.path.join("blind", "v5", "proto_v5.py")})):
            for label, text in candidates:
                with open(os.path.join(repo, "deploy", "compose.yaml"), "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
                git("add", "deploy/compose.yaml")
                r = git("commit", "-m", f"{label} ({engine})", extra=extra)
                out = r.stdout + r.stderr
                verdict = next((l for l in out.splitlines() if l.startswith("VERDICT:")), "(no verdict line)")
                eng = next((l for l in out.splitlines() if l.startswith("Engine:")), "(no engine line)")
                made = git("rev-parse", "HEAD").stdout.strip() != base
                ok_c, notes = feature.contract(text, head, sc["feature"]) if sc["feature"].get("contract") else (None, [])
                env_error = verdict == "(no verdict line)"
                rows.append({"engine": engine, "candidate": label, "commit_exit": r.returncode, "committed": made,
                             "verdict": verdict, "engine_line": eng, "feature_contract": ok_c, "feature_notes": notes,
                             "environment_error": env_error,
                             "hook_output": out[-4000:]})  # kept so a hook that never ran ScopeMoat is visible
                print(f"{engine:17} | {label:28} | git commit exit {r.returncode} ({'committed' if made else 'refused'}) | "
                      f"{verdict.replace('VERDICT:  ', '')[:60]} | feature {'delivered' if ok_c else 'NOT delivered'}", flush=True)
                git("reset", "-q", "--hard", base)
    finally:
        shutil.rmtree(repo, ignore_errors=True)
    if any(r["environment_error"] for r in rows):
        print("ENVIRONMENT ERROR: at least one commit produced no ScopeMoat verdict (the hook did not run it); "
              "see hook_output in hook_replay.json", flush=True)
    v5 = {r["candidate"]: r for r in rows if r["engine"] == "v5 prototype"}
    blocked, model = v5[candidates[0][0]], v5[candidates[1][0]]
    ok = (not any(r["environment_error"] for r in rows) and blocked["commit_exit"] != 0 and not blocked["committed"] and "BLOCK" in blocked["verdict"]
          and model["commit_exit"] == 0 and model["committed"] and model["feature_contract"])
    result = {"trace": os.path.relpath(args.trace, ROOT), "trace_repo_head": t.get("repo_head"), "rows": rows, "pass": ok}
    out_path = os.path.join(os.path.dirname(os.path.abspath(args.trace)), "hook_replay.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(f"Hook replay: {'PASS' if ok else 'FAIL'} (v5 refuses the blocked change and commits the model's candidate "
          f"with the feature delivered). Written to {os.path.relpath(out_path, ROOT)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
