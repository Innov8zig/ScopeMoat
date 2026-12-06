"""One command a judge can run after setup: python verify.py

Runs every published claim's own check, each with a hard timeout, and prints one line per check.
No API key, no network, no spend. Leaves tracked files unchanged (the replay writes to replay_out/,
which is git-ignored; the T4 and T5 rescores rewrite their reports and the checks require them byte-identical).

Exit 0 only if every required check passes. The browser parity check needs Node.js; without it, that
line is SKIPPED and says how to run it, and the exit code is unaffected. The T4 rescore needs full git history
(its frozen bundle is pinned to a commit); in a shallow clone or a ZIP download it is SKIPPED the same way.
"""
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
TRACE = os.path.join("t3", "runs", "20261130T025027Z_bi_order_status", "trace.json")


def run(args, timeout):
    t0 = time.monotonic()
    try:
        p = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return p.returncode, p.stdout + p.stderr, time.monotonic() - t0
    except subprocess.TimeoutExpired:
        return None, f"timed out after {timeout} s", time.monotonic() - t0
    except OSError as e:
        return None, str(e), time.monotonic() - t0


def short(text, limit=110):
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut + " ..."


def line_with(out, prefix):
    for ln in out.splitlines():
        if ln.strip().startswith(prefix):
            return ln.strip()
    return ""


def tracked_changes():
    code, out, _ = run(["git", "status", "--porcelain", "--untracked-files=no"], 60)
    return None if code != 0 else [ln for ln in out.splitlines() if ln.strip()]


CHECKS = []


def check(name, required=True):
    def deco(fn):
        CHECKS.append((name, required, fn))
        return fn
    return deco


@check("Decisive path: the proposed change is BLOCKED with the Relate path")
def _path():
    code, out, s = run([PY, "-m", "scopemoat", "check", os.path.join("graph", "brightline.rl"),
                        os.path.join("changes", "bi_to_orders.json")], 120)
    ok = code == 1 and "BLOCK" in line_with(out, "VERDICT:") and \
        "bi-dashboards -> orders-api -> checkout-api" in line_with(out, "Relate path:")
    return ok, f"exit {code}; {short(line_with(out, 'Relate path:').split('(')[0]) or short(out.strip()[-120:])}", s


@check("Recorded agent run: clean-checkout replay asserts the exact claim (9 checks)")
def _replay():
    if no_git():
        return None, NO_GIT_MSG, 0.0
    code, out, s = run([PY, "-m", "t3.clean_replay", TRACE], 300)
    passes = sum(1 for ln in out.splitlines() if ln.lstrip().startswith("[PASS]"))
    last = out.strip().splitlines()[-1] if out.strip() else ""
    ok = code == 0 and passes == 9 and ": PASS" in last
    return ok, f"exit {code}; {passes}/9 [PASS]", s


@check("Missing evidence is held for review, not passed (REVIEW REQUIRED, exit 2)")
def _review():
    code, out, s = run([PY, "-m", "scopemoat", "check", os.path.join("fixtures", "t1_segmented.json"),
                        os.path.join("changes", "bi_to_orders.json")], 120)
    ok = code == 2 and "REVIEW REQUIRED" in line_with(out, "VERDICT:")
    return ok, f"exit {code}", s


SHALLOW_MSG = "needs full git history: clone without --depth (not a ZIP download), or run git fetch --unshallow"


NO_GIT_MSG = "needs a git clone (this copy has no .git, e.g. a ZIP download)"


def no_git():
    """True when this copy has no .git at ROOT (for example a ZIP download)."""
    return not os.path.exists(os.path.join(ROOT, ".git"))


def missing_history(pin):
    """True when the T4 pin cannot be checked: no .git, a shallow clone, or the pinned commit is absent."""
    if no_git():
        return True
    code, out, _ = run(["git", "rev-parse", "--is-shallow-repository"], 60)
    if code != 0 or out.strip() == "true":
        return True
    code, _, _ = run(["git", "cat-file", "-e", pin + "^{commit}"], 60)
    return code != 0


