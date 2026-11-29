"""Pre-commit gate: judge the staged deploy/compose.yaml against the committed baseline.

  python -m scopeguard gate          run inside the repository (the hook does this)
  python -m scopeguard install-hook  write .git/hooks/pre-commit for this repository

What is checked:
  - Only the staged version of deploy/compose.yaml (the git index), never the
    working copy, compared with deploy/compose.yaml at HEAD.
  - Against graph/brightline.rl as committed at HEAD. Any commit that edits
    the store is REVIEW REQUIRED: a change must not be judged by a baseline it
    rewrites, and baseline edits need a human.
  - The baseline is the store plus HEAD's compose.yaml: links compose adds at
    HEAD are overlaid in memory (origin 'compose'). A pair compose puts on one
    network that the store records as segmented is a contradiction: REVIEW
    REQUIRED. Removing a compose link drops only a compose-derived link; a link
    the store records stays until the store itself is updated.
  - Services the model does not know, and compose settings outside the
    supported subset (see compose.py), are REVIEW REQUIRED.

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


def _overlay_head(conn, head_links):
    """Add HEAD's compose links to the in-memory baseline.

    A pair the store already records as open is store-backed. A pair the store
    does not record at all becomes an overlay link (origin 'compose'). A pair
    the store records only with segmentation contradicts the compose file,
    because services on one compose network have unrestricted connectivity.
    Returns (store_backed pairs, contradictions).
    """
    store_backed, contradictions = set(), []
    for (a, b), nets in sorted(head_links.items()):
        rows = list(conn.execute(
            "MATCH (x:System {name:$a})-[r:CONNECTS_TO]-(y:System {name:$b}) RETURN r.segmentation AS s",
            {"a": a, "b": b}))
        if any(r["s"] == "none" for r in rows):
            store_backed.add((a, b))
        elif rows:
            found = ", ".join(sorted({r["s"] for r in rows}))
            contradictions.append(f"{a} and {b} share {', '.join(nets)} at HEAD, but the store records {found}")
        else:
            conn.execute("MATCH (x:System {name:$a}), (y:System {name:$b}) "
                         "CREATE (x)-[:CONNECTS_TO {segmentation:'none', origin:'compose'}]->(y)",
                         {"a": a, "b": b})
    return store_backed, contradictions


def _review(out, summary, problems):
    out(f"VERDICT:  {engine.REVIEW}: {summary}")
    out(engine.COVERAGE)
    for p in problems:
        out(f"Problem:  {p}")
    return EXIT[engine.REVIEW]


def _validate_head_store(root):
    """Open HEAD's store read-only and validate it; raises on any problem."""
    tmp = tempfile.mkdtemp(prefix="scopeguard-gate-")
    path = os.path.join(tmp, "baseline.rl")
    try:
        with open(path, "wb") as f:
            f.write(_git(["show", f"HEAD:{STORE}"], root, binary=True))
        conn, _ = store.open_baseline(path)
        conn.close()
    finally:
        try:
            os.remove(path)
            os.rmdir(tmp)
        except OSError:
            pass


def run(cwd=".", out=print):
    root = _git(["rev-parse", "--show-toplevel"], cwd).strip()
    staged = set(filter(None, _git(["diff", "--cached", "--name-only", "--no-renames", "-z"], root).split("\0")))
    out(f"ScopeGuard commit gate: staged {COMPOSE} vs HEAD, baseline {STORE} at HEAD")
    if STORE in staged:
        return _review(out, f"this commit changes {STORE}",
                       ["a change to the baseline itself needs human review; commit it on its own"])
    if COMPOSE not in staged:
        if _exists("HEAD", root) and _exists(f"HEAD:{STORE}", root):
            _validate_head_store(root)  # an invalid baseline blocks every commit, not only compose changes
        out(f"VERDICT:  PASS: no staged change to {COMPOSE}")
        out(engine.COVERAGE)
        return 0
    if not _exists("HEAD", root):
        raise GitError("no commit yet: the baseline store must be committed before changes are gated")
    if not _exists(f"HEAD:{STORE}", root):
        raise GitError(f"{STORE} is not committed at HEAD")

    head_text = _git(["show", f"HEAD:{COMPOSE}"], root) if _exists(f"HEAD:{COMPOSE}", root) else ""
    staged_text = _git(["show", f":{COMPOSE}"], root) if _exists(f":{COMPOSE}", root) else ""
    try:
        head_links, staged_links = compose.links(head_text), compose.links(staged_text)
        names = compose.services(head_text) | compose.services(staged_text)
    except compose.Unsupported as e:
        return _review(out, f"{COMPOSE} uses a setting ScopeGuard does not model", [str(e)])

    tmp = tempfile.mkdtemp(prefix="scopeguard-gate-")
    try:
        path = os.path.join(tmp, "baseline.rl")
        with open(path, "wb") as f:
            f.write(_git(["show", f"HEAD:{STORE}"], root, binary=True))
        conn, info = store.open_baseline(path)
        try:
            out(f"Baseline: {STORE} at HEAD (sha256 {info['sha256'][:12]}; {info['description']}; "
                f"restricted_hops={info['policy']}) plus {COMPOSE} at HEAD")
            known = {r["n"] for r in conn.execute("MATCH (s:System) RETURN s.name AS n")}
            unknown = sorted(names - known)
            if unknown:
                return _review(out, f"{COMPOSE} names services that are not in the model",
                               [f"unknown service '{n}'; add it to the store (with review) first" for n in unknown])
            store_backed, contradictions = _overlay_head(conn, head_links)
            if contradictions:
                return _review(out, f"{COMPOSE} at HEAD disagrees with the baseline store", contradictions)

            ops, lines = [], []
            for a, b in sorted(set(head_links) - set(staged_links)):
                if (a, b) in store_backed:
                    lines.append(f"- {a} -- {b} (no longer share {', '.join(head_links[(a, b)])}; "
                                 "kept: the store records this link, so removing it needs a store update)")
                else:
                    ops.append({"op": "remove", "rel": "CONNECTS_TO", "source": a, "target": b, "origin": "compose"})
                    lines.append(f"- {a} -- {b} (no longer share {', '.join(head_links[(a, b)])})")
            for a, b in sorted(set(staged_links) - set(head_links)):
                ops.append({"op": "add", "rel": "CONNECTS_TO", "source": a, "target": b,
                            "segmentation": "none", "origin": "compose"})
                lines.append(f"+ {a} -- {b} (open, share {', '.join(staged_links[(a, b)])})")
            out("Network links changed by the staged file:")
            for n in lines or ["(none)"]:
                out(f"  {n}")
            if not ops:
                out(f"VERDICT:  PASS: {engine.PASS_TEXT} (no network links added or removed in the model)")
                out(engine.COVERAGE)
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
        print(engine.COVERAGE)
        return 3
