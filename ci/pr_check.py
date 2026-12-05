"""ScopeMoat pull request check (GitHub Actions).

Runs the commit gate (python -m scopemoat gate) on a pull request: the base
branch is checked out as HEAD, so the store and the baseline compose.yaml come
from the base branch, and the pull request's changes are staged on top of it.
The gate's code also comes from the base branch: scopemoat/ and scopeguard/ are
copied before the pull request is staged, and the gate runs from that copy
(python -P, so the working tree is not on the import path). A pull request that
changes the gate itself (scopemoat/, scopeguard/, ci/, .github/,
requirements.txt) is held for review even when the gate finds nothing. Otherwise
the verdict and exit code are the gate's own (0 PASS, 1 BLOCK, 2 REVIEW
REQUIRED, 3 ERROR). GitHub runs a pull request's own workflow file on
pull_request events, so changes to .github/ need a human reviewer regardless.

When the gate refuses the change under the default policy, the script also
judges the same staged change against a baseline built with the stricter
`review` policy (the README's step 4), so the check output names the fact a
reviewer would need to verify.

Usage (from a checkout of the base commit): python ci/pr_check.py BASE_SHA HEAD_SHA
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROTECTED = ("scopemoat/", "scopeguard/", "ci/", ".github/", "requirements.txt")
ENGINE = None  # copy of the base branch's scopemoat/ and scopeguard/, made before the pull request is staged

EXPLORER = "https://innov8zig.github.io/ScopeMoat/explorer/"
README = "https://github.com/Innov8zig/ScopeMoat#try-it-about-one-minute-from-clone-once-python-313-is-installed"
COMPOSE = "deploy/compose.yaml"


def git(*args, binary=False, check=True):
    r = subprocess.run(["git", *args], capture_output=True, check=check)
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def stage_pull_request(base, head):
    """Stage the pull request's changes (merge base to head) on top of the checked-out base commit."""
    if git("rev-parse", "HEAD").strip() != git("rev-parse", base).strip():
        raise SystemExit("check out the base commit first (git checkout --detach BASE_SHA)")
    mb = git("merge-base", base, head).strip()
    diff = git("diff", "--binary", "--no-renames", mb, head, binary=True)
    if diff:
        subprocess.run(["git", "apply", "--index", "--whitespace=nowarn"], input=diff, check=True)
    return git("diff", "--cached", "--name-only").split()


def snapshot_engine():
    """Copy the base branch's gate code out of the working tree, before the pull request is staged."""
    dst = tempfile.mkdtemp(prefix="scopemoat-base-engine-")
    for pkg in ("scopemoat", "scopeguard"):
        shutil.copytree(os.path.join(ROOT, pkg), os.path.join(dst, pkg),
                        ignore=shutil.ignore_patterns("__pycache__"))
    return dst


def _engine_env():
    return {**os.environ, "PYTHONPATH": ENGINE}


def run_gate(picture):
    r = subprocess.run([sys.executable, "-P", "-m", "scopemoat", "gate", "--picture", picture],
                       capture_output=True, text=True, env=_engine_env())
    text = "\n".join(l for l in (r.stdout + r.stderr).splitlines() if not l.startswith("Picture:"))
    return r.returncode, text.rstrip()


def review_policy_view():
    """Judge the same staged compose.yaml against a baseline built with --policy review."""
    if ENGINE not in sys.path:
        sys.path.insert(0, ENGINE)
    from scopemoat import gate, store
    head_text = git("show", f"HEAD:{COMPOSE}")
    staged_text = git("show", f":{COMPOSE}")
    tmp = tempfile.mkdtemp(prefix="scopemoat-review-")
    path = os.path.join(tmp, "review.rl")
    subprocess.run([sys.executable, "-P", "-m", "scopemoat", "build-store", path, "--policy", "review"],
                   capture_output=True, text=True, check=True, env=_engine_env())
    lines = []
    conn, _ = store.open_baseline(path)
    try:
        code = gate.judge(conn, head_text, staged_text, out=lines.append)[0]
    finally:
        conn.close()
    return code, "\n".join(lines)


