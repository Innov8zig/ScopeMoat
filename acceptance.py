"""Acceptance check. Runs the real CLI (python -m scopeguard check ...) and asserts outcomes.

Exit code 0 only if every REQUIRED check passes. PENDING checks belong to later
milestones and are listed but do not affect the exit code.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
results = []


def run(fixture, change):
    p = subprocess.run(
        [sys.executable, "-m", "scopeguard", "check", f"fixtures/{fixture}.json", f"changes/{change}.json"],
        cwd=HERE, capture_output=True, text=True, encoding="utf-8",
    )
    return p.returncode, p.stdout + p.stderr


def section(out, title):
    """Lines under a heading like 'Enters scope:' until the next unindented line."""
    lines, on = [], False
    for line in out.splitlines():
        if line.startswith(title):
            on = True
            continue
        if on and not line.startswith(" "):
            break
        if on:
            lines.append(line.strip())
    return lines


def names(lines):
    """System names from lines like '[R4] bi-dashboards (other in scope): ...'."""
    return [l.split("] ", 1)[1].split(" (", 1)[0] for l in lines if l.startswith("[")]


def check(name, ok, evidence, required=True):
    status = "PASS" if ok else "FAIL"
    results.append((name, status, required))
    print(f"[{status}] {name}: {evidence}")


def pending(name, why):
    results.append((name, "PENDING", False))
    print(f"[PENDING] {name}: {why}")


# T1: same change, architecture decides.
code_o, out_o = run("t1_open", "bi_to_orders")
code_s, out_s = run("t1_segmented", "bi_to_orders")
code_m, out_m = run("t1_missing", "bi_to_orders")
bi_path = "bi-dashboards -> orders-api -> checkout-api"
check("T1a BI outside scope before the change (open and segmented baselines)",
      "bi-dashboards" not in out_o.split("VERDICT")[0] and "bi-dashboards" not in out_s.split("VERDICT")[0],
      "BI absent from both baselines' in-scope sets")
entered_o = section(out_o, "Enters scope:")
check("T1b open baseline: BLOCK, only BI enters, via the expected path",
      code_o == 1 and names(entered_o) == ["bi-dashboards"] and "[R4]" in entered_o[0] and bi_path in entered_o[0],
      f"exit {code_o}; {entered_o}")
check("T1c segmented baseline: PASS, BI stays outside",
      code_s == 0 and "VERDICT:  PASS: no modeled scope expansion" in out_s and not section(out_s, "Enters scope:"),
      f"exit {code_s}; {[l for l in out_s.splitlines() if l.startswith('VERDICT')]}")
review_m = section(out_m, "Review required")
check("T1d missing evidence: REVIEW REQUIRED, names BI and the link",
      code_m == 2 and names(review_m) == ["bi-dashboards"]
      and "Missing segmentation evidence: orders-api -- checkout-api" in out_m,
      f"exit {code_m}; {review_m}")

# Unknown endpoints and errors never pass.
code_u, out_u = run("brightline", "unknown_endpoint")
check("T1e unknown endpoint: REVIEW REQUIRED",
      code_u == 2 and "unknown system 'payments-replica'" in out_u and "PASS" not in out_u,
      f"exit {code_u}")
code_e, out_e = run("brightline", "invalid_json")
check("T1f unreadable change file: ERROR, exit 3, no pass shown",
      code_e == 3 and "VERDICT:  ERROR" in out_e and "PASS" not in out_e,
      f"exit {code_e}")
code_b, out_b = run("bad_override", "bi_to_orders")
check("T1g fixture overriding a link that does not exist: ERROR, exit 3",
      code_b == 3 and "VERDICT:  ERROR" in out_b and "PASS" not in out_b,
      f"exit {code_b}")

# T5: PCI language and flows.
code_k, out_k = run("brightline", "pan_to_siem")
entered_k = section(out_k, "Enters scope:")
moved_k = section(out_k, "Moves into the CDE:")
sys.path.insert(0, HERE)
import relate  # noqa: E402
from scopeguard import environment  # noqa: E402
from scopeguard.engine import compute_scope  # noqa: E402
conn = relate.connect(":memory:")
environment.load(conn)
ad = compute_scope(conn).get("active-directory")
flows = list(conn.execute("MATCH (:System)-[f:SENDS]-(:System {name:'active-directory'}) RETURN count(f) AS c"))[0]["c"]
conn.close()
check("T5a security-impacting without any data flow: AD in scope via R3, not CDE",
      ad is not None and ad.rule == "R3" and ad.category == "other in scope" and flows == 0,
      f"active-directory rule {ad.rule if ad else None}, {flows} data flows")
check("T5b output separates CDE from other in-scope systems",
      "Before:   7 CDE, 4 other in scope" in out_k and "After:    13 CDE, 15 other in scope" in out_k,
      "Before 7 CDE / 4 other; after 13 CDE / 15 other")
check("T5f entering scope and moving into the CDE reported separately",
      code_k == 1
      and sorted(names(moved_k)) == ["active-directory", "jump-host", "patch-server", "siem"]
      and "siem" not in names(entered_k) and "backup-server" in names(entered_k)
      and not set(names(moved_k)) & set(names(entered_k)),
      f"{len(entered_k)} enter, {len(moved_k)} move into CDE: {sorted(names(moved_k))}")
code_p, out_p = run("brightline", "pan_to_warehouse")
code_t, out_t = run("brightline", "tokenized_redesign")
removed = section(out_t, "Removed from the replaced proposal:")
check("T5d PAN proposal blocked; warehouse becomes CDE",
      code_p == 1 and "[R1] data-warehouse (CDE)" in out_p, f"exit {code_p}")
check("T5d tokenized redesign: PASS, shows removed PAN flow and remaining dependencies",
      code_t == 0 and "- SENDS checkout-api -> data-warehouse (PAN)" in removed
      and "SENDS <- orders-api (TOKEN)" in out_t and "Remaining dependencies" in out_t,
      f"exit {code_t}; removed {removed}")
check("T5e pass wording", "VERDICT:  PASS: no modeled scope expansion" in out_t and "compliant" not in out_t.lower(),
      "uses 'no modeled scope expansion', never 'compliant'")

# T2 (store): the persistent baseline in graph/brightline.rl.
import glob  # noqa: E402
import hashlib  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
from scopeguard import store  # noqa: E402

STORE = os.path.join(HERE, "graph", "brightline.rl")


def run_path(baseline, change):
    p = subprocess.run(
        [sys.executable, "-m", "scopeguard", "check", baseline, f"changes/{change}.json"],
        cwd=HERE, capture_output=True, text=True, encoding="utf-8",
    )
    return p.returncode, p.stdout + p.stderr


def graph_dir_state():
    return {f: hashlib.sha256(open(f, "rb").read()).hexdigest()
            for f in sorted(glob.glob(os.path.join(HERE, "graph", "**"), recursive=True)) if os.path.isfile(f)}


if not os.path.isfile(STORE):
    check("T2a store present and matches environment.py", False, f"missing {STORE}; run: python -m scopeguard build-store")
else:
    check("T2a store present and matches environment.py", store.matches_source(STORE),
          f"graph/brightline.rl sha256 {store.sha256(STORE)[:12]}")
    state_before = graph_dir_state()
    same, diffs = True, []
    for change in ("bi_to_orders", "pan_to_warehouse", "tokenized_redesign", "pan_to_siem",
                   "unknown_endpoint", "invalid_json"):
        c1, o1 = run("brightline", change)
        c2, o2 = run_path("graph/brightline.rl", change)
        body1, body2 = o1.split("\n", 1)[-1], o2.split("\n", 1)[-1]
        if c1 != c2 or body1 != body2:
            same = False
            diffs.append(change)
    check("T2b store gives the same verdicts and findings as the in-memory fixture",
          same, "6 changes identical" if same else f"differs on {diffs}")
    state_after = graph_dir_state()
    check("T2c store unchanged after every check (bytes and file list)",
          state_before == state_after, f"{len(state_after)} file(s) in graph/, hashes identical")

tmp = tempfile.mkdtemp(prefix="scopeguard-t2-")
try:
    code_n, out_n = run_path(os.path.join(tmp, "absent.rl"), "bi_to_orders")
    check("T2d missing store: ERROR, exit 3, no pass shown",
          code_n == 3 and "VERDICT:  ERROR" in out_n and "PASS" not in out_n, f"exit {code_n}")
    junk = os.path.join(tmp, "corrupt.rl")
    with open(junk, "wb") as f:
        f.write(b"not a relate store" * 100)
    code_c, out_c = run_path(junk, "bi_to_orders")
    check("T2e corrupt store: ERROR, exit 3, no pass shown",
          code_c == 3 and "VERDICT:  ERROR" in out_c and "PASS" not in out_c, f"exit {code_c}")
    rogue = os.path.join(tmp, "rogue.rl")
    store.build(rogue)
    rconn = relate.connect(rogue)
    rconn.execute("CREATE (:Firewall {name:'fw-1'})")
    rconn.close()
    code_r, out_r = run_path(rogue, "bi_to_orders")
    check("T2f store with an unsupported label: ERROR, never judged on a partial graph",
          code_r == 3 and "unsupported node label" in out_r and "PASS" not in out_r, f"exit {code_r}")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# T2 (gate): the staged deploy/compose.yaml, judged in throwaway git repos.
import yaml  # noqa: E402

BASE_COMPOSE = open(os.path.join(HERE, "deploy", "compose.yaml"), encoding="utf-8").read()
GIT_ID = ["-c", "user.name=ScopeGuard Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]


def compose_with(**services):
    """Baseline compose with some services' networks replaced (None removes the service)."""
    doc = yaml.safe_load(BASE_COMPOSE)
    for name, nets in services.items():
        name = name.replace("_", "-")
        if nets is None:
            doc["services"].pop(name, None)
        else:
            doc["services"].setdefault(name, {})["networks"] = nets
            for n in nets:
                doc["networks"].setdefault(n, {})
    return yaml.safe_dump(doc, sort_keys=False)


