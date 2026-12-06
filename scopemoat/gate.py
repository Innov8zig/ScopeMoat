"""Pre-commit gate: judge the staged deploy/compose.yaml against the committed baseline.

  python -m scopemoat gate          run inside the repository (the hook does this)
  python -m scopemoat gate --explain  the same, plus the Relate (Cypher) query, parameters and rows
  python -m scopemoat gate --picture FILE.md  also write the new path as a Mermaid diagram from Relate's rows
  python -m scopemoat install-hook  write .git/hooks/pre-commit for this repository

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
  - deploy/compose.yaml must be the whole configuration Docker Compose uses.
    If the staged tree holds any other file under deploy/ (an override such as
    compose.override.yaml, which Compose merges automatically, a .env that can
    set COMPOSE_FILE, a second compose file), a compose-named file anywhere
    else in the repository, or a .env file anywhere (Compose reads COMPOSE_FILE
    from the .env in the directory it runs from, which can name any file), the
    effective configuration is not the one judged. Git submodules (and
    .gitmodules) are treated the same way, because their files are not visible
    here:
    REVIEW REQUIRED, naming the files. Checked on every commit, not only when
    such a file is staged, so a file committed with --no-verify is still caught.

Exit codes match `check`: 0 PASS, 1 BLOCK, 2 REVIEW REQUIRED, 3 ERROR. The hook
lets the commit through only on 0. This is a local check: `git commit
--no-verify` skips it, and nothing here enforces merges.
"""
import os
import re
import subprocess
import sys
import tempfile

from scopemoat import compose, engine, store
from scopemoat.cli import EXIT, report, report_reach

COMPOSE = "deploy/compose.yaml"
STORE = "graph/brightline.rl"
HOOK_MARK = "# scopemoat pre-commit hook"
LEGACY_HOOK_MARKS = ("# scopeguard pre-commit hook",)  # hooks installed before the rename; safe to replace


_COMPOSE_NAME = re.compile(r"(docker-)?compose([._-][^/]*)?\.ya?ml")


class GitError(RuntimeError):
    pass


def _git(args, cwd, binary=False):
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True)
    if p.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {p.stderr.decode('utf-8', 'replace').strip()}")
    return p.stdout if binary else p.stdout.decode("utf-8")


def _exists(spec, cwd):
    return subprocess.run(["git", "cat-file", "-e", spec], cwd=cwd, capture_output=True).returncode == 0


def other_compose_files(root):
    """Files in the staged tree (the index) that Docker Compose could also read besides deploy/compose.yaml."""
    found = []
    for entry in filter(None, _git(["ls-files", "-z", "--stage"], root).split("\0")):
        meta, _, path = entry.partition("\t")
        if path == COMPOSE:
            continue
        if meta.split(" ")[0] == "160000":
            found.append(f"{path} (Git submodule)")  # its files, a .env or compose file included, are not visible here
            continue
        low = path.lower()
        base = low.rsplit("/", 1)[-1]
        if low.startswith("deploy/") or _COMPOSE_NAME.fullmatch(base) or base in (".env", ".gitmodules"):
            found.append(path)
    return sorted(found)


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


ENGINE_PATCH_ENV = "SCOPEMOAT_ENGINE_PATCH"
LEGACY_ENGINE_PATCH_ENV = "SCOPEGUARD_ENGINE_PATCH"  # pre-rename name, still honoured


def engine_patch_setting():
    """(path, variable) naming the rules file to install over the engine, or (None, None).
    The pre-rename variable still works; both set to different files is an error, never a silent choice."""
    new, old = os.environ.get(ENGINE_PATCH_ENV), os.environ.get(LEGACY_ENGINE_PATCH_ENV)
    if new and old and new != old:
        raise ValueError(f"{ENGINE_PATCH_ENV} and {LEGACY_ENGINE_PATCH_ENV} name different files; set only one")
    if new:
        return new, ENGINE_PATCH_ENV
    if old:
        return old, LEGACY_ENGINE_PATCH_ENV
    return None, None


PREFLIGHT = "Engine:   none (preflight check; no engine invoked)"
_ENGINE = {"label": None}
_LABELLED = {"done": False}  # set once this run has printed an Engine line; main() adds PREFLIGHT to an early ERROR


def _label(out, line):
    out(line)
    _LABELLED["done"] = True


def _content_sha(path):
    """sha256 of a source file with line endings normalised, so a Windows checkout (CRLF) and a Linux one (LF)
    of the same commit print the same hash."""
    import hashlib
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()[:12]