def facts(text):
    """The unresolved facts the review policy names, as plain questions."""
    out = []
    for chunk in text.replace(";", "\n").split("\n"):
        chunk = chunk.strip()
        i = chunk.find("whether ")
        if i < 0:
            continue
        fact = chunk[i + len("whether "):].split(" (not known)")[0].strip().rstrip(".")
        if " forwards traffic from " in fact and " on to " in fact:
            relay, rest = fact.split(" forwards traffic from ", 1)
            src, dst = rest.split(" on to ", 1)
            q = f"Can {relay} relay {src}-originated traffic to {dst}?"
        else:
            q = f"Whether {fact}?"
        if q not in out:
            out.append(q)
    return out


def main(argv):
    global ENGINE
    base, head = argv[1], argv[2]
    if git("rev-parse", "HEAD").strip() != git("rev-parse", base).strip():
        raise SystemExit("check out the base commit first (git checkout --detach BASE_SHA)")
    ENGINE = snapshot_engine()
    changed = stage_pull_request(base, head)
    pic = os.path.join(tempfile.mkdtemp(prefix="scopemoat-pic-"), "path.md")
    code, gate_out = run_gate(pic)
    gate_files = [f for f in changed if f.startswith(PROTECTED) or f in PROTECTED]
    if gate_files and code == 0:
        code = 2
    verdict = {0: "PASS", 1: "BLOCK", 2: "REVIEW REQUIRED"}.get(code, "ERROR")
    md = [f"## ScopeMoat: {verdict}", ""]
    if code == 0:
        md.append("No modeled scope expansion: the same commit gate that runs as the local pre-commit hook "
                  "found no new potential path to the cardholder data environment.")
    elif code == 1:
        md.append("ScopeMoat enforced its configured policy and refused this change. "
                  "Relate's query finds a potential path under the default policy, shown below with the edit that opened it.")
    elif code == 2:
        md.append("ScopeMoat holds this change for human review: its effect on modeled PCI DSS scope depends on a fact "
                  "the model does not record.")
    else:
        md.append("The check could not reach a verdict, so it fails closed. No pass is reported.")
    if gate_files:
        md += ["", f"This pull request changes the gate itself ({', '.join(gate_files)}). The check ran the base branch's "
               "engine, and holds the change for human review: a pull request cannot approve its own gate."]
    md += ["", f"Files in this pull request: {', '.join(changed) or '(none)'}", ""]
    if os.path.exists(pic):
        with open(pic, encoding="utf-8") as f:
            md += [f.read().strip(), ""]
    md += ["Commit gate output (`python -m scopemoat gate`, engine, store and baseline from the base branch):", "",
           "```", gate_out, "```", ""]
    if code == 1 and "restricted_hops=in_scope" in gate_out:
        try:
            rcode, rout = review_policy_view()
        except Exception as e:  # the extra view never changes the gate's verdict or exit code
            rcode, rout = None, f"review-policy view unavailable: {type(e).__name__}: {e}"
        qs = facts(rout)
        md += ["### What the default policy assumed",
               "",
               "The default policy (`restricted_hops=in_scope`) treats a restricted hop with no recorded relay as "
               "potentially traversable. That is ScopeMoat's conservative default, not a PCI SSC rule. Under the "
               f"stricter `review` policy the same change gives {'REVIEW REQUIRED' if rcode == 2 else 'result ' + str(rcode)}"
               ", naming the facts to verify:", ""]
        md += [f"- {q}" + (" (the restricted hop behind this block)" if i == 0 else "") for i, q in enumerate(qs)] or ["- (see the output below)"]
        md += ["", "<details><summary>Review-policy output</summary>", "", "```", rout, "```", "</details>", ""]
    md += [f"Explore the evidence in the browser (Relate's WebAssembly build): {EXPLORER}",
           f"Reproduce locally: {README}",
           "",
           "Modeled PCI scope under a configured policy. A scoping aid, not a QSA assessment. Brightline data is fictional."]
    text = "\n".join(md) + "\n"
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text)
    comment = os.environ.get("SCOPEMOAT_COMMENT_FILE")
    if comment:  # the workflow posts this as a pull request comment, one per run
        with open(comment, "w", encoding="utf-8") as f:
            f.write("<!-- scopemoat-pr-check -->\n" + text)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