class Repo:
    def __init__(self, store_path=STORE, head_compose=BASE_COMPOSE):
        self.dir = tempfile.mkdtemp(prefix="scopeguard-gate-test-")
        self.git("init", "-q")
        self.git("config", "core.hooksPath", ".git/hooks")  # never touch global hooks
        os.makedirs(os.path.join(self.dir, "graph"))
        shutil.copy(store_path, os.path.join(self.dir, "graph", "brightline.rl"))
        shutil.copy(os.path.join(HERE, ".gitattributes"), os.path.join(self.dir, ".gitattributes"))
        self.write(head_compose)
        self.git("add", "-A")
        self.git(*GIT_ID, "commit", "-q", "--no-verify", "-m", "baseline")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.dir, capture_output=True, text=True)

    def write(self, text):
        os.makedirs(os.path.join(self.dir, "deploy"), exist_ok=True)
        with open(os.path.join(self.dir, "deploy", "compose.yaml"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def stage(self, text):
        self.write(text)
        self.git("add", "deploy/compose.yaml")

    def gate(self, crash=False):
        env = dict(os.environ, PYTHONPATH=HERE)
        cmd = [sys.executable, "-m", "scopeguard", "gate"]
        if crash:
            cmd = [sys.executable, "-c",
                   "import sys, scopeguard.engine as e\n"
                   "def boom(*a, **k): raise RuntimeError('simulated checker failure')\n"
                   "e.evaluate = boom\n"
                   "from scopeguard import gate\n"
                   "sys.exit(gate.main([]))"]
        p = subprocess.run(cmd, cwd=self.dir, env=env, capture_output=True, text=True, encoding="utf-8")
        return p.returncode, p.stdout + p.stderr

    def head(self):
        return self.git("rev-parse", "HEAD").stdout.strip()

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


RISKY = compose_with(bi_dashboards=["bi-net", "checkout-net"])   # BI joins the checkout network
HARMLESS = compose_with(ml_notebooks=["ml-net", "bi-net"])      # notebooks join the BI network
MOVE = compose_with(bi_dashboards=["checkout-net"])             # BI leaves bi-net, joins checkout-net
REMOVE_ONLY = compose_with(ml_notebooks=["ml-only"])            # notebooks lose their warehouse link
repos = []
try:
    r = Repo(); repos.append(r)
    code, out = r.gate()
    check("T2g no staged compose change: PASS", code == 0 and "no staged change" in out, f"exit {code}")

    r.stage(RISKY)
    code, out = r.gate()
    entered = names(section(out, "Enters scope:"))
    check("T2h staged risky change: BLOCK, BI enters via the new open link",
          code == 1 and "+ bi-dashboards -- checkout-api (open, share checkout-net)" in out
          and "bi-dashboards" in entered, f"exit {code}; {len(entered)} enter")

    r.write(BASE_COMPOSE)  # working copy reverted, risky version still staged
    code, out = r.gate()
    check("T2i staged risky, working copy clean: still BLOCK (the index is what is checked)",
          code == 1, f"exit {code}")

    r.stage(HARMLESS)
    r.write(RISKY)  # risky edit in the working copy only
    code, out = r.gate()
    check("T2j staged harmless, risky edit unstaged: PASS (unstaged edits are ignored)",
          code == 0 and "VERDICT:  PASS: no modeled scope expansion" in out
          and "checkout-net" not in out, f"exit {code}")

    r.stage(MOVE)
    code, out = r.gate()
    entered = names(section(out, "Enters scope:"))
    check("T2k add one link, remove another: both applied in one judgment",
          code == 1 and "- bi-dashboards -- data-warehouse (no longer share bi-net)" in out
          and "bi-dashboards" in entered and "data-warehouse" not in entered,
          f"exit {code}; enters {entered}")

    r.stage(REMOVE_ONLY)
    code, out = r.gate()
    check("T2l removal only: PASS", code == 0 and "- data-warehouse -- ml-notebooks" in out, f"exit {code}")

    r.stage("services: [unclosed\n")
    code, out = r.gate()
    check("T2m staged file is not valid YAML: ERROR, exit 3, no pass shown",
          code == 3 and "VERDICT:  ERROR" in out and "PASS" not in out, f"exit {code}")

    r.stage(BASE_COMPOSE.replace("    image: brightline/bi:5.3\n", "    image: brightline/bi:5.3\n    network_mode: host\n"))
    code, out = r.gate()
    check("T2n unmodeled setting (network_mode: host): REVIEW REQUIRED",
          code == 2 and "network_mode" in out and "PASS" not in out, f"exit {code}")

    r.stage(RISKY)
    code, out = r.gate(crash=True)
    check("T2o checker exception: ERROR, exit 3, no pass shown",
          code == 3 and "simulated checker failure" in out and "PASS" not in out, f"exit {code}")

    with open(os.path.join(r.dir, "graph", "brightline.rl"), "ab") as f:
        f.write(b"\0")
    r.git("add", "graph/brightline.rl")
    r.stage(HARMLESS)
    code, out = r.gate()
    check("T2p commit that also edits the store: REVIEW REQUIRED",
          code == 2 and "also changes graph/brightline.rl" in out, f"exit {code}")
    r.git("reset", "-q", "HEAD", "--", "graph/brightline.rl")
    r.git("checkout", "--", "graph/brightline.rl")

    missing_store = os.path.join(r.dir, "missing.rl")
    store.build(missing_store, overrides={("checkout-api", "orders-api"): "missing"},
                description="Brightline with no segmentation evidence for checkout-api -- orders-api (test)")
    m = Repo(store_path=missing_store); repos.append(m)
    m.stage(compose_with(hr_system=["orders-db-net"]))
    code, out = m.gate()
    review = names(section(out, "Review required"))
    check("T2q missing segmentation evidence at HEAD: REVIEW REQUIRED, names the system and the link",
          code == 2 and review == ["hr-system"]
          and "Missing segmentation evidence: orders-api -- checkout-api" in out, f"exit {code}; {review}")

    d = Repo(head_compose=RISKY); repos.append(d)
    d.stage(HARMLESS)
    code, out = d.gate()
    check("T2r compose.yaml at HEAD disagrees with the store: REVIEW REQUIRED",
          code == 2 and "disagrees with the baseline store" in out, f"exit {code}")

    h = Repo(); repos.append(h)
    env = dict(os.environ, PYTHONPATH=HERE)
    subprocess.run([sys.executable, "-c", "from scopeguard import gate; gate.install_hook()"],
                   cwd=h.dir, env=env, capture_output=True)
    before = h.head()
    h.stage(RISKY)
    blocked = h.git(*GIT_ID, "commit", "-q", "-m", "BI joins checkout-net")
    after_block = h.head()
    h.stage(HARMLESS)
    allowed = h.git(*GIT_ID, "commit", "-q", "-m", "notebooks join bi-net")
    check("T2s pre-commit hook blocks the risky commit and allows the harmless one (local check)",
          blocked.returncode != 0 and after_block == before
          and allowed.returncode == 0 and h.head() != before,
          f"risky commit exit {blocked.returncode}, harmless commit exit {allowed.returncode}")
finally:
    for r in repos:
        r.close()
pending("T3 agent repair", "after T2")
pending("T4 benchmark", "after T3; expectations reviewed by Daniel first")

failed = [n for n, s, req in results if req and s != "PASS"]
print(f"\nRequired: {sum(1 for _, s, r in results if r and s == 'PASS')} passed, {len(failed)} failed.")
sys.exit(1 if failed else 0)