def engine_label():
    """Which engine judges this run, printed on every verdict. Default: the committed engine with the v5 rules
    (scopemoat/rules_v5.py). SCOPEMOAT_ENGINE_PATCH can still name another rules file to install over it
    for this process only (used to replay the prototype); the label then names that file and its hash."""
    if _ENGINE["label"]:
        return _ENGINE["label"]
    path, var = engine_patch_setting()
    if not path:
        # name the rules actually installed, not the ones expected: the label must not say v5 if v5 did not load
        mod = getattr(engine.evaluate, "__module__", "unknown")
        if mod == "scopemoat.rules_v5":
            rules = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules_v5.py")
            _ENGINE["label"] = (f"scopemoat/engine.py (committed; rules {engine.RULES}: scopemoat/rules_v5.py "
                                f"sha256 {_content_sha(rules)})")
        else:
            _ENGINE["label"] = f"scopemoat/engine.py (committed; rules from {mod}, not the v5 rules)"
        return _ENGINE["label"]
    import importlib.util
    full = path if os.path.isabs(path) else os.path.join(os.getcwd(), path)
    digest = _content_sha(full)
    spec = importlib.util.spec_from_file_location("scopemoat_engine_patch", full)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.install()
    _ENGINE["label"] = f"{path} (sha256 {digest}) installed over the engine via {var}"
    return _ENGINE["label"]


def _attachment(head_text, staged_text, a, b, nets):
    """The compose edit behind a new link, in words: which service joined which network."""
    try:
        before, after = compose.memberships(head_text), compose.memberships(staged_text)
    except Exception:
        before, after = {}, {}
    parts = []
    for net in sorted(nets):
        joined = sorted((after.get(net, set()) - before.get(net, set())) & {a, b})
        if joined:
            parts.append(f"{' and '.join(joined)} {'joins' if len(joined) == 1 else 'join'} {net}")
        else:
            parts.append(f"{a} and {b} share {net}")
    return "; ".join(parts) or f"{a} and {b} now share a network"


def judge(conn, head_text, staged_text, out=print, explain=False, picture=None, picture_inputs=()):
    """Judge a proposed compose.yaml (staged_text) against the one at HEAD on an open baseline connection.
    Returns (exit code, verdict, engine result or None). The commit gate and the T3 repair harness both call
    this, so they cannot disagree."""
    try:
        head_links, staged_links = compose.links(head_text), compose.links(staged_text)
        names = compose.services(head_text) | compose.services(staged_text)
    except compose.Unsupported as e:
        return _review(out, f"{COMPOSE} uses a setting ScopeMoat does not model", [str(e)]), engine.REVIEW, None
    try:  # any Relate failure or malformed answer before the engine runs: fail closed to REVIEW, as evaluate() does
        known = {r["n"] for r in conn.execute("MATCH (s:System) RETURN s.name AS n")}
        unknown = sorted(names - known)
        if not unknown:
            store_backed, contradictions = _overlay_head(conn, head_links)
    except Exception as e:
        return (_review(out, "Relate could not read the baseline for this commit", [f"{type(e).__name__}: {e}"]),
                engine.REVIEW, None)
    if unknown:
        return (_review(out, f"{COMPOSE} names services that are not in the model",
                        [f"unknown service '{n}'; add it to the store (with review) first" for n in unknown]),
                engine.REVIEW, None)
    if contradictions:
        return _review(out, f"{COMPOSE} at HEAD disagrees with the baseline store", contradictions), engine.REVIEW, None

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
                    "segmentation": "none", "origin": "compose",
                    "attachment": _attachment(head_text, staged_text, a, b, staged_links[(a, b)])})
        lines.append(f"+ {a} -- {b} (open, share {', '.join(staged_links[(a, b)])})")
    out("Network links changed by the staged file:")
    for n in lines or ["(none)"]:
        out(f"  {n}")
    if not ops:
        # No link changes: the Relate reachability check still runs (baseline and candidate are the same graph),
        # so a Relate failure is REVIEW here too and the repair is judged by the same query as the blocked change.
        result = engine.evaluate(conn, ops)
        if result.verdict != engine.PASS:
            report(result, out, explain=explain, ops=ops)
            return EXIT[result.verdict], result.verdict, result
        out(f"VERDICT:  PASS: {engine.PASS_TEXT} (no network links added or removed in the model)")
        out(engine.COVERAGE)
        report_reach(result, out, explain, ops)
        _picture(result, ops, picture, out, picture_inputs)
        return 0, engine.PASS, result
    result = engine.evaluate(conn, ops)
    report(result, out, explain=explain, ops=ops)
    _picture(result, ops, picture, out, picture_inputs)
    return EXIT[result.verdict], result.verdict, result


