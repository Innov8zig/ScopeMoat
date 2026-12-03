"""Clean-checkout replay: the default hook, no engine override, on a fresh clone of a commit.

    .\\.venv\\Scripts\\python.exe -m t3.clean_replay t3\\runs\\<run>\\trace.json [--ref HEAD] [--out PATH]

Clones this repository at --ref (default HEAD) into a temporary folder, so only committed files are used.
Removes SCOPEMOAT_ENGINE_PATCH, the pre-rename SCOPEGUARD_ENGINE_PATCH and PYTHONPATH from the environment, installs the clone's own pre-commit hook
(python -m scopemoat install-hook, run inside the clone) and runs a real git commit for the trace's blocked
change and for the model's final candidate. Nothing is pushed; the clone is deleted afterwards.

PASS only if: every verdict names the committed engine with the v5 rules (no override), the blocked change is
refused (exit 1, no commit, BLOCK) and the candidate commits (exit 0) with the feature contract met
(t3/feature.py; a simulation of the documented BI wiring, not a container run).
Judge checks printed and recorded for each run: the refused change shows Relate's path and the staged attachment
that opened it; the accepted repair's diff and order-status source; the simulated feature read; and that the run
left the checkout's tracked files unchanged (git status before and after).
Writes clean_replay.json to --out (default replay_out/<run>/clean_replay.json, git-ignored), never next to the trace,
so committed run records are not touched. A watchdog ends the run after --hard-timeout seconds (default 300).
"""
import argparse
import difflib
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scopemoat import compose  # noqa: E402
from t3 import feature  # noqa: E402
from t3.hook_replay import GIT_ID, watchdog  # noqa: E402

DEFAULT_ENGINE = "Engine:   scopemoat/engine.py (committed; rules v5: scopemoat/rules_v5.py sha256 "
# A replay of a commit from before the rename runs that commit's own code, which prints the old package name.
DEFAULT_ENGINE_PRE_RENAME = "Engine:   scopeguard/engine.py (committed; rules v5: scopeguard/rules_v5.py sha256 "


def parse_path(line):
    """'Relate path: a -> b -> c  (comment)' -> ['a', 'b', 'c']; None if there is no such line."""
    if not line or not line.startswith("Relate path:"):
        return None
    body = line[len("Relate path:"):].split("  (", 1)[0].strip()
    return [p.strip() for p in body.split("->")] if body else None