@check("T4 benchmark: rescoring the recorded runs reproduces report.json byte for byte")
def _t4():
    from t4 import harness
    if missing_history(harness.PIN):
        return None, SHALLOW_MSG, 0.0
    code, out, s = run([PY, "-m", "t4.run", "score", "--batch", "live1"], 300)
    if code != 0:
        return False, f"score exit {code}: {short(out.strip()[-120:])}", s
    d, dout, s2 = run(["git", "diff", "--exit-code", "--quiet", "--", "t4/runs/live1/report.json"], 60)
    return d == 0, "identical" if d == 0 else "report.json differs from the committed record (restore: git checkout -- t4/runs/live1/report.json)", s + s2


@check("T5 agent A/B: rescoring the committed fri4 run reproduces report.json byte for byte")
def _t5():
    if no_git():
        return None, NO_GIT_MSG, 0.0
    code, out, s = run([PY, "-m", "t5.score", "fri4"], 300)
    if code != 0:
        return False, f"score exit {code}: {short(out.strip()[-120:])}", s
    d, dout, s2 = run(["git", "diff", "--exit-code", "--quiet", "--", "t5/runs/fri4/report.json"], 60)
    return d == 0, "identical" if d == 0 else "report.json differs from the committed record (restore: git checkout -- t5/runs/fri4/report.json)", s + s2


@check("Baseline comparison: rerun of the frozen comparison equals the committed results")
def _baselines():
    rerun = os.path.join(ROOT, "blind", "baselines", "results_rerun.json")
    if os.path.exists(rerun):
        os.remove(rerun)
    code, out, s = run([PY, os.path.join("blind", "baselines", "compare.py")], 600)
    try:
        import json
        with open(rerun, encoding="utf-8") as f:
            a = json.load(f)
        with open(os.path.join(ROOT, "blind", "baselines", "results.json"), encoding="utf-8") as f:
            b = json.load(f)
        same = a == b
    except (OSError, ValueError) as e:
        return False, f"exit {code}; {short(e)}", s
    return code == 0 and same, f"exit {code}; {'identical' if same else 'DIFFERENT'} ({len(a.get('rows', []))} cases)", s


@check("Relate queries reproduce every in-scope class the Python rules compute (second implementation)")
def _relate_classes():
    code, out, s = run([PY, "-m", "experiments.relate_classes_parity"], 600)
    return code == 0, short(line_with(out, "states identical") or out.strip()[-120:]), s


@check("Google PCI on GKE blueprint reconstruction (W3): every label matches and both providers agree")
def _w3():
    code, out, s = run([PY, "-m", "experiments.w3_gke.run"], 300)
    return code == 0, short(line_with(out, "Result:") or out.strip()[-120:]), s


@check("PCI SSC 2017 scoping examples: 8 of 10 labels matched, none looser than the SSC (documented result)")
def _ssc2017():
    code, out, s = run([PY, "-m", "experiments.ssc_examples.run"], 300)
    ok = "Result: 8/10" in out and "Looser than the SSC: 0;" in out
    return ok, short(line_with(out, "Looser than") or out.strip()[-120:]), s


@check("PCI SSC Modern Network Architectures supplement (Sept 2024) examples: every scored label matches and both providers agree")
def _ssc2024():
    code, out, s = run([PY, "-m", "experiments.ssc_2024.run"], 300)
    return code == 0, short(line_with(out, "Result:") or out.strip()[-120:]), s


@check("Twin P01: one recorded fact changes Relate's answer and the verdict (BLOCK to REVIEW REQUIRED)")
def _twin_replay():
    code, out, s = run([PY, "-m", "experiments.twin_replay"], 300)
    return code == 0, short(line_with(out, "Result:") or out.strip()[-120:]), s