def _picture(result, ops, path, out, inputs=()):
    if not path:
        return
    from scopemoat import picture
    text = picture.mermaid(result, ops, title=f"{COMPOSE}: staged change vs HEAD")
    if text:
        ok, msg = picture.write(path, text, inputs=tuple(inputs) or (os.path.abspath(COMPOSE), os.path.abspath(STORE)))
        out(f"Picture:  {msg}" if ok else f"Picture:  not written: {msg}")


def run(cwd=".", out=print, explain=False, picture=None):
    _LABELLED["done"] = False
    root = _git(["rev-parse", "--show-toplevel"], cwd).strip()
    staged = set(filter(None, _git(["diff", "--cached", "--name-only", "--no-renames", "-z"], root).split("\0")))
    out(f"ScopeMoat commit gate: staged {COMPOSE} vs HEAD, baseline {STORE} at HEAD")
    if STORE in staged:
        _label(out, PREFLIGHT)
        return _review(out, f"this commit changes {STORE}",
                       ["a change to the baseline itself needs human review; commit it on its own"])
    others = other_compose_files(root)
    if others:
        _label(out, PREFLIGHT)
        return _review(out, f"the configuration Docker Compose uses is not only {COMPOSE}",
                       [(f"{p}: a submodule's files (a .env or compose file included) are not visible to ScopeMoat, "
                         f"which judges {COMPOSE} only" if p.endswith("(Git submodule)") else
                         f"{p}: Compose can merge or take settings from this file (override files are merged "
                         f"automatically; a .env can set COMPOSE_FILE to any file), and ScopeMoat judges {COMPOSE} only")
                        for p in others])
    # Every commit is judged against a validated baseline: the store and compose.yaml at HEAD.
    # There is no fast path: a commit that touches neither file still validates both.
    if not _exists("HEAD", root):
        raise GitError("no commit yet: commit the baseline store before installing the gate")
    if not _exists(f"HEAD:{STORE}", root):
        raise GitError(f"{STORE} is not committed at HEAD; there is no baseline to judge against")

    head_text = _git(["show", f"HEAD:{COMPOSE}"], root) if _exists(f"HEAD:{COMPOSE}", root) else None
    if COMPOSE in staged:
        staged_text = _git(["show", f":{COMPOSE}"], root) if _exists(f":{COMPOSE}", root) else None
    else:
        out(f"Staged:   no change to {COMPOSE}; validating the baseline at HEAD")
        staged_text = head_text
    # Read the compose files before the store is opened: an unsupported setting is REVIEW whatever the
    # store holds (the order the gate had before judge() was extracted).
    try:
        compose.links(head_text), compose.links(staged_text)
    except compose.Unsupported as e:
        _label(out, PREFLIGHT)
        return _review(out, f"{COMPOSE} uses a setting ScopeMoat does not model", [str(e)])
    _label(out, f"Engine:   {engine_label()}")
    tmp = tempfile.mkdtemp(prefix="scopemoat-gate-")
    try:
        path = os.path.join(tmp, "baseline.rl")
        with open(path, "wb") as f:
            f.write(_git(["show", f"HEAD:{STORE}"], root, binary=True))
        conn, info = store.open_baseline(path)
        try:
            out(f"Baseline: {STORE} at HEAD (sha256 {info['sha256'][:12]}; {info['description']}; "
                f"restricted_hops={info['policy']}) plus {COMPOSE} at HEAD")
            return judge(conn, head_text, staged_text, out, explain=explain, picture=picture,
                         picture_inputs=(os.path.join(root, COMPOSE), os.path.join(root, STORE)))[0]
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
            existing = f.read()
            if not any(m in existing for m in (HOOK_MARK,) + LEGACY_HOOK_MARKS):
                raise FileExistsError(f"{path} exists and is not a ScopeMoat hook; not overwriting it")
    python = sys.executable.replace("\\", "/")
    pkg_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"""#!/bin/sh
{HOOK_MARK} (local check; git commit --no-verify skips it)
PYTHONPATH="{pkg_parent}"
export PYTHONPATH
"{python}" -m scopemoat gate
code=$?
if [ $code -ne 0 ]; then
  echo "Commit blocked by ScopeMoat (exit $code). Fix the change or ask for human review."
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
        pic = argv[argv.index("--picture") + 1] if "--picture" in argv and argv.index("--picture") + 1 < len(argv) else None
        if pic and not os.path.isabs(pic):
            pic = os.path.abspath(pic)
        return run(explain="--explain" in argv, picture=pic)
    except Exception as e:  # fail closed: never report a pass on error
        if not _LABELLED["done"]:  # the error came before any engine was chosen (bad YAML, no HEAD, no store)
            print(PREFLIGHT)
        print(f"VERDICT:  ERROR: {type(e).__name__}: {e}")
        print("No pass is reported. The commit is blocked.")
        print(engine.COVERAGE)
        return 3
