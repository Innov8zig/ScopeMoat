"""Pre-commit gate: judge the staged deploy/compose.yaml against the committed baseline.

  python -m scopeguard gate          run inside the repository (the hook does this)
  python -m scopeguard install-hook  write .git/hooks/pre-commit for this repository

What is checked:
  - Only the staged version of deploy/compose.yaml (the git index), never the
    working copy, compared with deploy/compose.yaml at HEAD.
  - Against graph/brightline.rl as committed at HEAD. A commit that also edits
    the store is REVIEW REQUIRED: a change must not be judged by a baseline it
    rewrites.
  - HEAD's compose.yaml must agree with the store: every pair of services that
    share a network at HEAD must be an open link in the store. Disagreement is
    REVIEW REQUIRED.

Exit codes match `check`: 0 PASS, 1 BLOCK, 2 REVIEW REQUIRED, 3 ERROR. The hook
lets the commit through only on 0. This is a local check: `git commit
--no-verify` skips it, and nothing here enforces merges.
"""
import os
import subprocess
import sys
import tempfile

from scopeguard import compose, engine, store
from scopeguard.cli import EXIT, report

COMPOSE = "deploy/compose.yaml"
STORE = "graph/brightline.rl"
HOOK_MARK = "# scopeguard pre-commit hook"


class GitError(RuntimeError):
    pass


def _git(args, cwd, binary=False):
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True)
    if p.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {p.stderr.decode('utf-8', 'replace').strip()}")
    return p.stdout if binary else p.stdout.decode("utf-8")


def _exists(spec, cwd):
    return subprocess.run(["git", "cat-file", "-e", spec], cwd=cwd, capture_output=True).returncode == 0


def _head_disagreements(conn, head_text):
    problems = []
    for (a, b), nets in compose.links(head_text).items():
        rows = list(conn.execute(
            "MATCH (x:System {name:$a})-[r:CONNECTS_TO]-(y:System {name:$b}) RETURN r.segmentation AS s",
            {"a": a, "b": b}))
        if not any(r["s"] == "none" for r in rows):
            found = ", ".join(sorted({r["s"] for r in rows})) or "no link"
            problems.append(f"{a} and {b} share {', '.join(nets)} at HEAD, but the store records {found}")
    return problems


def run(cwd=".", out=print):
    root = _git(["rev-parse", "--show-toplevel"], cwd).strip()
    staged = set(filter(None, _git(["diff", "--cached", "--name-only", "-z"], root).split("\0")))
    out(f"ScopeGuard commit gate: staged {COMPOSE} vs HEAD, baseline {STORE} at HEAD")
    if COMPOSE not in staged:
        out(f"VERDICT:  PASS: no staged change to {COMPOSE}")
        return 0
    if not _exists("HEAD", root):
        raise GitError("no commit yet: the baseline store must be committed before changes are gated")
    if STORE in staged:
        out(f"VERDICT:  {engine.REVIEW}: this commit also changes {STORE}")
        out("Problem:  a change cannot be judged against a baseline it rewrites; commit the store change separately for human review")
        return EXIT[engine.REVIEW]
    if not _exists(f"HEAD:{STORE}", root):
        raise GitError(f"{STORE} is not committed at HEAD")

    head_text = _git(["show", f"HEAD:{COMPOSE}"], root) if _exists(f"HEAD:{COMPOSE}", root) else ""
    staged_text = _git(["show", f":{COMPOSE}"], root) if _exists(f":{COMPOSE}", root) else ""
    try:
        ops, notes = compose.diff_ops(head_text, staged_text)
    except compose.Unsupported as e:
        out(f"VERDICT:  {engine.REVIEW}: {COMPOSE} uses a setting ScopeGuard does not model")
        out(f"Problem:  {e}")
        return EXIT[engine.REVIEW]

    tmp = tempfile.mkdtemp(prefix="scopeguard-gate-")
    try:
        path = os.path.join(tmp, "baseline.rl")
        with open(path, "wb") as f:
            f.write(_git(["show", f"HEAD:{STORE}"], root, binary=True))
        conn, info = store.open_baseline(path)
        try:
            out(f"Baseline: {STORE} at HEAD (sha256 {info['sha256'][:12]}; {info['description']})")
            drift = _head_disagreements(conn, head_text)
            if drift:
                out(f"VERDICT:  {engine.REVIEW}: {COMPOSE} at HEAD disagrees with the baseline store")
                for p in drift:
                    out(f"Problem:  {p}")
                return EXIT[engine.REVIEW]
            out("Network links changed by the staged file:")
            for n in notes or ["(none)"]:
                out(f"  {n}")
            if not ops:
                out(f"VERDICT:  PASS: {engine.PASS_TEXT} (no network links added or removed)")
                return 0
            result = engine.evaluate(conn, ops)
            report(result, out)
            return EXIT[result.verdict]
        finally:
            conn.close()
    finally:
        try:
            os.remove(os.path.join(tmp, "baseline.rl"))
            os.rmdir(tmp)
        except OSError:
            pass


def install_hook(cwd="."):
    hooks = _git(["rev-parse", "--git-path", "hooks"], cwd).strip()
    if not os.path.isabs(hooks):
        hooks = os.path.join(_git(["rev-parse", "--show-toplevel"], cwd).strip(), hooks)
    os.makedirs(hooks, exist_ok=True)
    path = os.path.join(hooks, "pre-commit")
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            if HOOK_MARK not in f.read():
                raise FileExistsError(f"{path} exists and is not a ScopeGuard hook; not overwriting it")
    python = sys.executable.replace("\\", "/")
    pkg_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"""#!/bin/sh
{HOOK_MARK} (local check; git commit --no-verify skips it)
PYTHONPATH="{pkg_parent}"
export PYTHONPATH
"{python}" -m scopeguard gate
code=$?
if [ $code -ne 0 ]; then
  echo "Commit blocked by ScopeGuard (exit $code). Fix the change or ask for human review."
fi
exit $code
""")
    os.chmod(path, 0o755)
    return path


def main(argv):
    try:
        if argv and argv[0] == "install-hook":
            print(f"Installed {install_hook()}")
            return 0
        return run()
    except Exception as e:  # fail closed: never report a pass on error
        print(f"VERDICT:  ERROR: {type(e).__name__}: {e}")
        print("No pass is reported. The commit is blocked.")
        return 3