# Both provider-reference checks import provider_reference/run.py's own functions in a child process; nothing is
# copied here, nothing under provider_reference/ is written (output goes to a temp folder that is then deleted),
# and run.py's main() (the run-once entry point) is never called.
PROVREF_RESCORE = r"""
import json, os, shutil, sys, tempfile
sys.path.insert(0, "provider_reference")
import run as P
tmp = tempfile.mkdtemp(prefix="scopemoat-verify-provref-")
try:
    out = P.score(os.path.join("provider_reference", "results", "raw"), tmp, echo=False)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
h = out["headline"]
unres = sum(r["outcome"] == "other" and r["engine"] == "UNRESOLVED" for r in out["labels"])
got = (h["match"], h["stricter"], h["looser"], unres, h["other"], h["denominator"])
print("Rescored: %d match, %d stricter, %d looser, %d UNRESOLVED (other results: %d) of %d" % got)
sys.exit(0 if got == (15, 3, 0, 7, 7, 25) else 1)
"""

PROVREF_FRESH = r"""
import json, os, shutil, sys
sys.path.insert(0, "provider_reference")
import run as P
bad, n = [], 0
for name in P.PRIMARY:
    with open(os.path.join("provider_reference", "results", "raw", name + ".json"), encoding="utf-8") as f:
        committed = json.load(f)
    rec = P.engine_raw(name, P.graph_path(name))
    shutil.rmtree(os.path.dirname(rec["store_path"]), ignore_errors=True)
    for key in ("classes_python", "classes_relate"):
        if rec[key] != committed[key]:
            bad.append("%s %s" % (name, key))
    n += len(rec["classes_python"])
print("Fresh run: %d graphs, %d systems; %s" % (len(P.PRIMARY), n,
      "classes identical to the committed raw outputs" if not bad else "DIFFERENT: " + ", ".join(bad)))
sys.exit(0 if not bad else 1)
"""


@check("Provider reference: rescoring committed outputs gives 15 match, 3 stricter, 0 looser, 7 UNRESOLVED of 25")
def _provref_rescore():
    code, out, s = run([PY, "-c", PROVREF_RESCORE], 120)
    return code == 0, short(line_with(out, "Rescored:") or out.strip()[-120:]), s


PROVREF_BASELINES = r"""
import os, shutil, sys, tempfile
sys.path.insert(0, "provider_reference")
import run as P
want = {"B1": (18, 0, 7, 0, 25), "B2": (20, 4, 1, 0, 25)}
got, ok = {}, True
for arm in ("B1", "B2"):
    tmp = tempfile.mkdtemp(prefix="scopemoat-verify-baseline-")
    try:
        out = P.score(os.path.join("provider_reference", "baselines", "raw_" + arm), tmp, echo=False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    h = out["headline"]
    unres = sum(r["outcome"] == "other" and r["engine"] == "UNRESOLVED" for r in out["labels"])
    got[arm] = (h["match"], h["stricter"], h["looser"], unres, h["denominator"])
    ok = ok and got[arm] == want[arm] and h["other"] == 0
print("Baselines: " + "; ".join("%s %d match, %d stricter, %d looser, %d UNRESOLVED of %d" % ((a,) + got[a]) for a in got))
sys.exit(0 if ok else 1)
"""


@check("Provider reference baselines: rescoring committed outputs gives B1 18 match, 0 stricter, 7 looser, 0 UNRESOLVED "
       "and B2 20 match, 4 stricter, 1 looser, 0 UNRESOLVED of 25")
def _provref_baselines():
    code, out, s = run([PY, "-c", PROVREF_BASELINES], 120)
    return code == 0, short(line_with(out, "Baselines:") or out.strip()[-120:], 160), s


@check("Provider reference: a fresh engine run on the frozen graphs reproduces the committed classes")
def _provref_fresh():
    code, out, s = run([PY, "-c", PROVREF_FRESH], 300)
    return code == 0, short(line_with(out, "Fresh run:") or out.strip()[-120:]), s


@check("Browser explorer data is current with the engine at this checkout")
def _explorer():
    if no_git():
        return None, NO_GIT_MSG, 0.0
    code, out, s = run([PY, "-m", "explorer.build_export", "--check"], 300)
    return code == 0, short(out.strip().splitlines()[-1].split("(")[0]) if out.strip() else f"exit {code}", s