def claim_checks(blocked, model, claim):
    """Checks that the hook's output is exactly the claim the demo makes (t3/claims/<run>.json). A populated
    but different path, attachment or verdict fails, even when Git still refuses the proposal."""
    b, r = claim["blocked"], claim["repair"]
    opened = (blocked.get("opened_by") or "")[len("Opened by:"):].strip()
    return {
        f"claim: refused change's Relate path is exactly {' -> '.join(b['relate_path'])}":
            parse_path(blocked.get("relate_path")) == b["relate_path"],
        f"claim: the opening attachment is exactly '{b['opened_by']}'": opened == b["opened_by"],
        f"claim: refused verdict is {b['verdict']} and accepted verdict is {r['verdict']}":
            blocked.get("verdict", "").startswith(f"VERDICT:  {b['verdict']}")
            and model.get("verdict", "").startswith(f"VERDICT:  {r['verdict']}"),
        f"claim: the repair reads order status from {r['order_status_source']}":
            model.get("order_status_source") == r["order_status_source"],
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("trace")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--hard-timeout", type=int, default=300)
    ap.add_argument("--out", help="where to write clean_replay.json (default replay_out/<run>/clean_replay.json)")
    ap.add_argument("--claim", help="exact claim to verify (default t3/claims/<run>.json when it exists)")
    args = ap.parse_args(argv)
    run_name = os.path.basename(os.path.dirname(os.path.abspath(args.trace)))
    claim_path = args.claim or os.path.join(ROOT, "t3", "claims", run_name + ".json")
    claim = json.load(open(claim_path, encoding="utf-8")) if os.path.isfile(claim_path) else None
    if args.claim and claim is None:
        print(f"claim file not found: {args.claim}")
        return 1
    watchdog(args.hard_timeout)
    t = json.load(open(args.trace, encoding="utf-8"))
    final = [s for s in t["steps"] if s.get("by") == "model" and s.get("compose")]
    if not final:
        print("trace has no model candidate to replay")
        return 1
    candidates = [("blocked change (trace attempt 0)", t["steps"][0]["compose"]),
                  (f"model candidate (attempt {final[-1]['attempt']})", final[-1]["compose"])]

    env = {k: v for k, v in os.environ.items() if k not in ("SCOPEMOAT_ENGINE_PATCH", "SCOPEGUARD_ENGINE_PATCH", "PYTHONPATH")}
    sha = subprocess.run(["git", "-C", ROOT, "rev-parse", args.ref], capture_output=True, text=True, env=env)
    if sha.returncode != 0:
        print(f"cannot resolve {args.ref}: {sha.stderr.strip()}")
        return 1
    sha = sha.stdout.strip()
    out_path = os.path.abspath(args.out) if args.out else os.path.join(
        ROOT, "replay_out", os.path.basename(os.path.dirname(os.path.abspath(args.trace))), "clean_replay.json")

    def tracked_status():
        r = subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--untracked-files=no"], capture_output=True,
                           text=True, env=env)
        return r.stdout if r.returncode == 0 else None
    status_before = tracked_status()
    tmp = tempfile.mkdtemp(prefix="scopemoat-clean-")
    clone = os.path.join(tmp, "ScopeMoat")
    rows = []
    try:
        def git(*a):
            return subprocess.run(["git", *GIT_ID, *a], cwd=clone, capture_output=True, text=True, encoding="utf-8",
                                  env=env, timeout=200)
        c = subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", ROOT, clone], capture_output=True, text=True,
                           env=env, timeout=200)
        if c.returncode != 0:
            print(f"clone failed: {c.stderr}")
            return 1
        co = git("checkout", "--quiet", "-B", "clean-replay", sha)
        cloned = git("rev-parse", "HEAD").stdout.strip()
        if co.returncode != 0 or cloned != sha:
            print(f"checkout failed: exit {co.returncode}; clone HEAD {cloned or '(none)'} is not the requested {sha}")
            return 1
        git("config", "core.hooksPath", ".git/hooks")  # never run the user's global hooks
        dirty = git("status", "--porcelain").stdout.strip()
        # the clone's own package: scopemoat, or scopeguard for a commit from before the rename
        pkg = "scopemoat" if os.path.isdir(os.path.join(clone, "scopemoat")) else "scopeguard"
        inst = subprocess.run([sys.executable, "-m", pkg, "install-hook"], cwd=clone, capture_output=True,
                              text=True, env=env, timeout=60)
        hook = open(os.path.join(clone, ".git", "hooks", "pre-commit"), encoding="utf-8").read() if inst.returncode == 0 else ""
        hook_uses_clone = os.path.realpath(clone).replace("\\", "/") in hook.replace("\\", "/")
        if inst.returncode != 0 or dirty or not hook_uses_clone:
            print(f"setup failed: install exit {inst.returncode}; clone dirty {bool(dirty)}; hook uses the clone {hook_uses_clone}")
            return 1
        head = open(os.path.join(clone, "deploy", "compose.yaml"), encoding="utf-8").read()
        sc = json.load(open(os.path.join(clone, "t3", "scenarios", t["scenario"] + ".json"), encoding="utf-8"))
        base = git("rev-parse", "HEAD").stdout.strip()
        for label, text in candidates:
            with open(os.path.join(clone, "deploy", "compose.yaml"), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            git("add", "deploy/compose.yaml")
            r = git("commit", "-m", label)
            out = r.stdout + r.stderr
            verdict = next((l for l in out.splitlines() if l.startswith("VERDICT:")), "(no verdict line)")
            eng = next((l for l in out.splitlines() if l.startswith("Engine:")), "(no engine line)")
            made = git("rev-parse", "HEAD").stdout.strip() != base
            ok_c, notes = feature.contract(text, head, sc["feature"]) if sc["feature"].get("contract") else (None, [])
            lines = out.splitlines()
            path_line = next((l for l in lines if l.startswith("Relate path:")), None)
            opened_line = next((l for l in lines if l.startswith("Opened by:")), None)
            added = [l.strip() for l in lines if l.startswith("  + ")]
            prev = head if not rows else candidates[0][1]
            diff = "".join(difflib.unified_diff(prev.splitlines(True), text.splitlines(True),
                                                "HEAD" if not rows else "blocked change", label, n=0))
            source = feature._env(((compose._load(text).get("services") or {}).get(sc["feature"]["service"]) or {})).get(
                (sc["feature"].get("contract") or {}).get("env", ""), None) if sc["feature"].get("contract") else None
            rows.append({"candidate": label, "commit_exit": r.returncode, "committed": made, "verdict": verdict,
                         "relate_path": path_line, "opened_by": opened_line, "links_added": added,
                         "diff_vs_previous": diff, "order_status_source": source,
                         "engine_line": eng, "default_engine": eng.startswith((DEFAULT_ENGINE, DEFAULT_ENGINE_PRE_RENAME)) and "installed over" not in eng,
                         "feature_contract": ok_c, "feature_notes": notes,
                         "environment_error": verdict == "(no verdict line)", "hook_output": out[-4000:]})
            print(f"{label:34} | git commit exit {r.returncode} ({'committed' if made else 'refused'}) | "
                  f"{verdict.replace('VERDICT:  ', '').split(' (')[0]} | simulated feature read {'works' if ok_c else 'FAILS'}", flush=True)
            print(f"{'':34} | {eng}", flush=True)
            for l in (path_line, opened_line):
                if l:
                    print(f"{'':34} | {l}", flush=True)
            for l in added:
                print(f"{'':34} | staged link {l[2:]}", flush=True)
            for n in notes:
                print(f"{'':34} | {n} (simulated, not a container run)", flush=True)
            git("reset", "-q", "--hard", base)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    blocked, model = rows[0], rows[1]
    status_after = tracked_status()
    tracked_clean = status_before is not None and status_before == status_after
    checks = {
        "refused: default hook BLOCKs the recorded proposal, shows Relate's path to the CDE and the opening attachment":
            blocked["commit_exit"] == 1 and not blocked["committed"] and "BLOCK" in blocked["verdict"]
            and bool(blocked["relate_path"]) and bool(blocked["opened_by"]),
        "accepted: the same hook commits the recorded repair": model["commit_exit"] == 0 and model["committed"],
        "feature: simulated read returns the seeded order status": bool(model["feature_contract"]),
        "clean: tracked files unchanged by the replay": tracked_clean,
        "engine: every verdict from the committed v5 engine, no override":
            all(r["default_engine"] and not r["environment_error"] for r in rows),
    }
    if claim is not None:
        checks.update(claim_checks(blocked, model, claim))
    else:
        print(f"(no claim file at {os.path.relpath(claim_path, ROOT)}: generic checks only)", flush=True)
    ok = all(checks.values())
    print("", flush=True)
    print("Repair diff (blocked change -> recorded repair):", flush=True)
    print(model["diff_vs_previous"].rstrip() or "  (none)", flush=True)
    print(f"Repair reads order status from: {model['order_status_source']}", flush=True)
    for name, passed in checks.items():
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}", flush=True)
    result = {"trace": os.path.relpath(args.trace, ROOT).replace("\\", "/"), "ref": args.ref, "commit": sha,
              "clone_head": cloned,
              "python": sys.executable, "engine_override_removed": True, "rows": rows,
              "tracked_status_before": status_before, "tracked_status_after": status_after, "checks": checks,
              "claim": os.path.relpath(claim_path, ROOT).replace("\\", "/") if claim is not None else None,
              "pass": ok}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2)
    expect = ("default hook, no override: the blocked change is refused and the model's candidate commits with the "
              "feature delivered") if ok else ("expected: the blocked change refused and the model's candidate committed "
                                               "with the feature delivered; see the [FAIL] lines above")
    print(f"Clean-checkout replay of {sha[:7]}: {'PASS' if ok else 'FAIL'} ({expect}). "
          f"Written to {os.path.relpath(out_path, ROOT)}")
    if os.path.isfile(out_path) and status_before is not None and tracked_status() != status_before:
        print("warning: --out points at a tracked file; the checkout is no longer clean")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