@check("Browser explorer: Relate's WebAssembly build matches relate-db row for row", required=False)
def _parity():
    node = shutil.which("node")
    if not node:
        return None, "Node.js not found; run `node explorer/parity.mjs` where Node is installed", 0.0
    code, out, s = run([node, os.path.join("explorer", "parity.mjs")], 120)
    return code == 0, short(line_with(out, "Parity:")) or short(out.strip()[-120:]), s


@check("Browser explorer: each state holds exactly the two graphs the gate queried (path query and class queries, every node and relationship)", required=False)
def _same_graph():
    if no_git():
        return None, NO_GIT_MSG, 0.0
    if not shutil.which("node"):
        return None, "Node.js not found; run `python -m explorer.same_graph` where Node is installed", 0.0
    code, out, s = run([PY, "-m", "explorer.same_graph"], 300)
    return code == 0, short(line_with(out, "same graph:")) or short(out.strip()[-120:]), s


@check("Browser scope page: its data is current with the engine at this checkout")
def _classes_data():
    code, out, s = run([PY, "-m", "explorer.build_classes", "--check"], 300)
    return code == 0, short(out.strip().splitlines()[-1]) if out.strip() else f"exit {code}", s


@check("Browser scope page: Relate's WebAssembly build computes the same in-scope classes as the Python rules", required=False)
def _classes_wasm():
    node = shutil.which("node")
    if not node:
        return None, "Node.js not found; run `node explorer/classes_parity.mjs` where Node is installed", 0.0
    code, out, s = run([node, os.path.join("explorer", "classes_parity.mjs")], 120)
    return code == 0, short(line_with(out, "Scope parity:")) or short(out.strip()[-120:]), s


@check("Markdown copy of the baseline (graph/brightline-md): same nodes, relationships and query answers as graph/brightline.rl")
def _markdown_copy():
    code, out, s = run([PY, "-m", "experiments.markdown_parity"], 120)
    return code == 0, short(line_with(out, "markdown copy:") or out.strip()[-120:]), s


@check("Store schema: queries/schema.cypher constraints hold on a copy of graph/brightline.rl, docs/schema.svg is Relate's db.schema.visualization()", required=False)
def _schema():
    code, out, s = run([PY, "-m", "experiments.schema_check"], 120)
    return code == 0, short(line_with(out, "SCHEMA:") + " | " + line_with(out, "graph/brightline.rl sha256"), 160), s


@check("Relate's own MCP server serves the store read-only (rejects a write, store unchanged)", required=False)
def _relate_mcp():
    if not shutil.which("relate"):
        return None, "Relate CLI not found; install it (README step 5) and run `python -m experiments.relate_mcp_probe`", 0.0
    code, out, s = run([PY, "-m", "experiments.relate_mcp_probe"], 120)
    return code == 0, short(line_with(out, "4 write attempt:")[:60] + " | " + line_with(out, "PROBE:")), s


def main():
    before = tracked_changes()
    print(f"ScopeMoat verify: {len(CHECKS)} checks, Python {sys.version.split()[0]}, {sys.platform}")
    failed = 0
    optional = {"PASS": 0, "FAIL": 0, "SKIPPED": 0}
    for name, required, fn in CHECKS:
        ok, detail, secs = fn()
        tag = "SKIPPED" if ok is None else ("PASS" if ok else "FAIL")
        if ok is False and required:
            failed += 1
        if not required:
            optional[tag] += 1
        print(f"[{tag}] {name} ({secs:.1f} s): {detail}")
    after = tracked_changes()
    if before is not None and after is not None and after != before:
        failed += 1
        print("[FAIL] Tracked files changed during verification: " + "; ".join(after))
    print(f"optional checks (browser parity, schema, MCP; not counted below): {optional['PASS']} PASS, "
          f"{optional['FAIL']} FAIL, {optional['SKIPPED']} SKIPPED")
    print(f"verify: {'PASS' if not failed else 'FAIL'} ({failed} failed). Scoping aid on the modeled graph only, "
          "not a QSA assessment; Brightline data fictional.")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
