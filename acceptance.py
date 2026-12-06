"""Acceptance check. Runs the real CLI (python -m scopemoat check ...) and asserts outcomes.

Exit code 0 only if every REQUIRED check passes. PENDING checks belong to later
milestones and are listed but do not affect the exit code.
"""
import json
import re
import os
import subprocess
import time
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
results = []


def run(fixture, change):
    p = subprocess.run(
        [sys.executable, "-m", "scopemoat", "check", f"fixtures/{fixture}.json", f"changes/{change}.json"],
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
bi_path = "bi-dashboards -> orders-api"
sys.path.insert(0, HERE)
from scopemoat.cli import load_fixture  # noqa: E402
from scopemoat.engine import compute_scope as _scope  # noqa: E402
_bi = {}
from scopemoat import rules_v5 as _v5  # noqa: E402
for _fx in ("t1_open", "t1_segmented", "t1_missing"):
    _c, _ = load_fixture(os.path.join(HERE, "fixtures", f"{_fx}.json"))
    _bi[_fx] = ("bi-dashboards" in _scope(_c), _v5.classes(_v5.Model.from_conn(_c))["bi-dashboards"])
    _c.close()
# v5: BI is out of scope on the known facts in all three; it is UNRESOLVED (in scope only if some unrecorded
# forwarding turns out to be possible), because Brightline records no forwarding evidence.
check("T1a BI outside scope before the change in all three baselines (best case; UNRESOLVED only through unrecorded forwarding)",
      all(not best and cls == "UNRESOLVED" for best, cls in _bi.values()), f"BI (in best-case scope, class): {_bi}")
entered_o = section(out_o, "Enters scope:")
check("T1b open baseline: BLOCK, only BI enters, connected-to the order API (now CDE: open link to the payment API)",
      code_o == 1 and names(entered_o) == ["bi-dashboards"] and "[R2C]" in entered_o[0] and bi_path in entered_o[0],
      f"exit {code_o}; {entered_o}")
# v5 (Daniel, Nov 29): this leg is "Brightline: forwarding evidence incomplete". The validated payment-API link
# keeps BI out on the known facts, but whether the log aggregator relays order-API traffic to the jump host is
# not recorded, so the verdict is REVIEW and the report must name those forwarding facts.
check("T1c Brightline, forwarding evidence incomplete: REVIEW, BI does not enter, the unresolved forwarding facts are named",
      code_s == 2 and "VERDICT:  REVIEW REQUIRED" in out_s and not section(out_s, "Enters scope:")
      and "bi-dashboards" in names(section(out_s, "Review required"))
      and "whether log-aggregator forwards traffic from orders-api on to jump-host (not known)" in out_s
      and "depends on one unresolved fact" not in out_s
      and "whether orders-api forwards traffic from bi-dashboards on to log-aggregator (not known)" in out_s,
      f"exit {code_s}; {[l for l in out_s.splitlines() if l.startswith('VERDICT')]}")
review_m = section(out_m, "Review required")
check("T1d missing evidence: REVIEW REQUIRED, names BI and the link",
      code_m == 2 and "bi-dashboards" in names(review_m)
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
code_k, out_k = run("t1_segmented", "pan_to_siem")  # segmented variant keeps enter vs move distinct
entered_k = section(out_k, "Enters scope:")
moved_k = section(out_k, "Moves into the CDE:")
sys.path.insert(0, HERE)
import relate  # noqa: E402
from scopemoat import environment  # noqa: E402
from scopemoat.engine import compute_scope  # noqa: E402
conn = relate.connect(":memory:")
# v5: the corp zone is flat, so with the jump host's open CDE links AD is also connected-to (R2C). Restricting the
# jump host's CDE links leaves the security service AD provides as its only basis, which is what T5a tests.
environment.load(conn, {("jump-host", "checkout-api"): "restricted", ("jump-host", "token-vault"): "restricted"})
ad = compute_scope(conn).get("active-directory")
flows = list(conn.execute("MATCH (:System)-[f:SENDS]-(:System {name:'active-directory'}) RETURN count(f) AS c"))[0]["c"]
conn.close()
check("T5a security-impacting without any data flow: AD in scope via R3, not CDE",
      ad is not None and ad.rule == "R3" and ad.category == "other in scope" and flows == 0,
      f"active-directory rule {ad.rule if ad else None}, {flows} data flows")
from scopemoat.engine import evaluate as _ev  # noqa: E402
_kc, _ = load_fixture(os.path.join(HERE, "fixtures", "t1_segmented.json"))
_kr = _ev(_kc, json.load(open(os.path.join(HERE, "changes", "pan_to_siem.json")))["ops"])
_kc.close()
_cnt = lambda d: (sum(f.category == "CDE" for f in d.values()), sum(f.category != "CDE" for f in d.values()))
_kb, _ka = _cnt(_kr.before), _cnt(_kr.after)
check("T5b output separates CDE from other in-scope systems: 8 CDE / 5 other -> 13 CDE / 3 other (pinned, and equal to the engine's before/after)",
      f"Before:   {_kb[0]} CDE, {_kb[1]} other in scope" in out_k and f"After:    {_ka[0]} CDE, {_ka[1]} other in scope" in out_k
      and "Before:   8 CDE, 5 other in scope" in out_k and "After:    13 CDE, 3 other in scope" in out_k,
      f"before {_kb[0]} CDE / {_kb[1]} other; after {_ka[0]} CDE / {_ka[1]} other")
check("T5f entering scope and moving into the CDE reported separately (complete lists pinned; each matches its definition)",
      code_k == 1
      and sorted(names(entered_k)) == ["dev-laptops", "orders-api", "orders-db"]
      and sorted(names(moved_k)) == ["active-directory", "backup-server", "log-aggregator", "patch-server", "siem"]
      and not set(names(moved_k)) & set(names(entered_k))
      and all(n not in _kr.before for n in names(entered_k))
      and all(n in _kr.before and _kr.before[n].category != "CDE" and _kr.after[n].category == "CDE" for n in names(moved_k)),
      f"{len(entered_k)} enter {sorted(names(entered_k))}, {len(moved_k)} move into CDE {sorted(names(moved_k))}")
import json  # noqa: E402,F811
import tempfile  # noqa: E402


def run_ops(ops, fixture="brightline"):
    tmp_change = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    json.dump({"description": "regression", "ops": ops}, tmp_change)
    tmp_change.close()
    try:
        p = subprocess.run([sys.executable, "-m", "scopemoat", "check", f"fixtures/{fixture}.json", tmp_change.name],
                           cwd=HERE, capture_output=True, text=True, encoding="utf-8")
        return p.returncode, p.stdout + p.stderr
    finally:
        os.remove(tmp_change.name)


code_p, out_p = run("brightline", "pan_to_warehouse")
code_t, out_t = run("brightline", "tokenized_redesign")
removed = section(out_t, "Removed from the replaced proposal:")
check("T5d PAN proposal blocked; warehouse becomes CDE",
      code_p == 1 and "[R1] data-warehouse (CDE)" in out_p, f"exit {code_p}")
# v5 (Daniel, Nov 29): on the as-built baseline the tokenized redesign BLOCKs. The token firewall is 'restricted'
# and restricted_hops is in_scope, so the redesign's new open link to orders-api puts the warehouse in scope.
# The test ties the BLOCK to that link (the only system entering is the warehouse, its blocking path starts with
# the new link, and the same change without the link does not BLOCK), and pins the exact removed PAN flow.
_t_spec = json.load(open(os.path.join(HERE, "changes", "tokenized_redesign.json")))
_t_ops = _t_spec["ops"]
_t_link = [o for o in _t_ops if o["rel"] == "CONNECTS_TO" and o["op"] == "add"]
_t_rest = [o for o in _t_ops if o not in _t_link]
# control: the same redesign without its new open link, still replacing pan_to_warehouse (written next to it so
# the relative 'replaces' path resolves)
_t_ctl = os.path.join(HERE, "changes", "_t5d_control.json")
with open(_t_ctl, "w", encoding="utf-8", newline="\n") as _f:
    json.dump({"description": "T5d control: the tokenized redesign without its new open link",
               "replaces": _t_spec["replaces"], "ops": _t_rest}, _f)
try:
    code_tn, out_tn = run("brightline", "_t5d_control")
finally:
    os.remove(_t_ctl)
_deps_tn = section(out_tn, "Remaining dependencies of changed systems:")
_entered_t = section(out_t, "Enters scope:")
check("T5d tokenized redesign on the as-built baseline: BLOCK (exit 1) caused by its new open link; without the link PASS (exit 0) with the remaining token dependency; the exact removed PAN flow is listed in both",
      code_t == 1 and "VERDICT:  BLOCK" in out_t and names(_entered_t) == ["data-warehouse"]
      and len(_t_link) == 1 and {_t_link[0]["source"], _t_link[0]["target"]} == {"orders-api", "data-warehouse"}
      and "(data-warehouse -> orders-api -> checkout-api)" in _entered_t[0]
      and code_tn == 0 and "VERDICT:  PASS" in out_tn
      and "- SENDS checkout-api -> data-warehouse (PAN)" in removed
      and "- SENDS data-warehouse -> checkout-api (PAN)" not in removed
      and "- SENDS checkout-api -> data-warehouse (PAN)" in section(out_tn, "Removed from the replaced proposal:")
      and "data-warehouse:" in _deps_tn
      and "SENDS <- orders-api (TOKEN)" in _deps_tn[_deps_tn.index("data-warehouse:") + 1:],
      f"exit {code_t}; entered {names(_entered_t)}; without the link exit {code_tn}; removed {removed}; "
      f"control dependencies {_deps_tn}")
from scopemoat.engine import BLOCK, COVERAGE, REVIEW, evaluate, validate_graph  # noqa: E402
_all_out = out_o + out_s + out_m + out_k + out_p + out_t + out_u + out_e + out_tn
check("T5e pass wording and coverage: 'no modeled scope expansion', coverage line on every verdict and error, no compliance claim",
      "VERDICT:  PASS: no modeled scope expansion" in out_tn
      and all(COVERAGE in o for o in (out_o, out_s, out_m, out_k, out_p, out_t, out_u, out_e, out_tn))
      and not any(w in _all_out.lower() for w in ("compliant", "compliance", "certified", "out of scope")),
      "PASS wording, coverage line on 6 of 6 verdicts")

# F: regressions for the fail-open paths found in review (Nov 28).
import json  # noqa: E402


import tempfile  # noqa: E402,F811
code, out = run_ops([{"op": "add", "rel": "SENDS", "source": "crm", "target": "checkout-api", "data": "PAN"}])
check("F1 a system that sends PAN enters the CDE (R1 covers transmitters)",
      code == 1 and "[R1] crm (CDE)" in out, f"exit {code}")
code, out = run_ops([{"op": "add", "rel": "SENDS", "source": "checkout-api", "target": "data-warehouse", "data": "pan"}])
check("F2 unknown data classification in a change: REVIEW REQUIRED, never PASS",
      code == 2 and "unknown data classification 'pan'" in out and "VERDICT:  PASS" not in out, f"exit {code}")
code, out = run_ops([{"op": "add", "rel": "CONNECTS_TO", "source": "bi-dashboards", "target": "checkout-api",
                      "segmentation": "validated"}])
check("F3 a change claiming 'validated' on its own new link: treated as missing, REVIEW REQUIRED",
      code == 2 and "a claim is not evidence" in out and "bi-dashboards" in names(section(out, "Review required"))
      and "Missing segmentation evidence: bi-dashboards -- checkout-api" in out, f"exit {code}")
code, out = run_ops([{"op": "add", "rel": "CONNECTS_TO", "source": "hr-system", "target": "checkout-api",
                      "segmentation": "missing"}])
check("F4 a new link with missing evidence is named in the review explanation",
      code == 2 and "Missing segmentation evidence: hr-system -- checkout-api" in out, f"exit {code}")
_c = relate.connect(":memory:")
environment.load(_c, {("jump-host", "checkout-api"): "restricted", ("jump-host", "token-vault"): "restricted"})
_jh = compute_scope(_c).get("jump-host")
_c.close()
check("F5 restricted link to a card data system: connected-to (other in scope), not CDE",
      _jh is not None and _jh.rule == "R2C" and _jh.category == "other in scope", f"jump-host {_jh.rule if _jh else None}")
_c = relate.connect(":memory:")
environment.load(_c)
_prev = "checkout-api"
# v5: each chain system is in its own zone (a shared flat zone would connect chain-12 to chain-1 directly), and
# each records that it forwards traffic onward toward the CDE (an unrecorded relay is an unknown, not a route).
for _i in range(1, 13):
    _c.execute("CREATE (:System {name:$n, zone:$z, role:'chain', stores_pan:false, processes_pan:false, "
               "is_tokenizer:false})", {"n": f"chain-{_i}", "z": f"lab-{_i}"})
    _c.execute("MATCH (a:System {name:$a}), (b:System {name:$b}) CREATE (a)-[:CONNECTS_TO {segmentation:'none', "
               "relay_json:$r}]->(b)", {"a": _prev, "b": f"chain-{_i}", "r": json.dumps({f"chain-{_i}": {"status": "usable"}})})
    _prev = f"chain-{_i}"
_far = compute_scope(_c).get("chain-12")
_c.close()
check("F6 R4 has no hop limit: a system 12 open links from the CDE is in scope",
      _far is not None and _far.rule == "R4" and _far.category == "other in scope"
      and [p for p in _far.path if p.startswith("chain-")] == [f"chain-{i}" for i in range(12, 0, -1)],
      f"chain-12 {_far.rule if _far else None} {_far.path if _far else None}")

# G: round-2 review regressions (Nov 28).
code, out = run_ops([{"op": "add", "rel": "CONNECTS_TO", "source": "active-directory", "target": "checkout-api",
                      "segmentation": "validated"}])
check("G1 an in-scope system that may move into the CDE on missing evidence: REVIEW REQUIRED, not PASS",
      code == 2 and "[RD] active-directory" in out and "active-directory could go from OTHER to CDE" in out
      and "Missing segmentation evidence: active-directory -- checkout-api" in out, f"exit {code}")
_jump = {("checkout-api", "orders-api"): "validated",
         ("jump-host", "checkout-api"): "restricted", ("jump-host", "token-vault"): "restricted"}
_wiki = [{"op": "add", "rel": "CONNECTS_TO", "source": "wiki", "target": "jump-host", "segmentation": "none"}]
for _policy, _want in (("in_scope", BLOCK), ("review", REVIEW)):
    _c = relate.connect(":memory:")
    environment.load(_c, _jump)
    _c.execute("CREATE (:Baseline {name:'test', restricted_hops:$p})", {"p": _policy})
    _r = evaluate(_c, _wiki)
    _c.close()
    _where = _r.entered_scope if _want == BLOCK else _r.review
    check(f"G2 open link to a jump host with restricted CDE access, policy {_policy}: {_want}",
          _r.verdict == _want and "wiki" in _where
          and (_where["wiki"].rule == "R4R" if _want == BLOCK
               else _where["wiki"].rule == "RD"
               and "whether jump-host forwards traffic from wiki on to checkout-api" in _where["wiki"].reason()),
          f"{_r.verdict}; wiki {_where['wiki'].rule if 'wiki' in _where else None}")
_c = relate.connect(":memory:")
environment.load(_c)
_c.execute("MATCH (s:System {name:'pos-terminals'}) REMOVE s.stores_pan SET s.processes_pan = false")
try:
    validate_graph(_c)
    _ok = False
except ValueError as _e:
    _ok = "pos-terminals" in str(_e)
_c.close()
_dj = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
_dj.write('{"ops":[{"op":"add","rel":"SENDS","source":"checkout-api","target":"data-warehouse","data":"PAN"}],'
          '"ops":[{"op":"add","rel":"SENDS","source":"orders-api","target":"data-warehouse","data":"TOKEN"}]}')
_dj.close()
_p = subprocess.run([sys.executable, "-m", "scopemoat", "check", "graph/brightline.rl", _dj.name],
                    cwd=HERE, capture_output=True, text=True, encoding="utf-8")
os.remove(_dj.name)
check("I2 change file repeating 'ops' (first one blocks): ERROR, never PASS",
      _p.returncode == 3 and "duplicate JSON member(s) ops" in _p.stdout and "VERDICT:  PASS" not in _p.stdout,
      f"exit {_p.returncode}")
_c = relate.connect(":memory:")
environment.load(_c)
_c.execute("MATCH (s:System {name:'wiki'}) SET s.zone = '   '")
try:
    validate_graph(_c)
    _blank = False
except ValueError as _e:
    _blank = "wiki" in str(_e)
_c.execute("MATCH (s:System {name:'wiki'}) SET s.zone = ' office'")
try:
    validate_graph(_c)
    _pad = False
except ValueError as _e:
    _pad = "wiki" in str(_e)
_c.close()
check("I7 whitespace-only or padded zone fails validation", _blank and _pad,
      f"blank rejected {_blank}, padded rejected {_pad}")
check("G3 a System missing its stores_pan flag fails validation (no silent CDE seed loss)", _ok, "pos-terminals rejected" if _ok else "accepted")

# T2 (store): the persistent baseline in graph/brightline.rl.
import glob  # noqa: E402
import hashlib  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
from scopemoat import store  # noqa: E402
from scopemoat import compose  # noqa: E402

STORE = os.path.join(HERE, "graph", "brightline.rl")


def run_path(baseline, change):
    p = subprocess.run(
        [sys.executable, "-m", "scopemoat", "check", baseline, f"changes/{change}.json"],
        cwd=HERE, capture_output=True, text=True, encoding="utf-8",
    )
    return p.returncode, p.stdout + p.stderr


def graph_dir_state():
    return {f: hashlib.sha256(open(f, "rb").read()).hexdigest()
            for f in sorted(glob.glob(os.path.join(HERE, "graph", "**"), recursive=True)) if os.path.isfile(f)}


if not os.path.isfile(STORE):
    check("T2a store present and matches environment.py", False, f"missing {STORE}; run: python -m scopemoat build-store")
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

tmp = tempfile.mkdtemp(prefix="scopemoat-t2-")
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
    for label, cypher, expect in (
        ("unknown segmentation value", "MATCH ()-[r:CONNECTS_TO]->() WITH r LIMIT 1 SET r.segmentation = 'Validated '",
         "unknown segmentation"),
        ("unknown data classification", "MATCH ()-[r:SENDS {data:'PAN'}]->() WITH r LIMIT 1 SET r.data = 'pan'",
         "unknown data classification"),
    ):
        bad = os.path.join(tmp, "bad.rl")
        store.build(bad, force=True)
        bconn = relate.connect(bad)
        bconn.execute(cypher)
        bconn.close()
        code_v, out_v = run_path(bad, "bi_to_orders")
        check(f"T2f store with an {label}: ERROR, never treated as safe",
              code_v == 3 and expect in out_v and "VERDICT:  PASS" not in out_v, f"exit {code_v}")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# T2 (gate): the staged deploy/compose.yaml, judged in throwaway git repos.
import yaml  # noqa: E402

BASE_COMPOSE = open(os.path.join(HERE, "deploy", "compose.yaml"), encoding="utf-8").read()
GIT_ID = ["-c", "user.name=ScopeMoat Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]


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


# Gate tests judge against the segmented variant (token firewall recorded as validated), so a
# network change moves systems in or out of scope instead of landing in an already-flat tier.
GATE_DIR = tempfile.mkdtemp(prefix="scopemoat-gate-store-")
GATE_STORE = os.path.join(GATE_DIR, "segmented.rl")
store.build(GATE_STORE, overrides={("checkout-api", "orders-api"): "validated"},
            description="Brightline, token firewall recorded as validated (gate test variant)")


GATE_OUTPUTS = []  # every gate run in this file, for J5's universal labelling check


def clone_here(dest):
    """A Git repository at dest holding this checkout: a git clone, or, from a copy with no .git (a ZIP or
    release-archive download), the files copied into a new repository with one commit."""
    if os.path.exists(os.path.join(HERE, ".git")):
        subprocess.run(["git", "clone", "-q", HERE, dest], capture_output=True, timeout=300)
        return
    shutil.copytree(HERE, dest, ignore=shutil.ignore_patterns("__pycache__", ".venv", "venv"))
    for args in (["init", "-q"], ["add", "-A"], [*GIT_ID, "commit", "-q", "--no-verify", "-m", "snapshot"]):
        subprocess.run(["git", *args], cwd=dest, capture_output=True, timeout=300)


class Repo:
    def __init__(self, store_path=GATE_STORE, head_compose=BASE_COMPOSE):
        self.dir = tempfile.mkdtemp(prefix="scopemoat-gate-test-")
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
        cmd = [sys.executable, "-m", "scopemoat", "gate"]
        if crash:
            cmd = [sys.executable, "-c",
                   "import sys, scopemoat.engine as e\n"
                   "def boom(*a, **k): raise RuntimeError('simulated checker failure')\n"
                   "e.evaluate = boom\n"
                   "from scopemoat import gate\n"
                   "sys.exit(gate.main([]))"]
        p = subprocess.run(cmd, cwd=self.dir, env=env, capture_output=True, text=True, encoding="utf-8")
        GATE_OUTPUTS.append(p.stdout + p.stderr)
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
    check("T2g no staged compose change: baseline validated, PASS",
          code == 0 and "no change to deploy/compose.yaml; validating the baseline" in out
          and "VERDICT:  PASS" in out, f"exit {code}")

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
    check("T2k removing a link the store records is not simulated away: BLOCK, warehouse still counted",
          code == 1 and "- bi-dashboards -- data-warehouse" in out and "kept: the store records this link" in out
          and "bi-dashboards" in entered and "data-warehouse" in entered,
          f"exit {code}; {len(entered)} enter")

    r.stage(REMOVE_ONLY)
    code, out = r.gate()
    check("T2l removal of a store-backed link only: PASS, link kept and noted",
          code == 0 and "- data-warehouse -- ml-notebooks" in out and "kept: the store records this link" in out,
          f"exit {code}")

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
    check("T2p commit that edits the store along with compose.yaml: REVIEW REQUIRED",
          code == 2 and "this commit changes graph/brightline.rl" in out, f"exit {code}")
    r.stage(BASE_COMPOSE)
    code, out = r.gate()
    check("T2t commit that edits only the store: REVIEW REQUIRED (not skipped)",
          code == 2 and "this commit changes graph/brightline.rl" in out, f"exit {code}")
    r.git("reset", "-q", "HEAD", "--", "graph/brightline.rl")
    r.git("checkout", "--", "graph/brightline.rl")

    for label, text, expect in (
        ("published port", BASE_COMPOSE.replace("    image: brightline/bi:5.3\n",
                                                "    image: brightline/bi:5.3\n    ports: [\"0.0.0.0:8080:80\"]\n"),
         "'ports'"),
        ("top-level include", "include:\n  - extra.yaml\n" + BASE_COMPOSE, "top-level 'include'"),
        ("external network", BASE_COMPOSE.replace("  ml-net: {}", "  ml-net: {external: true}"), "network 'ml-net' has settings"),
        ("unknown service", compose_with(payments_replica=["bi-net"]), "unknown service 'payments-replica'"),
    ):
        r.stage(text)
        code, out = r.gate()
        check(f"T2u {label} in the staged file: REVIEW REQUIRED, never PASS",
              code == 2 and expect in out and "VERDICT:  PASS" not in out, f"exit {code}")

    missing_store = os.path.join(r.dir, "missing.rl")
    store.build(missing_store, overrides={("checkout-api", "orders-api"): "missing"},
                description="Brightline with no segmentation evidence for checkout-api -- orders-api (test)")
    m = Repo(store_path=missing_store); repos.append(m)
    m.stage(compose_with(hr_system=["orders-db-net"]))
    code, out = m.gate()
    review = names(section(out, "Review required"))
    check("T2q missing segmentation evidence at HEAD: REVIEW REQUIRED, names the system and the link",
          code == 2 and "hr-system" in review
          and "Missing segmentation evidence: orders-api -- checkout-api" in out, f"exit {code}; {review}")

    d = Repo(head_compose=compose_with(checkout_api=["checkout-net", "orders-db-net"])); repos.append(d)
    d.stage(HARMLESS)
    code, out = d.gate()
    check("T2r HEAD puts checkout-api and orders-api on one network, store says validated: REVIEW REQUIRED",
          code == 2 and "disagrees with the baseline store" in out and "store records validated" in out, f"exit {code}")

    o = Repo(head_compose=RISKY); repos.append(o)  # BI on checkout-net at HEAD: a compose-only link
    o.stage(compose_with(bi_dashboards=["bi-net"], ml_notebooks=["ml-net", "bi-net"]))
    code, out = o.gate()
    check("T2v removing a compose-only link is applied: BI leaves the checkout network, notebooks join BI, PASS",
          code == 0 and "- bi-dashboards -- checkout-api (no longer share checkout-net)" in out
          and "+ bi-dashboards -- ml-notebooks" in out and "kept:" not in out, f"exit {code}")

    n = Repo(head_compose=HARMLESS); repos.append(n)  # a change that passed earlier is now HEAD
    n.stage(BASE_COMPOSE)  # the next commit undoes it; under v5 a removal of a compose-only link is PASS
    code, out = n.gate()
    _links = lambda o: sorted(l.strip()[:2] + "--".join(sorted(x.strip() for x in l.strip()[2:].split("(")[0].split("--")))
                              for l in o.splitlines() if l.startswith("  + ") or l.startswith("  - "))
    _rm = _links(out)
    # the next commit adds a further link while HEAD already holds the accepted bi-net attachment: it must be judged
    # on its own new links only (HEAD's link is not re-reported, nothing 'disagrees'); under v5 it is REVIEW
    n.stage(compose_with(ml_notebooks=["ml-net", "bi-net"], orders_db=["orders-db-net", "warehouse-net", "bi-net"]))
    code2, out2 = n.gate()
    _add = _links(out2)
    check("T2w the next commit after a passing compose change is judged against HEAD's links (HEAD overlays the store)",
          code == 0 and "disagrees" not in out and _rm == ["- bi-dashboards--ml-notebooks"]
          and code2 == 2 and "disagrees" not in out2 and "VERDICT:  REVIEW REQUIRED" in out2
          and _add == ["+ bi-dashboards--orders-db", "+ ml-notebooks--orders-db"],
          f"removal exit {code} {_rm}; addition exit {code2} {_add}")

    for label, nets in (("empty list", []), ("empty mapping", {})):
        g = Repo(); repos.append(g)
        g.stage(compose_with(bi_dashboards=nets, checkout_api=["checkout-net", "default"]))
        code, out = g.gate()
        check(f"G4 networks given as an {label} join the default network (BI meets checkout-api): BLOCK",
              code == 1 and "+ bi-dashboards -- checkout-api (open, share default)" in out, f"exit {code}")

    rn = Repo(); repos.append(rn)
    rn.git("mv", "graph/brightline.rl", "graph/old.rl")
    code, out = rn.gate()
    check("G5 renaming the baseline store: REVIEW REQUIRED (rename detection cannot hide it)",
          code == 2 and "this commit changes graph/brightline.rl" in out, f"exit {code}")

    # N: the configuration Compose actually uses must be deploy/compose.yaml alone (hostile review, Dec 2, 2026).
    def _put(r, rel, text):
        full = os.path.join(r.dir, *rel.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        r.git("add", rel)

    _OVR = "services:\n  bi-dashboards:\n    networks: [bi-net, orders-db-net]\n"
    ov = Repo(); repos.append(ov)
    _put(ov, "deploy/compose.override.yaml", _OVR)
    code, out = ov.gate()
    ov.git("config", "core.hooksPath", ".git/hooks")
    subprocess.run([sys.executable, "-m", "scopemoat", "install-hook"], cwd=ov.dir, capture_output=True,
                   env=dict(os.environ, PYTHONPATH=HERE))
    hook = ov.git(*GIT_ID, "commit", "-q", "-m", "override")
    check("N1 a staged compose.override.yaml (Compose merges it automatically) that puts BI on the orders network: "
          "REVIEW REQUIRED naming the file, and the hook refuses the commit (was a false PASS)",
          code == 2 and "deploy/compose.override.yaml" in out and "VERDICT:  PASS" not in out
          and hook.returncode != 0, f"gate exit {code}; hook commit exit {hook.returncode}")

    oc = Repo(); repos.append(oc)
    _put(oc, "deploy/compose.override.yaml", _OVR)
    oc.git(*GIT_ID, "commit", "-q", "--no-verify", "-m", "override committed past the hook")
    oc.stage(BASE_COMPOSE.replace("brightline/bi:5.3", "brightline/bi:5.4"))  # image-only change
    code, out = oc.gate()
    check("N2 an override already committed with --no-verify is still caught on the next, unrelated commit",
          code == 2 and "deploy/compose.override.yaml" in out, f"exit {code}")

    oe = Repo(); repos.append(oe)
    _put(oe, "deploy/.env", "COMPOSE_FILE=compose.yaml:extra.yaml\n")
    code, out = oe.gate()
    check("N3 a deploy/.env (it can set COMPOSE_FILE) makes the configuration unmodeled: REVIEW REQUIRED",
          code == 2 and "deploy/.env" in out, f"exit {code}")

    od = Repo(); repos.append(od)
    _put(od, "docker-compose.yml", _OVR)
    code, out = od.gate()
    check("N4 a compose file elsewhere in the repository (root docker-compose.yml): REVIEW REQUIRED",
          code == 2 and "docker-compose.yml" in out, f"exit {code}")

    ov6 = Repo(); repos.append(ov6)
    _put(ov6, "infra/net.yml", _OVR)
    _put(ov6, ".env", "COMPOSE_FILE=deploy/compose.yaml:infra/net.yml\n")
    code, out = ov6.gate()
    check("N6 a root .env whose COMPOSE_FILE names a file without 'compose' in its name: REVIEW REQUIRED naming .env",
          code == 2 and ".env:" in out and "VERDICT:  PASS" not in out, f"exit {code}")

    sub_src = tempfile.mkdtemp(prefix="scopemoat-sub-src-")
    subprocess.run(["git", "init", "-q"], cwd=sub_src, capture_output=True)
    for _name, _text in ((".env", "COMPOSE_FILE=../deploy/compose.yaml:net.yml\n"), ("net.yml", _OVR)):
        with open(os.path.join(sub_src, _name), "w", encoding="utf-8", newline="\n") as f:
            f.write(_text)
    subprocess.run(["git", "add", "-f", ".env", "net.yml"], cwd=sub_src, capture_output=True)
    subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", "ops"], cwd=sub_src, capture_output=True)
    sm = Repo(); repos.append(sm)
    _add = sm.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", sub_src, "ops")
    code, out = sm.gate()
    subprocess.run([sys.executable, "-m", "scopemoat", "install-hook"], cwd=sm.dir, capture_output=True,
                   env=dict(os.environ, PYTHONPATH=HERE))
    _head = sm.head()
    hook = sm.git(*GIT_ID, "commit", "-q", "-m", "submodule")
    check("N7 a Git submodule (its .env can point Compose at a file ScopeMoat never sees): REVIEW REQUIRED naming the "
          "submodule; the hook refuses the commit and HEAD is unchanged (was a false PASS)",
          _add.returncode == 0 and code == 2 and "ops (Git submodule)" in out and "VERDICT:  PASS" not in out
          and hook.returncode != 0 and sm.head() == _head,
          f"submodule add exit {_add.returncode}; gate exit {code}; hook commit exit {hook.returncode}")

    orm = Repo(); repos.append(orm)
    _put(orm, "deploy/compose.override.yaml", _OVR)
    orm.git(*GIT_ID, "commit", "-q", "--no-verify", "-m", "override")
    orm.git("rm", "-q", "deploy/compose.override.yaml")
    orm.stage(BASE_COMPOSE.replace("brightline/bi:5.3", "brightline/bi:5.4"))
    code, out = orm.gate()
    check("N5 removing the override restores normal judging: the harmless image change PASSes",
          code == 0 and "VERDICT:  PASS" in out, f"exit {code}")

    # P: search-size guard (re-score of 9835bc2, Dec 2, 2026; pinned fixture perf/forwarding_clique.py).
    sys.path.insert(0, os.path.join(HERE, "perf"))
    from forwarding_clique import build as _clique  # noqa: E402
    _pdir = tempfile.mkdtemp(prefix="scopemoat-perf-")
    _pres = {}
    for _n in (5, 6, 20):
        _g, _c = _clique(_n)
        _fx, _ch = os.path.join(_pdir, f"clique{_n}.json"), os.path.join(_pdir, f"clique{_n}_change.json")
        json.dump(_g, open(_fx, "w")), json.dump(_c, open(_ch, "w"))
        _t = time.perf_counter()
        _p = subprocess.run([sys.executable, "-m", "scopemoat", "check", _fx, _ch], cwd=HERE, capture_output=True,
                            text=True, encoding="utf-8", timeout=120, env=dict(os.environ, PYTHONPATH=HERE))
        _pres[_n] = (_p.returncode, _p.stdout + _p.stderr, time.perf_counter() - _t)
    _c5, _o5, _t5 = _pres[5]
    check("P1 forwarding clique, 5 forwarding systems (below the search cap): BLOCK with the same Relate path as before "
          "the guard (x -> s3 -> s2 -> s1 -> s0)",
          _c5 == 1 and "Relate path: x -> s3 -> s2 -> s1 -> s0" in _o5 and "candidate paths" not in _o5, f"exit {_c5}")
    _c6, _o6, _t6 = _pres[6]
    _c20, _o20, _t20 = _pres[20]
    check("P2 forwarding clique, 6 and 20 forwarding systems (the query would enumerate exponentially many trails): "
          "REVIEW REQUIRED from the search-size guard, the query not run, each in under 5 seconds",
          _c6 == 2 and _c20 == 2 and "candidate paths" in _o6 and "candidate paths" in _o20
          and "VERDICT:  PASS" not in _o6 + _o20 and _t6 < 5 and _t20 < 5,
          f"6: exit {_c6} in {_t6:.2f} s; 20: exit {_c20} in {_t20:.2f} s")
    from scopemoat import reach as _reach  # noqa: E402
    _rows = [{"x": a, "y": b, "rid": f"{a}->{b}", "seg": "none", "relay": "usable", "op": "any", "ops": ["any"],
              "change": None} for a in "abc" for b in "abc" if a != b] + [
             {"x": "a", "y": "z", "rid": "a->z", "seg": "none", "relay": "usable", "op": "any", "ops": ["any"],
              "change": None}]
    _small = _reach.search_size(_rows, {"z"}, set(), "in_scope", 10)
    _capped = _reach.search_size(_rows, {"z"}, set(), "in_scope", 10, cap=3)
    check("P3 the guard counts candidate trails exactly on a small graph (128, matching an independent enumeration) and "
          "stops counting at the cap",
          _small == 128 and _capped == 4, f"count {_small}; capped count {_capped}")

    bad_store = os.path.join(GATE_DIR, "invalid.rl")
    store.build(bad_store)
    _b = relate.connect(bad_store)
    _b.execute("MATCH (:System {name:'cms'})-[r:CONNECTS_TO]-(:System {name:'checkout-web'}) "
               "SET r.segmentation = 'firewalled'")  # a link compose.yaml does not describe
    _b.close()
    iv = Repo(store_path=bad_store); repos.append(iv)
    iv.stage(BASE_COMPOSE.replace("brightline/bi:5.3", "brightline/bi:5.4"))  # image-only change
    code, out = iv.gate()
    check("G6 invalid baseline at HEAD with an image-only change: ERROR, never PASS",
          code == 3 and "unknown segmentation 'firewalled'" in out and "VERDICT:  PASS" not in out, f"exit {code}")

    # H: round-3 review regressions (Nov 28), using the reviewer's inputs.
    zs = os.path.join(GATE_DIR, "nozone.rl")
    store.build(zs)
    _z = relate.connect(zs)
    _z.execute("MATCH (s:System {name:'wiki'}) REMOVE s.zone")
    _z.close()
    code_z, out_z = run_path(zs, "bi_to_orders")
    check("H1 store with a System missing its zone: ERROR (R1S cannot find segment peers)",
          code_z == 3 and "has no usable zone" in out_z and "VERDICT:  PASS" not in out_z, f"exit {code_z}")

    sock = Repo(); repos.append(sock)
    sock.stage(BASE_COMPOSE.replace("    image: brightline/orders-api:3.0\n",
                                    "    image: brightline/orders-api:3.0\n    use_api_socket: true\n"))
    code, out = sock.gate()
    check("H2 a service key outside the allowlist (use_api_socket) with no link change: REVIEW REQUIRED",
          code == 2 and "'use_api_socket'" in out and "VERDICT:  PASS" not in out, f"exit {code}")
    sock.stage(BASE_COMPOSE.replace("    image: brightline/bi:5.3\n",
                                    "    image: brightline/bi:5.3\n    volumes: [\"/var/run/docker.sock:/var/run/docker.sock\"]\n"))
    code, out = sock.gate()
    check("H2 a container-engine socket mount (volumes) with no link change: REVIEW REQUIRED",
          code == 2 and "'volumes'" in out, f"exit {code}")

    bad_flag = os.path.join(GATE_DIR, "noflag.rl")
    store.build(bad_flag)
    _f = relate.connect(bad_flag)
    _f.execute("MATCH (s:System {name:'checkout-api'}) REMOVE s.processes_pan")
    _f.close()
    un = Repo(store_path=bad_flag); repos.append(un)
    with open(os.path.join(un.dir, "note.txt"), "w") as _n:
        _n.write("review")
    un.git("add", "note.txt")
    code, out = un.gate()
    check("H3 invalid baseline at HEAD, commit touches neither compose nor store: ERROR, never PASS",
          code == 3 and "checkout-api" in out and "VERDICT:  PASS" not in out, f"exit {code}")

    for label, text in (("service defined as false", "services: {wiki: false}\n"),
                        ("top-level networks: false", "services: {wiki: {image: wiki}}\nnetworks: false\n")):
        ty = Repo(head_compose="services: {wiki: {image: wiki}}\n"); repos.append(ty)
        ty.stage(text)
        code, out = ty.gate()
        check(f"H4 malformed compose ({label}): ERROR, not silently defaulted",
              code == 3 and "must be a mapping" in out and "VERDICT:  PASS" not in out, f"exit {code}")

    # I: round-4 review regressions (Nov 28), using the reviewer's inputs.
    dup = Repo(); repos.append(dup)
    dup.stage(BASE_COMPOSE.replace("    image: brightline/orders-api:3.0\n    networks: [orders-db-net]\n",
                                   "    image: brightline/orders-api:3.0\n    networks: [checkout-net, orders-db-net]\n"
                                   "    networks: [orders-db-net]\n"))
    code, out = dup.gate()
    check("I1 duplicate YAML key hides a new network attachment: ERROR, never PASS",
          code == 3 and "duplicate key 'networks'" in out and "VERDICT:  PASS" not in out, f"exit {code}")

    bld = Repo(); repos.append(bld)
    bld.stage(BASE_COMPOSE.replace("    image: postgres:16\n", "    build: {context: ., network: host}\n    image: postgres:16\n"))
    code, out = bld.gate()
    check("I4 build-time host networking (build.network): REVIEW REQUIRED",
          code == 2 and "build.network" in out, f"exit {code}")

    nul = Repo(); repos.append(nul)
    nul.stage("services: null\n")
    code, out = nul.gate()
    check("I6 staged 'services: null' is not an empty deployment: ERROR",
          code == 3 and "services must be present and be a mapping" in out, f"exit {code}")
    nul.stage("")
    code, out = nul.gate()
    check("I6 staged empty compose.yaml (file present, no content): ERROR",
          code == 3 and "must be a mapping" in out, f"exit {code}")

    # I8 (v1.0.6): YAML merge keys (`<<: *anchor`) are expanded the way Docker Compose expands them (checked
    # against `docker compose config`), instead of failing as unreadable YAML (ERROR exit 3).
    BI = "    image: brightline/bi:5.3\n    networks: [bi-net]\n"
    mrg = Repo(); repos.append(mrg)
    mrg.stage("x-checkout: &checkout\n  networks: [bi-net, checkout-net]\n" +
              BASE_COMPOSE.replace(BI, "    image: brightline/bi:5.3\n    <<: *checkout\n"))
    code, out = mrg.gate()
    check("I8 a merge key that puts BI on checkout-net is judged like the direct edit (T2h): BLOCK, names bi-dashboards",
          code == 1 and "bi-dashboards" in out and "VERDICT:  PASS" not in out, f"exit {code}")
    mrg.stage("x-checkout: &checkout\n  networks: [bi-net, checkout-net]\n" +
              BASE_COMPOSE.replace(BI, "    image: brightline/bi:5.3\n    <<: *checkout\n    networks: [bi-net]\n"))
    code, out = mrg.gate()
    check("I8 a key written in the service overrides the merged one, as in Compose: no change, PASS",
          code == 0, f"exit {code}")
    mrg.stage("x-host: &host\n  network_mode: host\n" +
              BASE_COMPOSE.replace(BI, "    image: brightline/bi:5.3\n    networks: [bi-net]\n    <<: *host\n"))
    code, out = mrg.gate()
    check("I8 a merged key outside the allowlist (network_mode) is REVIEW REQUIRED, as if written directly",
          code == 2 and "network_mode" in out, f"exit {code}")
    mrg.stage(BASE_COMPOSE.replace(BI, "    image: brightline/bi:5.3\n    networks: [bi-net]\n    networks: [orders-db-net]\n    <<: {}\n"))
    code, out = mrg.gate()
    check("I8 a merge key does not mask a duplicate written key: still ERROR",
          code == 3 and "duplicate key 'networks'" in out and "VERDICT:  PASS" not in out, f"exit {code}")

    # I9 (v1.0.6): names read the way Docker Compose (YAML 1.2) reads them, found by
    # experiments/compose_differential.py against `docker compose config`.
    def _members(text):
        try:
            return compose.memberships(text)
        except (compose.ComposeError, compose.Unsupported) as e:
            return f"{type(e).__name__}: {e}"
    _words = _members("services:\n  a: {image: a, networks: [no, off]}\n  b: {image: b, networks: [no]}\n"
                      "networks:\n  no:\n  off:\n")
    check("I9 networks named no and off are names, as in Compose (YAML 1.1 would read them as false): a and b share 'no'",
          isinstance(_words, dict) and _words.get("no") == {"a", "b"} and _words.get("off") == {"a"}, str(_words))
    _nums = [_members(f"services:\n  a: {{image: a, networks: {{{k}: {{}}}}}}\nnetworks:\n  {k}:\n") for k in ("1e3", "0123", "true")]
    check("I9 network names Compose reads as numbers or booleans (1e3, 0123, true) are ERROR, as Compose rejects them",
          all(isinstance(m, str) and m.startswith("ComposeError") and "non-string" in m for m in _nums), str(_nums))
    tag = Repo(); repos.append(tag)
    tag.stage(BASE_COMPOSE.replace(BI, "    image: brightline/bi:5.3\n    networks: !reset [bi-net]\n"))
    code, out = tag.gate()
    check("I9 Compose's !reset / !override merge tags are REVIEW REQUIRED naming the tag, never PASS",
          code == 2 and "!reset" in out, f"exit {code}")
    import shutil as _sh
    if _sh.which("docker") and subprocess.run(["docker", "compose", "version"], capture_output=True).returncode == 0:
        _df = subprocess.run([sys.executable, "-m", "experiments.compose_differential", "300", "7"], cwd=HERE,
                             capture_output=True, text=True, timeout=600)
        check("I9 differential: 300 generated Compose files (anchors, merge keys, overrides, YAML 1.1 words, tags) read "
              "by the gate and by `docker compose config`: no file the gate reads differently from Compose",
              _df.returncode == 0, (_df.stdout.splitlines() or ["no output"])[0], required=False)
    else:
        pending("I9 differential against docker compose config", "docker compose not installed")

    # I10 (v1.0.11): any failing Relate query in the confirmed-scope step fails closed to REVIEW REQUIRED
    # (exit 2), like a failing transit query already did; before v1.0.11 it stopped with ERROR (exit 3).
    _probe = ("import sys, runpy\n"
              "sys.argv = ['scopemoat', 'check', 'graph/brightline.rl', 'changes/bi_to_orders.json']\n"
              "from scopemoat import relate_scope\n"
              "setattr(relate_scope, sys.argv_q, 'MATCH (n:System RETURN n')\n")
    _i10 = []
    for _q in ("R1_QUERY", "R2C_QUERY", "R3_QUERY", "MARK_CDE"):
        _code = _probe.replace("sys.argv_q", repr(_q)) + "runpy.run_module('scopemoat', run_name='__main__')\n"
        _p = subprocess.run([sys.executable, "-c", _code], cwd=HERE, capture_output=True, text=True, timeout=300,
                            env={**os.environ, "PYTHONPATH": HERE})
        _i10.append((_q, _p.returncode, "Relate could not compute the confirmed scope" in _p.stdout
                     and "ProgrammingError" in _p.stdout and "VERDICT:  PASS" not in _p.stdout))
    check("I10 a failing Relate query in any confirmed-scope step is REVIEW REQUIRED (exit 2) naming the error, never PASS or ERROR",
          all(rc == 2 and ok for _, rc, ok in _i10), str(_i10))

    # I11 (v1.0.11): a quietly wrong Relate answer is never trusted. Before v1.0.11 an empty answer to the store
    # copy's relationship read, or to the model's link read, turned this BLOCK into PASS (experiments/relate_faults.py
    # sweeps every query in every mode; this checks the two that did).
    from experiments import relate_faults as _rf
    _block = os.path.join(HERE, "changes", "bi_to_orders.json")
    _i11 = []
    for _needle, _mode, _want in (("MATCH (a)-[r]->(b) RETURN id(a)", "empty", "ERROR"),
                                  ("MATCH (a:System)-[r:CONNECTS_TO]->(b:System) RETURN a.name AS a, b.na", "empty", "REVIEW REQUIRED"),
                                  ("MATCH (a:System)-[r:CONNECTS_TO]->(b:System) RETURN a.name AS a, b.na", "drop_row", "REVIEW REQUIRED")):
        _code, _v, _, _, _, _out = _rf.run_matching(_block, _needle, _mode)
        _i11.append((_mode, _rf.kind(_v), _rf.kind(_v) == _want and "VERDICT:  PASS" not in _out))
    check("I11 an empty or short Relate answer while reading the graph is caught (ERROR or REVIEW REQUIRED), never PASS",
          all(ok for _, _, ok in _i11), str(_i11))
    # I12 (v1.0.12): a duplicated row in the system-name check while judging is Relate answering differently from
    # when the store was opened and validated: REVIEW REQUIRED, not ERROR (v1.0.11 stopped with ERROR, exit 3).
    _code, _v, _, _, _, _out = _rf.run_matching(_block, "MATCH (s:System) RETURN s.name AS n", "dup_row", occurrence=1)
    # I13 (v1.0.12): a plausible wrong value (a link's segmentation) in Relate's answer while judging is caught
    _code13, _v13, _, _, _, _ = _rf.run_matching(_block, "MATCH (a:System)-[r:CONNECTS_TO]->(b:System) RETURN a.name AS a, b.na",
                                                 "bad_value:2")
    check("I13 a wrong segmentation value in Relate's link read while judging is REVIEW REQUIRED (exit 2), never PASS",
          _code13 == 2, f"exit {_code13}: {_v13[:90]}")
    # I14 (v1.0.14): on the commit gate's own path (pre-commit hook and PR check), a failing Relate query before the
    # engine runs is REVIEW REQUIRED, not ERROR (v1.0.12 stopped with ERROR, exit 3, at gate.py's known-service query).
    _gate_demo = _rf.gate_cases()[0]
    _code14, _v14, _, _, _, _out14 = _rf.run_matching(_gate_demo, "MATCH (s:System) RETURN s.name AS n", "raise", occurrence=1)
    check("I14 a failing Relate query on the commit gate's path is REVIEW REQUIRED (exit 2), not ERROR",
          _code14 == 2 and "Relate could not read the baseline for this commit" in _out14, f"exit {_code14}: {_v14[:90]}")
    check("I12 a duplicated Relate row while judging is REVIEW REQUIRED (exit 2), not ERROR",
          _code == 2 and "answered differently than when the store was opened" in _out, f"exit {_code}: {_v[:90]}")

    def note_only(repo):
        with open(os.path.join(repo.dir, "note.txt"), "w") as _n:
            _n.write("review")
        repo.git("add", "note.txt")
        return repo.gate()

    ns = Repo(); repos.append(ns)
    ns.git("rm", "-q", "--cached", "graph/brightline.rl")
    ns.git(*GIT_ID, "commit", "-q", "--no-verify", "-m", "drop store")
    code, out = note_only(ns)
    check("I3 no committed store at HEAD, unrelated commit: ERROR, never PASS",
          code == 3 and "not committed at HEAD" in out and "VERDICT:  PASS" not in out, f"exit {code}")

    priv = Repo(head_compose=BASE_COMPOSE.replace("    image: postgres:16\n", "    image: postgres:16\n    privileged: true\n"))
    repos.append(priv)
    code, out = note_only(priv)
    check("I5 unsupported setting in HEAD compose, unrelated commit: REVIEW REQUIRED (HEAD compose validated too)",
          code == 2 and "'privileged'" in out and "VERDICT:  PASS" not in out, f"exit {code}")

    h = Repo(); repos.append(h)
    env = dict(os.environ, PYTHONPATH=HERE)
    install = subprocess.run([sys.executable, "-c", "from scopemoat import gate; print(gate.install_hook())"],
                             cwd=h.dir, env=env, capture_output=True, text=True)
    before = h.head()
    h.stage(RISKY)
    blocked = h.git(*GIT_ID, "commit", "-q", "-m", "BI joins checkout-net")
    after_block = h.head()
    h.stage(HARMLESS)
    allowed = h.git(*GIT_ID, "commit", "-q", "-m", "notebooks join bi-net")
    hook_out = blocked.stdout + blocked.stderr
    check("T2s pre-commit hook: ScopeMoat's BLOCK stops the risky commit; the harmless one commits (local check)",
          install.returncode == 0 and "pre-commit" in install.stdout
          and blocked.returncode != 0 and after_block == before
          and "VERDICT:  BLOCK" in hook_out and "Commit blocked by ScopeMoat (exit 1)" in hook_out
          and allowed.returncode == 0 and h.head() != before,
          f"risky commit exit {blocked.returncode}, harmless commit exit {allowed.returncode}")

    # J: gate.judge() extraction (Nov 29) and the explicit engine choice.
    bad_store = os.path.join(GATE_DIR, "not-a-store.rl")
    with open(bad_store, "wb") as f:
        f.write(b"not a relate store")
    j = Repo(store_path=bad_store); repos.append(j)
    j.stage(BASE_COMPOSE.replace("    networks: [bi-net]\n", "    network_mode: host\n", 1))
    code, out = j.gate()
    check("J1 unsupported compose setting is REVIEW (exit 2) before the store is opened, even with an unreadable store",
          code == 2 and "network_mode" in out and "Engine:   none (preflight check; no engine invoked)" in out, f"exit {code}")
    BI_ORDERS = BASE_COMPOSE.replace("    networks: [bi-net]\n", "    networks: [bi-net, orders-db-net]\n", 1)
    k = Repo(store_path=STORE); repos.append(k)
    k.stage(BI_ORDERS)
    code_c, out_c = k.gate()
    v5_path = os.path.join("blind", "v5", "proto_v5.py")
    shutil.copytree(os.path.join(HERE, "blind"), os.path.join(k.dir, "blind"))
    env_before = os.environ.get("SCOPEMOAT_ENGINE_PATCH")
    os.environ["SCOPEMOAT_ENGINE_PATCH"] = v5_path
    try:
        code_v, out_v = k.gate()
    finally:
        if env_before is None:
            os.environ.pop("SCOPEMOAT_ENGINE_PATCH", None)
        else:
            os.environ["SCOPEMOAT_ENGINE_PATCH"] = env_before
    check("J2 committed and patched engine runs are each labelled with the engine that produced them",
          "Engine:   scopemoat/engine.py (committed; rules v5: scopemoat/rules_v5.py sha256 " in out_c and "installed over the engine via SCOPEMOAT_ENGINE_PATCH" in out_v,
          "committed and patched runs both labelled")
    check("J3 BI joins orders-db-net on the committed store: the v5 prototype BLOCKs it through the gate",
          code_v == 1 and "VERDICT:  BLOCK" in out_v, f"v5 exit {code_v}")
    check("J4 the committed engine (v5 rules, no SCOPEMOAT_ENGINE_PATCH) refuses the same change: BLOCK",
          code_c == 1 and "VERDICT:  BLOCK" in out_c and "installed over the engine" not in out_c,
          f"committed engine exit {code_c}")

    # J7-J9: port of the v5 rules into the engine (Nov 29).
    from scopemoat import cli as _cli, gate as _gate  # noqa: E402
    _bc, _ = _cli.load_baseline(os.path.join(HERE, "blind", "v4", "fixtures", "B.json"))
    _r_rev = evaluate(_bc, [{"op": "add", "rel": "CONNECTS_TO", "source": "dev-laptops", "target": "orders-db",
                             "segmentation": "none"}])
    _r_blk = evaluate(_bc, [{"op": "add", "rel": "CONNECTS_TO", "source": "bi-dashboards", "target": "orders-api",
                             "segmentation": "none"}])
    _bc.close()
    check("J7 the budget record belongs to its own evaluation: a BLOCK right after a searched REVIEW reports no search",
          _r_rev.verdict == REVIEW and _r_rev.budget.get("searched") is True
          and _r_blk.verdict == BLOCK and _r_blk.budget == {"searched": False},
          f"REVIEW budget {_r_rev.budget}; BLOCK budget {_r_blk.budget}")
    _lf = os.path.join(GATE_DIR, "lf.py")
    _crlf = os.path.join(GATE_DIR, "crlf.py")
    _src = open(os.path.join(HERE, "scopemoat", "rules_v5.py"), "rb").read().replace(b"\r\n", b"\n")
    open(_lf, "wb").write(_src)
    open(_crlf, "wb").write(_src.replace(b"\n", b"\r\n"))
    check("J8 the engine label's hash is the same for a Windows (CRLF) and a Linux (LF) checkout of the same rules",
          _gate._content_sha(_lf) == _gate._content_sha(_crlf) and _gate._content_sha(_lf) in out_c,
          f"LF {_gate._content_sha(_lf)}, CRLF {_gate._content_sha(_crlf)}")
    _orders = []
    for _first in ("rules_v5", "engine", "cli", "gate", "store", "compose"):
        _p = subprocess.run([sys.executable, "-c",
                             f"import importlib; importlib.import_module('scopemoat.{_first}')\n"
                             "from scopemoat import cli, engine\n"
                             "print(engine.evaluate.__module__, cli.evaluate.__module__, cli.load_baseline.__module__)"],
                            cwd=HERE, capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=HERE))
        _orders.append((_first, _p.returncode, _p.stdout.split()))
    check("J9 whichever scopemoat module is imported first, the engine and the CLI use the v5 rules",
          all(code == 0 and mods == ["scopemoat.rules_v5"] * 3 for _, code, mods in _orders),
          f"{[(f, c) for f, c, _ in _orders]}")

    _j10 = os.path.join(GATE_DIR, "j10.json")
    with open(_j10, "w", encoding="utf-8") as _f:
        json.dump({"description": "J10", "ops": [{"op": "add", "rel": "CONNECTS_TO", "source": "Y", "target": "Z",
                                                  "segmentation": "none"}]}, _f)
    _fx10 = os.path.join(HERE, "blind", "v5", "fixtures", "mini_bystander.json")  # systems card, bastion, I1, I2, Y, Z
    _e10 = []
    for _mod in ("scopemoat", "scopemoat.cli"):
        _p = subprocess.run([sys.executable, "-m", _mod, "check", _fx10, _j10], cwd=HERE, capture_output=True,
                            text=True, encoding="utf-8", env=dict(os.environ, PYTHONPATH=HERE))
        _e10.append((_mod, _p.returncode, _p.stdout))
    check("J10 both CLI entry points (python -m scopemoat, python -m scopemoat.cli) judge the supplied v5 graph, not Brightline",
          all(c == 0 and "Before:   2 CDE, 2 other in scope" in o and "unknown system" not in o and "VERDICT:  PASS" in o
              for _, c, o in _e10) and _e10[0][2] == _e10[1][2],
          f"{[(m, c, [l for l in o.splitlines() if l.startswith(('Before', 'VERDICT'))]) for m, c, o in _e10]}")

    # K: transit reachability (v5 R4/R4R on known facts) decided by Relate's Cypher (scopemoat/reach.py, Nov 30).
    from scopemoat import reach as _reach  # noqa: E402
    from t3 import feature as _feature  # noqa: E402
    _sc = json.load(open(os.path.join(HERE, "t3", "scenarios", "bi_order_status.json"), encoding="utf-8"))
    _tr = json.load(open(os.path.join(HERE, "t3", "runs", "20261130T025027Z_bi_order_status", "trace.json"),
                         encoding="utf-8"))
    BLOCKED, REPAIR = _sc["blocked_compose"], _tr["steps"][-1]["compose"]
    _env = dict(os.environ, PYTHONPATH=HERE)

    def _hook_repo(store_path=STORE, pkg_parent=HERE):
        r = Repo(store_path=store_path); repos.append(r)
        ins = subprocess.run([sys.executable, "-c", "from scopemoat import gate; print(gate.install_hook())"],
                             cwd=r.dir, env=dict(os.environ, PYTHONPATH=pkg_parent), capture_output=True, text=True)
        return r, ins.returncode == 0

    kh, _ok = _hook_repo()
    _h0 = kh.head()
    kh.stage(BLOCKED)
    _b = kh.git(*GIT_ID, "commit", "-q", "-m", "BI joins orders-db-net for order status")
    _bout = _b.stdout + _b.stderr
    _h1 = kh.head()
    check("K1 proposed change through the default hook: Relate finds bi-dashboards -> orders-api -> checkout-api and "
          "names the orders-network attachment; the commit is refused",
          _ok and _b.returncode != 0 and _h1 == _h0 and "VERDICT:  BLOCK" in _bout
          and "Commit blocked by ScopeMoat (exit 1)" in _bout
          and "Relate path: bi-dashboards -> orders-api -> checkout-api" in _bout
          and "Opened by:   bi-dashboards joins orders-db-net (new link bi-dashboards -- orders-api)" in _bout,
          f"hook exit {_b.returncode}; " + "; ".join(l for l in _bout.splitlines() if l.startswith(("VERDICT", "Relate", "Opened"))))
    kh.stage(REPAIR)
    _a = kh.git(*GIT_ID, "commit", "-q", "-m", "BI reads order status from the warehouse replica")
    _aout = _a.stdout + _a.stderr
    _fs, _fn = _feature.score(REPAIR, _sc["feature"], "PASS" if _a.returncode == 0 else "BLOCK", BASE_COMPOSE)
    check("K2 recorded repair through the same hook: the Relate query reruns with no new path, the commit is accepted, "
          "and the simulated BI check still reads order 1001 through the warehouse",
          _a.returncode == 0 and kh.head() != _h1 and "VERDICT:  PASS" in _aout
          and "Relate:   no new path to the CDE" in _aout and "ORDER_STATUS_SOURCE: data-warehouse" in REPAIR
          and "orders-db-net" not in REPAIR.split("bi-dashboards:")[1].split("ml-notebooks:")[0]
          and _fs == 1 and any("order 1001 is 'shipped'" in n for n in _fn),
          f"hook exit {_a.returncode}; feature score {_fs}; {_fn[:1]}")

    # K3: a baseline where BI already reaches checkout (warehouse and orders-db forward, recorded as usable)
    _pre_spec = os.path.join(GATE_DIR, "bi_already_reaches.json")
    with open(_pre_spec, "w", encoding="utf-8") as _f:
        json.dump({"description": "Brightline variant: warehouse and orders-db relay onward (BI already reaches checkout)",
                   "overrides": [
                       {"a": "data-warehouse", "b": "orders-db", "segmentation": "none",
                        "relay": {"data-warehouse": {"status": "usable"}}},
                       {"a": "orders-db", "b": "orders-api", "segmentation": "none",
                        "relay": {"orders-db": {"status": "usable"}}}],
                   "restricted_hops": "in_scope"}, _f)
    _pre_store = _v5.build_store_from_spec(_pre_spec, os.path.join(GATE_DIR, "bi_already_reaches.rl"))
    kp = Repo(store_path=_pre_store); repos.append(kp)
    kp.stage(BLOCKED)
    _pc, _pout = kp.gate()
    _pconn, _ = store.open_baseline(_pre_store)
    try:
        _pr = _gate.judge(_pconn, BASE_COMPOSE, BLOCKED, out=lambda *_: None)[2]
    finally:
        _pconn.close()
    def _rows(res, state):
        return ((getattr(res, "reach", None) or {}).get(state) or {}).get("rows", [])
    _base_bi = [r for r in _rows(_pr, "baseline") if r["system"] == "bi-dashboards"]
    check("K3 pre-existing reachability: when BI already reaches checkout in the baseline, the rule attributes no new "
          "path to the attachment",
          _base_bi and _base_bi[0]["path"][-1] == "checkout-api" and "bi-dashboards" not in _pr.entered_scope
          and "bi-dashboards" not in (getattr(_pr, "reach", None) or {}).get("new", {"bi-dashboards": 1})
          and "Relate path: bi-dashboards" not in _pout
          and "already reaching the CDE before this change (no new path attributed to it): bi-dashboards" in _pout,
          f"gate exit {_pc}; baseline path {_base_bi[0]['path'] if _base_bi else None}; new {sorted((getattr(_pr, 'reach', None) or {}).get('new', {}))}")

    # K4: Relate refuses the query. A copy of the package whose Cypher Relate cannot parse, hook installed from it.
    _bad_parent = os.path.join(GATE_DIR, "pkg-bad-query")
    shutil.copytree(os.path.join(HERE, "scopemoat"), os.path.join(_bad_parent, "scopemoat"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    _rp = os.path.join(_bad_parent, "scopemoat", "reach.py")
    _src = open(_rp, encoding="utf-8").read()
    open(_rp, "w", encoding="utf-8").write(_src.replace("MATCH p = (u:System)", "MATCH p = = (u:System)", 1))
    kf, _okf = _hook_repo(pkg_parent=_bad_parent)
    _f0 = kf.head()
    kf.stage(BLOCKED)
    _fc = kf.git(*GIT_ID, "commit", "-q", "-m", "BI joins orders-db-net")
    _fout = _fc.stdout + _fc.stderr
    _cli_fail = subprocess.run([sys.executable, "-m", "scopemoat", "check", STORE,
                                os.path.join(HERE, "changes", "bi_to_orders.json")], cwd=GATE_DIR, capture_output=True,
                               text=True, encoding="utf-8", env=dict(os.environ, PYTHONPATH=_bad_parent))
    # revision mismatch: Relate answers for a graph other than the one this evaluation wrote
    _orig_rev = _reach.REVISION_QUERY
    _reach.REVISION_QUERY = "RETURN 'not-this-graph' AS token, 'baseline' AS state, 0 AS edges, 0 AS cde"
    try:
        _rc, _ = load_fixture(os.path.join(HERE, "fixtures", "t1_open.json"))
        _rr = evaluate(_rc, [{"op": "add", "rel": "CONNECTS_TO", "source": "bi-dashboards", "target": "orders-api",
                              "segmentation": "none"}])
        _rc.close()
    finally:
        _reach.REVISION_QUERY = _orig_rev
    check("K4 Relate unavailable (query refused, or an answer for another graph revision): REVIEW REQUIRED in the CLI "
          "and the hook refuses the commit",
          _okf and _fc.returncode != 0 and kf.head() == _f0 and "VERDICT:  REVIEW REQUIRED" in _fout
          and "Commit blocked by ScopeMoat (exit 2)" in _fout
          and "Relate query failed for the baseline" in _fout and "Relate:   the reachability query could not be trusted" in _fout
          and _cli_fail.returncode == 2 and "Relate query failed" in _cli_fail.stdout
          and _rr.verdict == REVIEW and any("different graph revision" in p for p in _rr.problems),
          f"commit exit {_fc.returncode} ({'exit 2' if 'ScopeMoat (exit 2)' in _fout else 'hook code?'}); check exit {_cli_fail.returncode}; revision case {_rr.verdict} {_rr.problems[:1]}")

    # K5: a successful query with no new reachability is its own branch, distinct from a failure
    _ec = store.open_baseline(STORE)[0]
    try:
        _er = _gate.judge(_ec, BASE_COMPOSE, compose_with(ml_notebooks=["ml-net", "bi-net"]), out=lambda *_: None)[2]
    finally:
        _ec.close()
    check("K5 successful query, no new reachability: the rule clears (no Relate error, rows returned for both states, "
          "nothing attributed) and the rest of v5 decides",
          _er is not None and getattr(_er, "reach", None) and _er.reach["error"] is None and _er.reach["new"] == {}
          and _rows(_er, "baseline") and _rows(_er, "candidate")
          and not any("Relate" in p for p in _er.problems),
          f"verdict {_er.verdict if _er else None} (from the other v5 rules); error {(getattr(_er, 'reach', None) or {}).get('error', '?')}")

    # K6: data dependency at the gate boundary. (a) Python's own transit search disabled: Relate alone cannot
    # BLOCK. (b) Relate's path query answers nothing: Python alone cannot BLOCK. Both are REVIEW (v1.0.5).
    def _judge_blocked():
        c = store.open_baseline(STORE)[0]
        try:
            return _gate.judge(c, BASE_COMPOSE, BLOCKED, out=lambda *_: None)[2]
        finally:
            c.close()
    _orig_py = _v5._python_transit
    _v5._python_transit = lambda *a, **k: {}
    try:
        _no_py = _judge_blocked()
    finally:
        _v5._python_transit = _orig_py
    _orig_q = _reach.PATH_QUERY
    _reach.PATH_QUERY = _orig_q.replace("WHERE NOT u.name IN $skip", "WHERE false AND NOT u.name IN $skip", 1)
    try:
        _no_cy = _judge_blocked()
    finally:
        _reach.PATH_QUERY = _orig_q
    # v1.0.5: both opinions are required. Either side alone cannot BLOCK or PASS the BI change.
    check("K6 both opinions are required: with Python's own transit search disabled, or with Relate's path query "
          "emptied, the BI change is REVIEW REQUIRED naming bi-dashboards, never BLOCK or PASS on one side alone",
          _no_py.verdict == REVIEW and any("bi-dashboards: Relate OTHER, Python OUT" in p for p in _no_py.problems)
          and _no_cy.verdict == REVIEW and any("bi-dashboards: Relate OUT, Python OTHER" in p for p in _no_cy.problems)
          and "bi-dashboards" not in (getattr(_no_cy, "entered_scope", None) or {}),
          f"python off: {_no_py.verdict} {_no_py.problems[:1]}; relate empty: {_no_cy.verdict} {_no_cy.problems[:1]}")

    # K9-K12: ChatGPT review of b63611d (Nov 30)
    def _mini(g, name):
        _p = os.path.join(GATE_DIR, name + ".json")
        with open(_p, "w", encoding="utf-8") as _f:
            json.dump(g, _f)
        return _p
    def _sys(n, pan=False):
        return {"name": n, "zone": "z-" + n.replace("-", "_"), "stores_pan": pan, "processes_pan": pan}
    def _judge_store(spec_path, head, staged):
        _rl = _v5.build_store_from_spec(spec_path, spec_path.replace(".json", ".rl"))
        _c = store.open_baseline(_rl)[0]
        _l = []
        try:
            _code, _v, _res = _gate.judge(_c, head, staged, out=_l.append)
        finally:
            _c.close()
        return _code, _res, "\n".join(_l)
    # K9: names containing '--' must not collide ('a' + 'b--c' vs 'a--b' + 'c')
    _g9 = {"description": "K9", "graph": {"systems": [_sys("a"), _sys("b--c"), _sys("a--b"), _sys("c"), _sys("d"),
                                                      _sys("card", True)],
           "links": [{"a": "d", "b": "card", "segmentation": "none"},
                     {"a": "c", "b": "d", "segmentation": "none", "relay": {"c": {"status": "usable"}}}],
           "flows": [], "secures": []}}
    _h9 = ("services:\n  a: {image: x, networks: [n1]}\n  b--c: {image: x, networks: [n2]}\n"
           "  a--b: {image: x, networks: [n3]}\n  c: {image: x, networks: [n4]}\n  d: {image: x, networks: [n5]}\n"
           "  card: {image: x, networks: [n6]}\nnetworks: {n1: {}, n2: {}, n3: {}, n4: {}, n5: {}, n6: {}}\n")
    _s9 = _h9.replace("a: {image: x, networks: [n1]}", "a: {image: x, networks: [n1, n2]}").replace(
        "a--b: {image: x, networks: [n3]}", "a--b: {image: x, networks: [n3, n4]}")
    _c9, _r9, _o9 = _judge_store(_mini(_g9, "k9"), _h9, _s9)
    _ob9 = [l for l in _o9.splitlines() if l.startswith("Opened by:")]
    check("K9 Opened by names the right attachment when service names contain '--' (structured endpoint pairs)",
          _c9 == 1 and "Relate path: a--b -> c -> d" in _o9
          and _ob9 == ["Opened by:   a--b joins n4 (new link a--b -- c)"],
          f"exit {_c9}; {_ob9}")
    # K10: the attachment that promotes the path's end into the CDE is named
    _g10 = {"description": "K10", "graph": {"systems": [_sys("s"), _sys("a"), _sys("b"), _sys("card", True)],
            "links": [{"a": "s", "b": "a", "segmentation": "none"},
                      {"a": "a", "b": "b", "segmentation": "none", "relay": {"a": {"status": "usable"}}}],
            "flows": [], "secures": []}}
    _h10 = ("services:\n  s: {image: x, networks: [sa]}\n  a: {image: x, networks: [sa, ab]}\n"
            "  b: {image: x, networks: [ab]}\n  card: {image: x, networks: [pay]}\nnetworks: {sa: {}, ab: {}, pay: {}}\n")
    _s10 = _h10.replace("b: {image: x, networks: [ab]}", "b: {image: x, networks: [ab, pay]}")
    _c10, _r10, _o10 = _judge_store(_mini(_g10, "k10"), _h10, _s10)
    check("K10 when the change puts the path's end into the CDE, Opened by names that attachment, not 'elsewhere'",
          _c10 == 1 and "Relate path: s -> a -> b" in _o10
          and "Opened by:   b joins pay (new link b -- card), which puts b in the CDE (R2: b -> card); this path "
              "reaches the CDE at b" in _o10 and "elsewhere" not in _o10,
          f"exit {_c10}; " + "; ".join(l for l in _o10.splitlines() if l.startswith("Opened by")))
    # K11: malformed Relate answers are REVIEW, never ERROR: revision schema, path-row schema, wrong graph
    _ops11 = [{"op": "add", "rel": "CONNECTS_TO", "source": "bi-dashboards", "target": "orders-api",
               "segmentation": "none"}]
    _res11 = {}
    for _lbl, _attr, _new in (("revision", "REVISION_QUERY", "RETURN null AS wrong"),
                              ("path row", "PATH_QUERY", _reach.PATH_QUERY.replace(
                                  "[r IN relationships(p) | r.seg] AS evidence", "null AS evidence"))):
        _old = getattr(_reach, _attr)
        setattr(_reach, _attr, _new)
        try:
            _c11 = store.open_baseline(STORE)[0]
            try:
                _res11[_lbl] = evaluate(_c11, _ops11)
                _g11 = _gate.judge(_c11, BASE_COMPOSE, BLOCKED, out=lambda *_: None)
            finally:
                _c11.close()
            _res11[_lbl + " gate"] = _g11[0]
        finally:
            setattr(_reach, _attr, _old)
    _bad2 = os.path.join(GATE_DIR, "pkg-bad-revision")
    shutil.copytree(os.path.join(HERE, "scopemoat"), os.path.join(_bad2, "scopemoat"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    _rp2 = os.path.join(_bad2, "scopemoat", "reach.py")
    _t2 = open(_rp2, encoding="utf-8").read()
    _i2 = _t2.index("REVISION_QUERY = ")
    _j2 = _t2.index('"""', _t2.index('"""', _i2) + 3) + 3
    open(_rp2, "w", encoding="utf-8").write(_t2[:_i2] + 'REVISION_QUERY = "RETURN null AS wrong"' + _t2[_j2:])
    _cli11 = subprocess.run([sys.executable, "-m", "scopemoat", "check", STORE,
                             os.path.join(HERE, "changes", "bi_to_orders.json")], cwd=GATE_DIR, capture_output=True,
                            text=True, encoding="utf-8", env=dict(os.environ, PYTHONPATH=_bad2))
    kb, _okb = _hook_repo(pkg_parent=_bad2)
    _b0 = kb.head()
    kb.stage(BLOCKED)
    _bc = kb.git(*GIT_ID, "commit", "-q", "-m", "BI joins orders-db-net")
    _bo = _bc.stdout + _bc.stderr
    check("K11 malformed Relate answers (revision schema, path-row schema) are REVIEW REQUIRED in evaluate, the gate, "
          "the CLI and the default hook; never ERROR",
          all(_res11[k].verdict == REVIEW and any("malformed" in p or "does not answer" in p for p in _res11[k].problems)
              for k in ("revision", "path row"))
          and _res11["revision gate"] == 2 and _res11["path row gate"] == 2
          and _cli11.returncode == 2 and "malformed revision answer" in _cli11.stdout
          and _okb and _bc.returncode != 0 and kb.head() == _b0 and "Commit blocked by ScopeMoat (exit 2)" in _bo,
          f"evaluate {[(k, getattr(v, 'verdict', v)) for k, v in _res11.items()]}; cli exit {_cli11.returncode}; "
          f"hook {'exit 2' if 'ScopeMoat (exit 2)' in _bo else _bc.returncode}")
    # K12: the answer is bound to the graph the model was read from (two graphs, same systems)
    _g12a = {"description": "K12a", "graph": {"systems": [_sys("s"), _sys("a"), _sys("b", True), _sys("x")],
             "links": [{"a": "s", "b": "a", "segmentation": "none"}, {"a": "a", "b": "b", "segmentation": "restricted"}],
             "flows": [], "secures": []}}
    _g12b = json.loads(json.dumps(_g12a))
    _g12b["graph"]["links"] = _g12b["graph"]["links"][1:]
    _ca, _ = _cli.load_baseline(_mini(_g12a, "k12a"))
    _cb, _ = _cli.load_baseline(_mini(_g12b, "k12b"))
    try:
        _ma = _v5.Model.from_conn(_ca)
        _own = _v5.scope_of(_ma, False, transit=_reach.Provider(_ca, "baseline"))
        try:
            _v5.scope_of(_ma, False, transit=_reach.Provider(_cb, "baseline"))
            _wrong = "accepted"
        except _reach.Unavailable as _e:
            _wrong = str(_e)
    finally:
        _ca.close()
        _cb.close()
    check("K12 Relate's answer is bound to the graph the model was read from: graph A's model on graph B's connection "
          "is refused (REVIEW), on its own connection it is answered",
          "s" in _own and _own["s"].rule == "R4R" and "different graph" in _wrong,
          f"own graph: s {_own['s'].rule if 's' in _own else 'absent'}; wrong graph: {_wrong[:90]}")
    # K5b: a successful query that returns zero rows clears R4/R4R and the rest of v5 decides
    _g5 = {"description": "K5b", "graph": {"systems": [_sys("card", True), _sys("p"), _sys("x"), _sys("y")],
           "links": [{"a": "p", "b": "card", "segmentation": "none"}], "flows": [], "secures": []}}
    _c5, _ = _cli.load_baseline(_mini(_g5, "k5b"))
    try:
        _r5 = evaluate(_c5, [{"op": "add", "rel": "CONNECTS_TO", "source": "x", "target": "y", "segmentation": "none"}])
    finally:
        _c5.close()
    check("K5b successful zero-row answer: Relate returns no rows for baseline and candidate, R4/R4R clears, v5 decides "
          "(PASS here), no Relate error",
          _r5.verdict == "PASS" and _r5.reach["error"] is None and _r5.reach["new"] == {}
          and _r5.reach["baseline"]["rows"] == [] and _r5.reach["candidate"]["rows"] == [],
          f"verdict {_r5.verdict}; rows {len(_r5.reach['baseline']['rows'])}/{len(_r5.reach['candidate']['rows'])}")
    # K8: the path picture is drawn from Relate's rows only
    from scopemoat import picture as _pic  # noqa: E402
    _pc8 = store.open_baseline(STORE)[0]
    try:
        _r8 = _gate.judge(_pc8, BASE_COMPOSE, BLOCKED, out=lambda *_: None)[2]
    finally:
        _pc8.close()
    _ops8 = [{"op": "add", "rel": "CONNECTS_TO", "source": "bi-dashboards", "target": "orders-api",
              "attachment": "bi-dashboards joins orders-db-net"}]
    _m8 = _pic.mermaid(_r8, _ops8) or ""
    import copy as _copy  # noqa: E402
    _r8b = _copy.copy(_r8)
    _r8b.reach = _copy.deepcopy(_r8.reach)
    for _row in _r8b.reach["candidate"]["rows"]:
        if _row["system"] == "bi-dashboards":
            _row["path"] = ["bi-dashboards", "relate-said-this", "checkout-api"]
    _m8b = _pic.mermaid(_r8b, _ops8) or ""
    _m8c = _pic.mermaid(_er, []) or ""  # a successful query with no new reachability (K5)
    # names that differ only in punctuation keep distinct nodes: a-b -> a_b -> b is drawn as two nodes, not a self-loop
    _g8 = {"description": "K8", "graph": {"systems": [
        {"name": n, "zone": z, "stores_pan": p, "processes_pan": p}
        for n, z, p in (("a-b", "z1", False), ("a_b", "z2", False), ("b", "z3", True))],
        "links": [{"a": "a_b", "b": "b", "segmentation": "restricted"}], "flows": [], "secures": []}}
    _p8 = os.path.join(GATE_DIR, "k8.json")
    json.dump(_g8, open(_p8, "w", encoding="utf-8"))
    _c8, _ = _cli.load_baseline(_p8)
    try:
        _ops8d = [{"op": "add", "rel": "CONNECTS_TO", "source": "a-b", "target": "a_b", "segmentation": "none"}]
        _r8d = evaluate(_c8, _ops8d)
    finally:
        _c8.close()
    _m8d = _pic.mermaid(_r8d, _ops8d) or ""
    def _edge(text, a, b, label):
        ids = _pic.node_ids(text)
        return a in ids and b in ids and ids[a] != ids[b] and f'{ids[a]} -->|"{label}"| {ids[b]}' in text
    _m8d_ok = (_r8d.verdict == BLOCK and len(set(_pic.node_ids(_m8d).values())) == 3
               and _edge(_m8d, "a-b", "a_b", "NEW, open: added by the change") and _edge(_m8d, "a_b", "b", "restricted"))
    # names sharing a long prefix (ChatGPT round 3) also stay distinct
    _long = ("sameprefixforbothsystems77", "sameprefixforbothsystems17894")
    _g8e = {"description": "K8e", "graph": {"systems": [
        {"name": _long[0], "zone": "z1", "stores_pan": False, "processes_pan": False},
        {"name": _long[1], "zone": "z2", "stores_pan": False, "processes_pan": False},
        {"name": "cde8", "zone": "z3", "stores_pan": True, "processes_pan": True}],
        "links": [{"a": _long[1], "b": "cde8", "segmentation": "restricted"}], "flows": [], "secures": []}}
    _p8e = os.path.join(GATE_DIR, "k8e.json")
    json.dump(_g8e, open(_p8e, "w", encoding="utf-8"))
    _c8e, _ = _cli.load_baseline(_p8e)
    try:
        _ops8e = [{"op": "add", "rel": "CONNECTS_TO", "source": _long[0], "target": _long[1], "segmentation": "none"}]
        _r8e = evaluate(_c8e, _ops8e)
    finally:
        _c8e.close()
    _m8e = _pic.mermaid(_r8e, _ops8e) or ""
    _m8d_ok = _m8d_ok and _r8e.verdict == BLOCK and _edge(_m8e, _long[0], _long[1], "NEW, open: added by the change")
    # overlapping paths (a -> l -> b and z -> a -> l -> b): one declaration per node, one edge per hop
    _g8o = {"description": "K8o", "graph": {"systems": [
        {"name": n, "zone": "z-" + n, "stores_pan": n == "card", "processes_pan": n == "card"}
        for n in ("z", "a", "l", "b", "card")],
        "links": [{"a": "z", "b": "a", "segmentation": "none"},
                  {"a": "a", "b": "l", "segmentation": "none", "relay": {"a": {"status": "usable"}}},
                  {"a": "l", "b": "b", "segmentation": "restricted"}], "flows": [], "secures": []}}
    _p8o = os.path.join(GATE_DIR, "k8o.json")
    json.dump(_g8o, open(_p8o, "w", encoding="utf-8"))
    _c8o, _ = _cli.load_baseline(_p8o)
    try:
        _r8o = evaluate(_c8o, [{"op": "add", "rel": "SENDS", "source": "card", "target": "b", "data": "PAN"}])
    finally:
        _c8o.close()
    _m8o = _pic.mermaid(_r8o, []) or ""
    _decl = [l for l in _m8o.splitlines() if re.match(r"  n\d+\[", l)]
    _edges = [l for l in _m8o.splitlines() if "-->" in l]
    # a witness with a new hop AND an off-path promotion: the red edge and the promotion note both appear
    _g8f = {"description": "K8f", "graph": {"systems": [
        {"name": n, "zone": "z-" + n, "stores_pan": n == "card", "processes_pan": n == "card"} for n in ("s", "u", "a", "b", "card")],
        "links": [{"a": "u", "b": "a", "segmentation": "none", "relay": {"u": {"status": "usable"}}},
                  {"a": "a", "b": "b", "segmentation": "none"}], "flows": [], "secures": []}}
    _p8f = os.path.join(GATE_DIR, "k8f.json")
    json.dump(_g8f, open(_p8f, "w", encoding="utf-8"))
    _ops8f = [{"op": "add", "rel": "CONNECTS_TO", "source": "s", "target": "u", "segmentation": "none"},
              {"op": "add", "rel": "SENDS", "source": "b", "target": "card", "data": "PAN"}]
    _c8f, _ = _cli.load_baseline(_p8f)
    try:
        _r8f = evaluate(_c8f, _ops8f)
    finally:
        _c8f.close()
    _m8f = _pic.mermaid(_r8f, _ops8f) or ""
    _m8d_ok = (_m8d_ok and "s" in _r8f.entered_scope and _edge(_m8f, "s", "u", "NEW, open: added by the change")
               and "s: opened by new PAN flow b -> card, which puts b in the CDE and so a" in _m8f)
    _m8d_ok = (_m8d_ok and {"a", "z"} <= set(_r8o.entered_scope) and len(_decl) == len({l.split("[")[0] for l in _decl}) == 4
               and len(_edges) == len(set(_edges)) == 3)
    check("K8 the path picture is drawn from Relate's rows: BI -> orders-api -> checkout-api with the new attachment "
          "marked; a changed row changes the picture; no new path says so; names differing only in punctuation or "
          "after a long shared prefix stay distinct nodes",
          "```mermaid" in _m8
          and _edge(_m8, "bi-dashboards", "orders-api", "NEW, open: bi-dashboards joins orders-db-net")
          and _edge(_m8, "orders-api", "checkout-api", "restricted")
          and "relate-said-this" in _m8b and "orders-api" not in _pic.node_ids(_m8b)
          and _m8d_ok
          and "Relate: no new path to the CDE" in _m8c,
          "picture follows the rows" if "relate-said-this" in _m8b else "picture ignores the rows")

    # K13-K16: ChatGPT review of 208bcf9 (Nov 30)
    # K13: promotion attribution follows the evidence; an unrelated link touching the promoted system is never blamed
    _g13 = {"description": "K13", "graph": {"systems": [_sys("s"), _sys("u"), _sys("a"), _sys("b"), _sys("x"), _sys("card", True)],
            "links": [{"a": "s", "b": "u", "segmentation": "none"},
                      {"a": "u", "b": "a", "segmentation": "none", "relay": {"u": {"status": "usable"}}},
                      {"a": "a", "b": "b", "segmentation": "none"}], "flows": [], "secures": []}}
    _o13 = {}
    for _lbl, _extra in (("flow only", []),
                         ("flow + a--x", [{"op": "add", "rel": "CONNECTS_TO", "source": "a", "target": "x",
                                           "segmentation": "none"}]),
                         ("flow + redundant a--b", [{"op": "add", "rel": "CONNECTS_TO", "source": "a", "target": "b",
                                                     "segmentation": "none"}])):
        _ops13 = [{"op": "add", "rel": "SENDS", "source": "b", "target": "card", "data": "PAN"}] + _extra
        _c13, _ = _cli.load_baseline(_mini(_g13, "k13"))
        try:
            _r13 = evaluate(_c13, _ops13)
        finally:
            _c13.close()
        _l13 = []
        _cli.report(_r13, _l13.append, ops=_ops13)
        _o13[_lbl] = (_r13.verdict, [l for l in _l13 if l.startswith("Opened by")])
    _want13 = "Opened by:   new PAN flow b -> card, which puts b in the CDE and so a (R2: a -> b); this path reaches the CDE at a"
    check("K13 CDE-promotion attribution follows the evidence (the PAN flow), with or without an unrelated added link "
          "touching the promoted system or a redundant re-add of a link on its route; neither is blamed",
          all(v == "BLOCK" and o == [_want13] for v, o in _o13.values()), f"{_o13}")
    # K13b: R2 tests 'open in either direction'. Baseline b -> a open, a -> b missing: adding a--b widens a -> b but
    # changes nothing R2 tests, so the PAN flow is credited. With no baseline a--b at all, both causes are named.
    _g13b = json.loads(json.dumps(_g13))
    _g13b["graph"]["links"][2] = {"a": "a", "b": "b", "segmentation": "missing", "from": {"b": "none"}}
    _g13c = json.loads(json.dumps(_g13))
    del _g13c["graph"]["links"][2]
    _o13b = {}
    for _lbl, _g, _extra in (("asymmetric, flow only", _g13b, []),
                             ("asymmetric, flow + a--b", _g13b, [{"op": "add", "rel": "CONNECTS_TO", "source": "a",
                                                                  "target": "b", "segmentation": "none"}]),
                             ("no a--b, flow + a--b", _g13c, [{"op": "add", "rel": "CONNECTS_TO", "source": "a",
                                                               "target": "b", "segmentation": "none"}])):
        _ops = [{"op": "add", "rel": "SENDS", "source": "b", "target": "card", "data": "PAN"}] + _extra
        _c, _ = _cli.load_baseline(_mini(_g, "k13b"))
        try:
            _r = evaluate(_c, _ops)
        finally:
            _c.close()
        _l = []
        _cli.report(_r, _l.append, ops=_ops)
        _o13b[_lbl] = (_r.verdict, [l for l in _l if l.startswith("Opened by")])
    _both = _o13b["no a--b, flow + a--b"][1]
    check("K13b R2 attribution compares the condition R2 tests (open in either direction): a link that only widens an "
          "already-open pair is not blamed; when both the link and the endpoint's promotion are needed, both are named",
          _o13b["asymmetric, flow only"] == ("BLOCK", [_want13]) and _o13b["asymmetric, flow + a--b"] == ("BLOCK", [_want13])
          and _o13b["no a--b, flow + a--b"][0] == "BLOCK"
          and any("(new link a -- b), which puts a in the CDE (R2: a -> b)" in l for l in _both)
          and any("new PAN flow b -> card, which puts b in the CDE and so a" in l for l in _both),
          f"{_o13b}")
    # K14: --picture never overwrites a file, and refuses an input of the evaluation
    _d14 = tempfile.mkdtemp(prefix="scopemoat-pic-")
    _ch14 = os.path.join(_d14, "change.json")
    shutil.copy(os.path.join(HERE, "changes", "bi_to_orders.json"), _ch14)
    _before14 = open(_ch14, "rb").read()
    _p14a = subprocess.run([sys.executable, "-m", "scopemoat", "check", STORE, _ch14, "--picture", _ch14], cwd=_d14,
                           capture_output=True, text=True, encoding="utf-8", env=_env)
    _other14 = os.path.join(_d14, "existing.md")
    open(_other14, "w").write("keep me")
    _p14b = subprocess.run([sys.executable, "-m", "scopemoat", "check", STORE, _ch14, "--picture", _other14], cwd=_d14,
                           capture_output=True, text=True, encoding="utf-8", env=_env)
    _new14 = os.path.join(_d14, "path.md")
    _p14c = subprocess.run([sys.executable, "-m", "scopemoat", "check", STORE, _ch14, "--picture", _new14], cwd=_d14,
                           capture_output=True, text=True, encoding="utf-8", env=_env)
    check("K14 --picture never overwrites: refuses the change file it evaluated and any existing file; writes a new one",
          _p14a.returncode == 1 and open(_ch14, "rb").read() == _before14 and "not written" in _p14a.stdout
          and _p14b.returncode == 1 and open(_other14).read() == "keep me" and "not written" in _p14b.stdout
          and _p14c.returncode == 1 and os.path.exists(_new14) and "```mermaid" in open(_new14).read(),
          f"input kept {open(_ch14, 'rb').read() == _before14}; existing kept {open(_other14).read() == 'keep me'}; new written {os.path.exists(_new14)}")
    shutil.rmtree(_d14, ignore_errors=True)
    kg = Repo(store_path=STORE); repos.append(kg)
    os.remove(os.path.join(kg.dir, "graph", "brightline.rl"))
    os.makedirs(os.path.join(kg.dir, "sub"))
    _gp1 = subprocess.run([sys.executable, "-m", "scopemoat", "gate", "--picture", "graph/brightline.rl"], cwd=kg.dir,
                          capture_output=True, text=True, encoding="utf-8", env=_env)
    os.remove(os.path.join(kg.dir, "deploy", "compose.yaml"))
    _gp2 = subprocess.run([sys.executable, "-m", "scopemoat", "gate", "--picture", os.path.join("..", "deploy", "compose.yaml")],
                          cwd=os.path.join(kg.dir, "sub"), capture_output=True, text=True, encoding="utf-8", env=_env)
    _gate_inputs_safe = (not os.path.exists(os.path.join(kg.dir, "graph", "brightline.rl"))
                         and not os.path.exists(os.path.join(kg.dir, "deploy", "compose.yaml"))
                         and "is an input of this evaluation" in _gp1.stdout and "is an input of this evaluation" in _gp2.stdout)
    check("K14b gate --picture never writes to the gate's inputs (store and compose under the Git root), even when their "
          "working copies are absent and the command runs from a subdirectory",
          _gate_inputs_safe, f"store path free {not os.path.exists(os.path.join(kg.dir, 'graph', 'brightline.rl'))}; "
          f"compose path free {not os.path.exists(os.path.join(kg.dir, 'deploy', 'compose.yaml'))}")
    # K15: the model and its fingerprint come from one snapshot; a fingerprint failure is REVIEW, not ERROR
    _orig_gi = _reach.graph_identity
    _orig_gr = _reach.graph_rows  # Model.from_conn reads the fingerprint rows (v1.0.11)
    _calls = {"n": 0}
    def _gr_with_write(conn):
        _calls["n"] += 1
        if _calls["n"] == 2:  # after the model's reads, before the closing fingerprint
            conn.execute("MATCH (:System {name:'s'})-[r:CONNECTS_TO]-(:System {name:'a'}) DELETE r")
        return _orig_gr(conn)
    _c15, _ = _cli.load_baseline(_mini(_g12a, "k15"))
    try:
        _reach.graph_rows = _gr_with_write
        try:
            _m15 = _v5.Model.from_conn(_c15)
        finally:
            _reach.graph_rows = _orig_gr
        try:
            _v5.scope_of(_m15, False, transit=_reach.Provider(_c15, "baseline"))
            _stale = "accepted"
        except _reach.Unavailable as _e:
            _stale = str(_e)
        _reach.graph_identity = lambda conn: 1 / 0
        try:
            _r15 = evaluate(_c15, [{"op": "add", "rel": "CONNECTS_TO", "source": "x", "target": "s", "segmentation": "none"}])
            _fp = _r15.verdict
        except Exception as _e:
            _fp = f"exception {type(_e).__name__}"
        finally:
            _reach.graph_identity = _orig_gi
    finally:
        _c15.close()
    check("K15 a graph that changes while the model is read is refused (REVIEW); a fingerprint that cannot be read is "
          "REVIEW, not ERROR",
          "changed while the model was being read" in _stale and _fp == REVIEW, f"stale: {_stale[:80]}; fingerprint failure: {_fp}")
    # K16: a well-shaped Relate row asserting a hop that was never written is refused
    _ov = _reach.Provider._validate
    def _inject(self, rev, rows_, tok, rows, cde, skip):
        if self.state == "candidate":
            rows_ = list(rows_) + [{"system": "s", "path": ["s", "a", "b"], "rels": ["s->a", "a->b"],
                                    "evidence": ["none", "none"], "changes": [None, None]}]
        return _ov(self, rev, rows_, tok, rows, cde, skip)
    _g16 = {"description": "K16", "graph": {"systems": [_sys("s"), _sys("a"), _sys("b"), _sys("card", True)],
            "links": [{"a": "s", "b": "a", "segmentation": "none"}, {"a": "b", "b": "card", "segmentation": "none"}],
            "flows": [], "secures": []}}
    _c16, _ = _cli.load_baseline(_mini(_g16, "k16"))
    try:
        _clean16 = evaluate(_c16, [{"op": "add", "rel": "SENDS", "source": "s", "target": "a", "data": "TOKEN"}]).verdict
        _reach.Provider._validate = _inject
        try:
            _r16 = evaluate(_c16, [{"op": "add", "rel": "SENDS", "source": "s", "target": "a", "data": "TOKEN"}])
        finally:
            _reach.Provider._validate = _ov
    finally:
        _c16.close()
    check("K16 a Relate row that asserts a hop with no written evidence is refused (REVIEW), never a BLOCK on it",
          _r16.verdict == REVIEW and not _r16.entered_scope and any("does not support" in p for p in _r16.problems),
          f"clean {_clean16}; injected {_r16.verdict} {_r16.problems[:1]}")

    # K17: names that collide when written as 'x->y' strings ('a' -> 'b->c' vs 'a->b' -> 'c') are checked exactly
    _g17 = {"description": "K17", "graph": {"systems": [_sys("a"), _sys("b->c"), _sys("a->b"), _sys("c"), _sys("d", True)],
            "links": [{"a": "a->b", "b": "c", "segmentation": "validated"},
                      {"a": "b->c", "b": "d", "segmentation": "restricted"}], "flows": [], "secures": []}}
    _c17, _ = _cli.load_baseline(_mini(_g17, "k17"))
    try:
        _r17 = evaluate(_c17, [{"op": "add", "rel": "CONNECTS_TO", "source": "a", "target": "b->c", "segmentation": "none"}])
    finally:
        _c17.close()
    check("K17 the witness check uses exact directed pairs: a valid path a -> b->c -> d is accepted (BLOCK) even though "
          "an unrelated hop a->b -> c has the same display id",
          _r17.verdict == BLOCK and "a" in _r17.entered_scope and _r17.entered_scope["a"].path == ["a", "b->c", "d"]
          and not _r17.problems, f"{_r17.verdict} {list(_r17.entered_scope)} {_r17.problems[:1]}")

    # K7: Relate's answer matches the v5 rule on every shipped fixture and case and on random graphs
    _xc = subprocess.run([sys.executable, os.path.join(HERE, "blind", "v5", "reach_crosscheck.py"), "60"], cwd=HERE,
                         capture_output=True, text=True, encoding="utf-8", timeout=600, env=_env)
    _inv = json.load(open(os.path.join(HERE, "blind", "v5", "reach_inventory.json"), encoding="utf-8"))
    _xl = [l for l in _xc.stdout.splitlines() if l.startswith(("inventory", "shipped fixtures", "fixture x case", "membership"))]
    check("K7 Relate's reachability matches the v5 transit rule (same systems in scope) on every shipped fixture and "
          "case in the inventory (none missing, unlisted or unparsable; exact comparison count) and on 180 random graphs (blind/v5/reach_crosscheck.py)",
          _xc.returncode == 0 and any(l.startswith("membership mismatches") and l.endswith(": 0") for l in _xl)
          and f"inventory: {len(_inv['fixtures'])} fixtures, {len(_inv['cases'])} cases; problems: 0" in _xc.stdout
          and f"shipped fixtures loaded: {len(_inv['fixtures'])} of {len(_inv['fixtures'])}" in _xc.stdout
          and f"fixture x case comparisons: {_inv['expected_comparisons']};" in _xc.stdout
          and len(_inv["fixtures"]) >= 46 and len(_inv["cases"]) >= 30,
          "; ".join(_xl) or (_xc.stdout + _xc.stderr)[-300:])

    # J5: the ERROR paths that ChatGPT's re-review found unlabelled (malformed YAML, no HEAD, no store at HEAD).
    y = Repo(); repos.append(y)
    y.stage("services: [unclosed\n")
    code_y, out_y = y.gate()
    empty = tempfile.mkdtemp(prefix="scopemoat-nohead-")
    subprocess.run(["git", "init", "-q"], cwd=empty, capture_output=True)
    p_e = subprocess.run([sys.executable, "-m", "scopemoat", "gate"], cwd=empty, capture_output=True, text=True,
                         encoding="utf-8", env=dict(os.environ, PYTHONPATH=HERE))
    shutil.rmtree(empty, ignore_errors=True)
    out_e = p_e.stdout + p_e.stderr
    GATE_OUTPUTS.append(out_e)
    pre = "Engine:   none (preflight check; no engine invoked)"
    check("J5 early ERROR verdicts (malformed YAML, no HEAD) say no engine was invoked, exit 3",
          code_y == 3 and pre in out_y and p_e.returncode == 3 and pre in out_e and "no commit yet" in out_e,
          f"malformed YAML exit {code_y}; no HEAD exit {p_e.returncode}")
    def _labelled(o):
        lines = o.splitlines()
        v = [i for i, l in enumerate(lines) if l.startswith("VERDICT:")]
        e = [i for i, l in enumerate(lines) if l.startswith("Engine:")]
        return len(v) == 1 and len(e) == 1 and e[0] < v[0]
    unl = [o.splitlines()[-3:] for o in GATE_OUTPUTS if "VERDICT:" in o and not _labelled(o)]
    check("J6 every gate verdict in this suite has exactly one Engine line, printed before the verdict",
          GATE_OUTPUTS and not unl, f"{len(GATE_OUTPUTS)} gate runs, {len(unl)} unlabelled {unl[:2]}")
finally:
    for r in repos:
        r.close()
    shutil.rmtree(GATE_DIR, ignore_errors=True)

_pdir = tempfile.mkdtemp(prefix="scopemoat-policy-")
try:
    _pr = os.path.join(_pdir, "review.rl")
    _ok = subprocess.run([sys.executable, "-m", "scopemoat", "build-store", _pr, "--policy", "review"],
                         cwd=HERE, capture_output=True, text=True)
    _bad = subprocess.run([sys.executable, "-m", "scopemoat", "build-store", os.path.join(_pdir, "x.rl"),
                           "--policy", "lenient"], cwd=HERE, capture_output=True, text=True)
    _w, _info = store.open_baseline(_pr)
    _w.close()
    check("G7 restricted_hops policy is chosen at setup and stored in the baseline; unknown policy refused",
          _ok.returncode == 0 and _info["policy"] == "review" and _bad.returncode == 3
          and store.open_baseline(STORE)[1]["policy"] == "in_scope",
          f"review store -> {_info['policy']}; bogus policy exit {_bad.returncode}; committed store in_scope")
finally:
    shutil.rmtree(_pdir, ignore_errors=True)
import time  # noqa: E402
from scopemoat import generator  # noqa: E402
_c = relate.connect(":memory:")
_n = generator.load(_c)
_t = time.perf_counter()
_bench = compute_scope(_c, missing_is_open=True)
_secs = time.perf_counter() - _t
_c.close()
check("B1 150-system environment: worst-case scope computed in under 5 seconds",
      _n == 150 and _secs < 5, f"{_n} systems, {len(_bench)} in worst-case scope, {_secs:.2f}s")

# ---- L: the rename to ScopeMoat (Dec 1, 2026). The pre-rename name 'scopeguard' stays usable: frozen prototypes,
# replay scripts and hooks installed before the rename import or run it. There is one implementation (scopemoat/).
import importlib  # noqa: E402
_LMODS = ("cli", "compose", "engine", "environment", "gate", "generator", "mcp", "picture", "reach", "rules_v5", "store", "suggest", "chokepoints", "relate_scope")
_same = [(m, importlib.import_module("scopeguard." + m) is importlib.import_module("scopemoat." + m)) for m in _LMODS]
check("L1 every scopeguard module is the scopemoat module itself (one implementation; a patch through the old name "
      "patches the engine ScopeMoat runs)",
      all(ok for _, ok in _same) and sorted(f[:-3] for f in os.listdir(os.path.join(HERE, "scopemoat"))
                                         if f.endswith(".py") and not f.startswith("__")) == sorted(_LMODS),
      f"{[m for m, ok in _same if not ok] or 'all identical'}; modules {sorted(_LMODS)}")

_lruns = {}
for _mod in ("scopemoat", "scopeguard", "scopeguard.cli"):
    _p = subprocess.run([sys.executable, "-m", _mod, "check", "graph/brightline.rl", "changes/bi_to_orders.json"],
                        cwd=HERE, capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONPATH=HERE))
    _lruns[_mod] = (_p.returncode, _p.stdout, _p.stderr)
check("L2 python -m scopeguard and python -m scopeguard.cli print exactly what python -m scopemoat prints (BLOCK, "
      "exit 1, the same Relate path)",
      all(r == _lruns["scopemoat"] for r in _lruns.values()) and _lruns["scopemoat"][0] == 1
      and "Relate path: bi-dashboards -> orders-api -> checkout-api" in _lruns["scopemoat"][1],
      f"{[(m, r[0], len(r[1]), r[2][-200:]) for m, r in _lruns.items()]}")

_l7 = subprocess.run([sys.executable, "-c",
                      "import sys\nimport scopeguard.engine as E\n"
                      "print(sys.modules.get('scopeguard.rules_v5') is sys.modules['scopemoat.rules_v5'] is not None)"],
                     cwd=HERE, capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONPATH=HERE))
check("L7 code from before the rename that looks a module up by name (sys.modules['scopeguard.rules_v5'], as "
      "blind/v5/checks_v5.py does) finds the scopemoat module", _l7.stdout.strip() == "True",
      f"exit {_l7.returncode}; {_l7.stdout.strip()} {_l7.stderr[-200:]}")

_lcode = ("import scopemoat.gate as g, scopemoat.engine as e\n"
          "print(g.engine_label()); print(e.evaluate.__module__)\n")
_lenv = {k: v for k, v in os.environ.items() if k not in ("SCOPEMOAT_ENGINE_PATCH", "SCOPEGUARD_ENGINE_PATCH")}
_lproto = os.path.join("blind", "v5", "proto_v5.py")
_l3 = subprocess.run([sys.executable, "-c", _lcode], cwd=HERE, capture_output=True, text=True, encoding="utf-8",
                     env=dict(_lenv, PYTHONPATH=HERE, SCOPEGUARD_ENGINE_PATCH=_lproto))
_l3o = _l3.stdout.splitlines()
check("L3 the pre-rename SCOPEGUARD_ENGINE_PATCH still installs the frozen prototype over the engine, and the label "
      "names the variable used",
      _l3.returncode == 0 and len(_l3o) == 2 and _l3o[0].endswith("installed over the engine via SCOPEGUARD_ENGINE_PATCH")
      and _l3o[1] != "scopemoat.rules_v5",
      f"exit {_l3.returncode}; {_l3o}; {_l3.stderr[-300:]}")
_l4 = subprocess.run([sys.executable, "-c", _lcode], cwd=HERE, capture_output=True, text=True, encoding="utf-8",
                     env=dict(_lenv, PYTHONPATH=HERE, SCOPEGUARD_ENGINE_PATCH=_lproto,
                              SCOPEMOAT_ENGINE_PATCH=os.path.join("blind", "v4", "proto_v4.py")))
check("L4 the old and new engine-patch variables naming different files is an error, never a silent choice",
      _l4.returncode != 0 and "name different files" in _l4.stderr, f"exit {_l4.returncode}; {_l4.stderr[-200:]}")

# L5/L6: a hook written by the pre-rename installer, in a throwaway repository with the committed baseline
_lrepo = tempfile.mkdtemp(prefix="scopemoat-legacy-hook-")
try:
    def _lg(*a):
        return subprocess.run(["git", *GIT_ID, *a], cwd=_lrepo, capture_output=True, text=True, encoding="utf-8",
                              env=dict(_lenv, PYTHONPATH=HERE), timeout=200)
    for _rel in ("graph/brightline.rl", "deploy/compose.yaml", ".gitattributes"):
        os.makedirs(os.path.join(_lrepo, os.path.dirname(_rel) or "."), exist_ok=True)
        shutil.copy(os.path.join(HERE, _rel), os.path.join(_lrepo, _rel))
    _lg("init", "-q")
    _lg("config", "core.hooksPath", ".git/hooks")
    _lg("add", "-A")
    _lg("commit", "-q", "--no-verify", "-m", "baseline")
    _lhook = os.path.join(_lrepo, ".git", "hooks", "pre-commit")
    os.makedirs(os.path.dirname(_lhook), exist_ok=True)
    _py = sys.executable.replace("\\", "/")
    with open(_lhook, "w", encoding="utf-8", newline="\n") as _f:  # byte for byte what the pre-rename installer wrote
        _f.write(f"""#!/bin/sh
# scopeguard pre-commit hook (local check; git commit --no-verify skips it)
PYTHONPATH="{HERE.replace(chr(92), '/')}"
export PYTHONPATH
"{_py}" -m scopeguard gate
code=$?
if [ $code -ne 0 ]; then
  echo "Commit blocked by ScopeGuard (exit $code). Fix the change or ask for human review."
fi
exit $code
""")
    os.chmod(_lhook, 0o755)
    _blocked = json.load(open(os.path.join(HERE, "t3", "scenarios", "bi_order_status.json"), encoding="utf-8"))["blocked_compose"]
    with open(os.path.join(_lrepo, "deploy", "compose.yaml"), "w", encoding="utf-8", newline="\n") as _f:
        _f.write(_blocked)
    _lg("add", "deploy/compose.yaml")
    _lc = _lg("commit", "-m", "BI joins the orders network")
    _lout = _lc.stdout + _lc.stderr
    check("L5 a hook installed before the rename still runs the gate after it, without reinstalling: the BI change is "
          "refused with the Relate path",
          _lc.returncode != 0 and "VERDICT:  BLOCK" in _lout and "bi-dashboards -> orders-api -> checkout-api" in _lout
          and "Engine:   scopemoat/engine.py (committed; rules v5:" in _lout,
          f"exit {_lc.returncode}; {[l for l in _lout.splitlines() if l.startswith(('VERDICT', 'Engine', 'Relate', 'Commit'))]}")
    _lg("reset", "-q", "--hard", "HEAD")
    from scopemoat import gate as _lgate  # noqa: E402
    try:
        _lgate.install_hook(_lrepo)
        _new = open(_lhook, encoding="utf-8").read()
    except Exception as _e:  # a refusal here is the failure L6 reports, not a crash of the suite
        _new = f"install-hook refused the pre-rename hook: {type(_e).__name__}: {_e}"
    with open(_lhook, "w", encoding="utf-8", newline="\n") as _f:
        _f.write("#!/bin/sh\necho someone else's hook\n")
    try:
        _lgate.install_hook(_lrepo)
        _refused = False
    except FileExistsError:
        _refused = True
    check("L6 install-hook replaces a hook from the pre-rename installer with the ScopeMoat hook, and still refuses "
          "to overwrite a hook it did not write",
          "# scopemoat pre-commit hook" in _new and '-m scopemoat gate' in _new and "scopeguard" not in _new and _refused,
          f"new hook names scopemoat: {'-m scopemoat gate' in _new}; foreign hook refused: {_refused}")
finally:
    shutil.rmtree(_lrepo, ignore_errors=True)

# ---- M: the read-only MCP server (Dec 1, 2026). An agent asks ScopeMoat over MCP stdio; the answers are the commit
# gate's own, and nothing it is sent can change the store.
import json as _mj  # noqa: E402
_MROOT = os.path.dirname(os.path.abspath(__file__))
_mtrace = _mj.load(open(os.path.join(_MROOT, "t3", "runs", "20261130T025027Z_bi_order_status", "trace.json"), encoding="utf-8"))
_mblocked = _mtrace["steps"][0]["compose"]
_mrepair = [s for s in _mtrace["steps"] if s.get("by") == "model" and s.get("compose")][-1]["compose"]
_mstore = os.path.join(_MROOT, "graph", "brightline.rl")
_msha = store.sha256(_mstore)
_mmsgs = [
    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                                    "clientInfo": {"name": "acceptance", "version": "0"}}},
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "check_compose", "arguments": {"proposed_compose": _mblocked}}},
    {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "check_compose", "arguments": {"proposed_compose": _mrepair}}},
    {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "query_graph", "arguments": {
        "cypher": "MATCH (s:System {name:'bi-dashboards'}) SET s.zone = 'cde' RETURN s.zone AS z"}}},
    {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "query_graph", "arguments": {
        "cypher": "MATCH (s:System) RETURN count(*) AS n"}}},
    {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "describe_system", "arguments": {"name": "no-such-system"}}},
]
_menv = {k: v for k, v in os.environ.items() if k not in ("SCOPEMOAT_ENGINE_PATCH", "SCOPEGUARD_ENGINE_PATCH")}
_mp = subprocess.run([sys.executable, "-m", "scopemoat.mcp"], input="\n".join(_mj.dumps(m) for m in _mmsgs) + "\n",
                     capture_output=True, text=True, encoding="utf-8", cwd=_MROOT, env=_menv, timeout=200)
_mres = {}
for _ml in _mp.stdout.splitlines():
    try:
        _mr = _mj.loads(_ml)
        _mres[_mr.get("id")] = _mr
    except ValueError:
        pass
def _mtext(i):
    r = (_mres.get(i) or {}).get("result") or {}
    return (r.get("content") or [{}])[0].get("text", ""), r.get("isError")
_t3, _ = _mtext(3)
_t4, _ = _mtext(4)
check("M1 MCP server initializes over stdio and lists exactly check_compose, describe_system, query_graph",
      (_mres.get(1) or {}).get("result", {}).get("serverInfo", {}).get("name") == "scopemoat"
      and [t["name"] for t in (_mres.get(2) or {}).get("result", {}).get("tools", [])] == ["check_compose", "describe_system", "query_graph"]
      and None not in _mres,
      f"responses for ids {sorted(k for k in _mres if k is not None)}; stderr {_mp.stderr[-200:]!r}")
check("M2 MCP check_compose gives the gate's verdicts on the recorded agent scenario: the proposal BLOCKs with "
      "Relate's path and the opening attachment, the repair PASSes",
      "Verdict: BLOCK (hook exit code 1)" in _t3 and "Relate path: bi-dashboards -> orders-api -> checkout-api" in _t3
      and "Opened by:" in _t3 and "Verdict: PASS (hook exit code 0)" in _t4,
      f"{[l for l in (_t3 + chr(10) + _t4).splitlines() if l.startswith(('Verdict', 'Relate path', 'Opened by'))]}")
_t5, _e5 = _mtext(5)
_t6, _e6 = _mtext(6)
check("M3 MCP query_graph is read-only: Relate rejects a write, reads work, and the store file is byte-identical",
      _e5 and "read-only" in _t5 and not _e6 and '"n": 30' in _t6 and store.sha256(_mstore) == _msha,
      f"write rejected {bool(_e5)}; read ok {not _e6}; store sha {store.sha256(_mstore)[:12]} (was {_msha[:12]})")
_t7, _e7 = _mtext(7)
check("M4 MCP describe_system on an unknown system is an error, never an empty success",
      _e7 and "No system named" in _t7, _t7[:120])

# S: suggest. Check candidate repairs with Relate: each candidate source is judged with the same evaluate path as check.
_scmd = [sys.executable, "-m", "scopemoat", "suggest", "graph/brightline.rl", "--consumer", "bi-dashboards",
         "--candidates", "orders-api,data-warehouse"]
_ssha = store.sha256(_mstore)
_sp = subprocess.run(_scmd, cwd=_MROOT, capture_output=True, text=True, encoding="utf-8", env=_menv, timeout=300)
_sl = {l.split(":", 1)[0]: l for l in _sp.stdout.splitlines() if l.startswith(("orders-api:", "data-warehouse:"))}
check("S1 suggest on Brightline (consumer bi-dashboards): orders-api BLOCKs with Relate's path bi-dashboards -> "
      "orders-api -> checkout-api; data-warehouse PASSes on the existing link and is the candidate that adds no scope",
      _sp.returncode == 0
      and _sl.get("orders-api", "").startswith("orders-api: BLOCK  enters scope: bi-dashboards  ")
      and "Relate path: bi-dashboards -> orders-api -> checkout-api" in _sl.get("orders-api", "")
      and _sl.get("data-warehouse", "").startswith("data-warehouse: PASS  enters scope: none  Relate path: none new")
      and "existing open link, adds nothing" in _sl.get("data-warehouse", "")
      and "Adds no modeled scope: data-warehouse\n" in _sp.stdout,
      f"exit {_sp.returncode}; {list(_sl.values())}")
check("S2 suggest never writes the store: graph/brightline.rl is byte-identical after the run",
      store.sha256(_mstore) == _ssha, f"store sha {store.sha256(_mstore)[:12]} (was {_ssha[:12]})")
_sbad = [subprocess.run(_scmd[:5] + a, cwd=_MROOT, capture_output=True, text=True, encoding="utf-8", env=_menv, timeout=300)
         for a in (["--consumer", "no-such-system", "--candidates", "orders-api"],
                   ["--consumer", "bi-dashboards", "--candidates", "orders-api,no-such-system"])]
check("S3 suggest with an unknown consumer or candidate is a usage error: exit 3, one line naming the system, no traceback",
      all(p.returncode == 3 and len((p.stdout + p.stderr).strip().splitlines()) == 1
          and (p.stdout + p.stderr).startswith("ERROR: unknown system(s)") and "no-such-system" in p.stdout
          and "Traceback" not in p.stdout + p.stderr for p in _sbad),
      f"{[(p.returncode, (p.stdout + p.stderr).strip()[:90]) for p in _sbad]}")
_s4 = subprocess.run(_scmd[:5] + ["--consumer", "orders-api", "--candidates", "checkout-api"], cwd=_MROOT,
                     capture_output=True, text=True, encoding="utf-8", env=_menv, timeout=300)
_s4l = next((l for l in _s4.stdout.splitlines() if l.startswith("checkout-api:")), "")
check("S4 suggest never reuses a non-open link: orders-api has only a restricted link to checkout-api, so the candidate "
      "is judged as a new open link and BLOCKs (exit 1) with the engine's rule and reason",
      _s4.returncode == 1 and _s4l.startswith("checkout-api: BLOCK  ")
      and "(new open link orders-api -- checkout-api)" in _s4l and "rule R2: " in _s4l
      and "Relate path: none new" not in _s4l and "Adds no modeled scope: none of the candidates\n" in _s4.stdout,
      f"exit {_s4.returncode}; {_s4l[:160]}")
_s5 = subprocess.run(_scmd[:5] + ["--consumer", "bi-dashboards", "--candidates", "orders-db"], cwd=_MROOT,
                     capture_output=True, text=True, encoding="utf-8", env=_menv, timeout=300)
_s5l = next((l for l in _s5.stdout.splitlines() if l.startswith("orders-db:")), "")
_s5safe = next((l for l in _s5.stdout.splitlines() if l.startswith("Adds no modeled scope:")), "")
check("S5 a REVIEW REQUIRED candidate is not safe: bi-dashboards with orders-db is REVIEW, is not listed under 'Adds no "
      "modeled scope', and with no safe candidate the run exits 1",
      _s5.returncode == 1 and _s5l.startswith("orders-db: REVIEW REQUIRED  ") and "rule RD: " in _s5l
      and _s5safe == "Adds no modeled scope: none of the candidates",
      f"exit {_s5.returncode}; {_s5l[:100]}; {_s5safe}")
_s6 = [subprocess.run(_scmd[:5] + a, cwd=_MROOT, capture_output=True, text=True, encoding="utf-8", env=_menv, timeout=300)
       for a in (["--consumer", "bi-dashboards", "--consumer", "orders-api", "--candidates", "data-warehouse"],
                 ["--consumer", "bi-dashboards", "--candidates", "orders-api", "--candidates=data-warehouse"])]
_s6w = subprocess.run(_scmd[:5] + ["--consumer", " bi-dashboards ", "--candidates", "data-warehouse,token-vault"],
                      cwd=_MROOT, capture_output=True, text=True, encoding="utf-8", env=_menv, timeout=300)
_s6t = next((l for l in _s6w.stdout.splitlines() if l.startswith("token-vault:")), "")
check("S6 suggest: a repeated --consumer or --candidates is a one-line usage error (exit 3); --consumer is stripped; a "
      "BLOCK with no new Relate path prints the engine's rule and reason, never a bare 'Relate path: none new'",
      all(p.returncode == 3 and len((p.stdout + p.stderr).strip().splitlines()) == 1
          and "given twice" in p.stdout and "Traceback" not in p.stdout + p.stderr for p in _s6)
      and _s6w.returncode == 0 and "Consumer: bi-dashboards\n" in _s6w.stdout
      and _s6t.startswith("token-vault: BLOCK  ")
      and "rule R2: unrestricted connectivity to card data system (bi-dashboards -> token-vault)" in _s6t
      and "Relate path: none new" not in _s6t,
      f"{[(p.returncode, p.stdout.strip()[:60]) for p in _s6]}; exit {_s6w.returncode}; {_s6t[:120]}")

# ---- C: chokepoints (Dec 3, 2026). Read-only: the shared transit hop on the pre-edit baseline, and one hypothetical
# forwarding fact rerun through the classifier on a throwaway copy. The published query is queries/chokepoint.cypher.
import tempfile as _ctmp  # noqa: E402
_cdir = _ctmp.mkdtemp(prefix="acc-chokepoints-")
try:
    _csha0 = store.sha256(STORE)
    _cexp = os.path.join(_cdir, "reach.rl")
    _ce1 = subprocess.run([sys.executable, "-m", "scopemoat", "export-reach", STORE, _cexp], cwd=HERE,
                          capture_output=True, text=True, encoding="utf-8", timeout=300)
    _ce2 = subprocess.run([sys.executable, "-m", "scopemoat", "export-reach", STORE, _cexp], cwd=HERE,
                          capture_output=True, text=True, encoding="utf-8", timeout=300)
    _cq = relate.connect(_cexp, read_only=True)
    with open(os.path.join(HERE, "queries", "chokepoint.cypher"), encoding="utf-8") as _cf:
        _crows = [dict(r) for r in _cq.execute(_cf.read())]
    _cq.close()
    _cseven = ["crm", "customer-db", "erp", "fraud-scoring", "fulfillment", "orders-db", "refund-service"]
    _ctop = _crows[0] if _crows else {}
    check("C1 export-reach writes the pre-edit REACH evidence to a new Relate file, refuses to overwrite it, and leaves "
          "the store byte-identical; the published chokepoint query finds orders-api->checkout-api shared by all 7 "
          "transit paths, from exactly the 7 transit systems",
          _ce1.returncode == 0 and _ce2.returncode == 3 and "never overwrites" in _ce2.stdout
          and store.sha256(STORE) == _csha0 and _ctop.get("hop") == "orders-api->checkout-api"
          and _ctop.get("paths_through") == _ctop.get("total_paths") == 7 and sorted(_ctop.get("sources", [])) == _cseven,
          f"export exit {_ce1.returncode}, re-export exit {_ce2.returncode}; top {_ctop.get('hop')} "
          f"{_ctop.get('paths_through')}/{_ctop.get('total_paths')} {sorted(_ctop.get('sources', []))}")
    _cw = subprocess.run([sys.executable, "-m", "scopemoat", "chokepoints", STORE, "--what-if-no-forward",
                          "orders-api->checkout-api"], cwd=HERE, capture_output=True, text=True, encoding="utf-8",
                         timeout=300)
    import re as _cre  # noqa: E402
    _cmoves = all(_cre.search(rf"\n  {n}\s+OTHER -> UNRESOLVED\n", _cw.stdout) for n in _cseven)
    check("C2 what-if (orders-api does not forward into checkout-api): the 7 transit systems move OTHER -> UNRESOLVED, "
          "not OUT; orders-api stays OTHER; totals OTHER 13 -> 6, UNRESOLVED 9 -> 16; store unchanged; the gate's "
          "verdict on the BI change is still BLOCK",
          _cw.returncode == 0 and _cmoves and _cre.search(r"OTHER\s+13 -> 6", _cw.stdout)
          and _cre.search(r"UNRESOLVED\s+9 -> 16", _cw.stdout) and _cre.search(r"OUT\s+0 -> 0", _cw.stdout)
          and _cre.search(r"orders-api\s+OTHER -> OTHER", _cw.stdout)
          and "transit set: yes" in _cw.stdout and store.sha256(STORE) == _csha0
          and "VERDICT:  BLOCK" in subprocess.run([sys.executable, "-m", "scopemoat", "check", STORE,
                                                    "changes/bi_to_orders.json"], cwd=HERE, capture_output=True,
                                                   text=True, encoding="utf-8", timeout=300).stdout,
          f"exit {_cw.returncode}; seven moved {_cmoves}; store {store.sha256(STORE)[:12]}")
finally:
    shutil.rmtree(_cdir, ignore_errors=True)

# C3: what PASS on the repair does and does not claim (README step 4). BI is UNRESOLVED before the edit (its warehouse
# route crosses open links with no recorded forwarding), the edit makes it OTHER (the BLOCK), and the repair, which adds
# no link, leaves it at its pre-edit class.
from scopemoat import rules_v5 as _c3v5  # noqa: E402
_c3conn, _ = store.open_baseline(STORE)
try:
    _c3m0 = _c3v5.Model.from_conn(_c3conn)
    _c3cls0 = _c3v5.classes(_c3m0)
    _c3worst = _c3v5.scope_of(_c3m0, True).get("bi-dashboards")
    _c3m1 = _c3v5.Model.from_conn(_c3conn)
    with open(os.path.join(HERE, "changes", "bi_to_orders.json"), encoding="utf-8") as _c3f:
        for _c3op in json.load(_c3f)["ops"]:
            _c3v5._apply_model(_c3m1, _c3op)
    _c3cls1 = _c3v5.classes(_c3m1)
finally:
    _c3conn.close()
_c3path = getattr(_c3worst, "path", None) or []
check("C3 BI is UNRESOLVED before the edit (worst-case route through data-warehouse), OTHER after it (the BLOCK); the "
      "repair adds no link, so PASS returns BI to its pre-edit class, not out of scope",
      _c3cls0.get("bi-dashboards") == "UNRESOLVED" and _c3cls1.get("bi-dashboards") == "OTHER"
      and len(_c3path) > 2 and _c3path[:2] == ["bi-dashboards", "data-warehouse"] and _c3path[-1] == "checkout-api",
      f"before {_c3cls0.get('bi-dashboards')}, after edit {_c3cls1.get('bi-dashboards')}; worst-case route {' -> '.join(_c3path)}")

# C4: the same BI change under the stricter policy (restricted_hops=review) is REVIEW REQUIRED, never PASS, and names
# the one unresolved fact (README step 4).
import tempfile as _c4tmp  # noqa: E402
_c4dir = _c4tmp.mkdtemp(prefix="acc-review-policy-")
try:
    _c4sha = store.sha256(STORE)
    _c4store = os.path.join(_c4dir, "review.rl")
    _c4b = subprocess.run([sys.executable, "-m", "scopemoat", "build-store", _c4store, "--policy", "review"], cwd=HERE,
                          capture_output=True, text=True, encoding="utf-8", timeout=300)
    _c4c = subprocess.run([sys.executable, "-m", "scopemoat", "check", _c4store, "changes/bi_to_orders.json"], cwd=HERE,
                          capture_output=True, text=True, encoding="utf-8", timeout=300)
    check("C4 under restricted_hops=review the BI change is REVIEW REQUIRED (exit 2), not PASS, and names the one fact: "
          "whether orders-api forwards traffic from bi-dashboards on to checkout-api; the committed store is untouched",
          _c4b.returncode == 0 and _c4c.returncode == 2
          and "VERDICT:  REVIEW REQUIRED: 1 system(s) gain access" in _c4c.stdout
          and "whether orders-api forwards traffic from bi-dashboards on to checkout-api" in _c4c.stdout
          and store.sha256(STORE) == _c4sha,
          f"build exit {_c4b.returncode}, check exit {_c4c.returncode}; store {store.sha256(STORE)[:12]}")
finally:
    shutil.rmtree(_c4dir, ignore_errors=True)

# D: the gate consumes Relate's confirmed scope (scopemoat/relate_scope.py), the Python rules must agree, and any
# disagreement or Relate failure refuses the change as REVIEW REQUIRED (never PASS). experiments/force_relate.py forces
# Relate's answer in one process only.
def _force(mode, *args):
    return subprocess.run([sys.executable, "-m", "experiments.force_relate", mode, "--", *args], cwd=HERE,
                          capture_output=True, text=True, encoding="utf-8", timeout=300)


_d1 = _force("count", "check", "graph/brightline.rl", "changes/bi_to_orders.json")
check("D1 the gate asks Relate for the confirmed scope on the baseline and on the changed graph (2 calls), and the demo "
      "change is BLOCK with Relate's path",
      _d1.returncode == 1 and "known_scope calls=2" in _d1.stderr and "VERDICT:  BLOCK: 1 system(s) enter scope" in _d1.stdout
      and "Relate path: bi-dashboards -> orders-api -> checkout-api" in _d1.stdout,
      f"exit {_d1.returncode}; {_d1.stderr.strip().splitlines()[-1] if _d1.stderr.strip() else 'no stderr'}")
_d2 = _force("drop", "check", "graph/brightline.rl", "changes/bi_to_orders.json")
check("D2 Relate's answer decides: if Relate's rows omit bi-dashboards, the same change is not BLOCK or PASS but REVIEW "
      "REQUIRED (exit 2), naming the disagreement",
      _d2.returncode == 2 and "Relate and the Python rules disagree on the confirmed scope" in _d2.stdout
      and "changed bi-dashboards: Relate OUT, Python OTHER" in _d2.stdout,
      f"exit {_d2.returncode}")
_d3 = _force("add", "check", "graph/brightline.rl", "changes/bi_to_orders.json")
check("D3 Python must agree: a system Relate adds that the Python rules do not put in scope makes the change REVIEW "
      "REQUIRED (exit 2), naming it",
      _d3.returncode == 2 and "changed wiki: Relate OTHER, Python OUT" in _d3.stdout, f"exit {_d3.returncode}")
_d4 = _force("unavailable", "check", "graph/brightline.rl", "changes/bi_to_orders.json")
check("D4 Relate unavailable: REVIEW REQUIRED (exit 2), never PASS",
      _d4.returncode == 2 and "Relate could not compute the confirmed scope for this change" in _d4.stdout,
      f"exit {_d4.returncode}")
_d5dir = tempfile.mkdtemp(prefix="acc-force-hook-")
try:
    _d5 = os.path.join(_d5dir, "repo")
    clone_here(_d5)
    for _k, _v in (("user.email", "acc@example.com"), ("user.name", "acc")):
        subprocess.run(["git", "config", _k, _v], cwd=_d5, capture_output=True)
    subprocess.run([sys.executable, "-m", "scopemoat", "install-hook"], cwd=_d5, capture_output=True, timeout=120)
    _hp = os.path.join(_d5, ".git", "hooks", "pre-commit")
    with open(_hp, encoding="utf-8") as _f:
        _hook = _f.read()
    with open(_hp, "w", encoding="utf-8", newline="\n") as _f:
        _f.write(_hook.replace("-m scopemoat gate", "-m experiments.force_relate drop -- gate"))
    with open(os.path.join(HERE, "t3/runs/20261130T025027Z_bi_order_status/trace.json"), encoding="utf-8") as _f:
        _comp = json.load(_f)["steps"][0]["compose"]
    with open(os.path.join(_d5, "deploy", "compose.yaml"), "w", encoding="utf-8", newline="\n") as _f:
        _f.write(_comp)
    subprocess.run(["git", "add", "deploy/compose.yaml"], cwd=_d5, capture_output=True)
    _head0 = subprocess.run(["git", "rev-parse", "HEAD"], cwd=_d5, capture_output=True, text=True).stdout
    _d5c = subprocess.run(["git", "commit", "-m", "forced disagreement"], cwd=_d5, capture_output=True, text=True,
                          encoding="utf-8", timeout=300)
    _head1 = subprocess.run(["git", "rev-parse", "HEAD"], cwd=_d5, capture_output=True, text=True).stdout
    _d5out = _d5c.stdout + _d5c.stderr
    check("D5 through the installed Git hook, a forced Relate/Python disagreement refuses the commit (exit 2) with the "
          "diagnostic, and HEAD does not move",
          _d5c.returncode != 0 and "Relate and the Python rules disagree on the confirmed scope" in _d5out
          and "Commit blocked by ScopeMoat (exit 2)" in _d5out and _head0 == _head1,
          f"commit exit {_d5c.returncode}; HEAD moved {_head0 != _head1}")
finally:
    shutil.rmtree(_d5dir, ignore_errors=True)

# D6-D8 (v1.0.5): the second opinion is independent of Relate. A consistent wrong Relate transit answer (the class
# queries and the path rows both wrong, so they agree with each other) is caught only by ScopeMoat's own Python
# transit search. On v1.0.4 the same injected addition gave BLOCK with 2 systems (the Python side reused Relate's
# path query), and the omission was held only by the worst case.
_d6 = _force("transit-drop", "check", "graph/brightline.rl", "changes/bi_to_orders.json")
check("D6 independent Python transit: Relate's transit rows omit bi-dashboards in every answer; the gate is REVIEW "
      "REQUIRED (exit 2) because Python's own search still finds it",
      _d6.returncode == 2 and "Relate and the Python rules disagree on the confirmed scope" in _d6.stdout
      and "changed bi-dashboards: Relate OUT, Python OTHER" in _d6.stdout, f"exit {_d6.returncode}")
_d7 = _force("transit-add", "check", "graph/brightline.rl", "changes/bi_to_orders.json")
check("D7 independent Python transit: Relate's transit answer adds wiki consistently (class queries and path rows); "
      "the gate is REVIEW REQUIRED (exit 2) because Python's own search does not find it",
      _d7.returncode == 2 and "Relate and the Python rules disagree on the confirmed scope" in _d7.stdout
      and "changed wiki: Relate OTHER, Python OUT" in _d7.stdout, f"exit {_d7.returncode}")
for _mode, _who in (("transit-drop", "changed bi-dashboards: Relate OUT, Python OTHER"),
                    ("transit-add", "changed wiki: Relate OTHER, Python OUT")):
    _d8dir = tempfile.mkdtemp(prefix="acc-force-transit-")
    try:
        _d8 = os.path.join(_d8dir, "repo")
        clone_here(_d8)
        for _k, _v in (("user.email", "acc@example.com"), ("user.name", "acc")):
            subprocess.run(["git", "config", _k, _v], cwd=_d8, capture_output=True)
        subprocess.run([sys.executable, "-m", "scopemoat", "install-hook"], cwd=_d8, capture_output=True, timeout=120)
        _hp = os.path.join(_d8, ".git", "hooks", "pre-commit")
        with open(_hp, encoding="utf-8") as _f:
            _hook = _f.read()
        with open(_hp, "w", encoding="utf-8", newline="\n") as _f:
            _f.write(_hook.replace("-m scopemoat gate", f"-m experiments.force_relate {_mode} -- gate"))
        with open(os.path.join(HERE, "t3/runs/20261130T025027Z_bi_order_status/trace.json"), encoding="utf-8") as _f:
            _comp = json.load(_f)["steps"][0]["compose"]
        with open(os.path.join(_d8, "deploy", "compose.yaml"), "w", encoding="utf-8", newline="\n") as _f:
            _f.write(_comp)
        subprocess.run(["git", "add", "deploy/compose.yaml"], cwd=_d8, capture_output=True)
        _h0 = subprocess.run(["git", "rev-parse", "HEAD"], cwd=_d8, capture_output=True, text=True).stdout
        _c = subprocess.run(["git", "commit", "-m", f"forced {_mode}"], cwd=_d8, capture_output=True, text=True,
                            encoding="utf-8", timeout=300)
        _h1 = subprocess.run(["git", "rev-parse", "HEAD"], cwd=_d8, capture_output=True, text=True).stdout
        _out = _c.stdout + _c.stderr
        check(f"D8 through the installed Git hook, {_mode} is REVIEW REQUIRED (exit 2), names the mismatch, and HEAD "
              "does not move",
              _c.returncode != 0 and _who in _out and "Commit blocked by ScopeMoat (exit 2)" in _out and _h0 == _h1,
              f"commit exit {_c.returncode}; HEAD moved {_h0 != _h1}")
    finally:
        shutil.rmtree(_d8dir, ignore_errors=True)

# E: the pull request check runs the base branch's engine, not the pull request's, and holds any pull request that
# changes the gate itself for review (ci/pr_check.py). Each case runs pr_check.py from a fresh base checkout.
_edir = tempfile.mkdtemp(prefix="acc-prcheck-")
try:
    _er = os.path.join(_edir, "repo")
    clone_here(_er)

    def _eg(*a):
        return subprocess.run(["git", *a], cwd=_er, capture_output=True, text=True, encoding="utf-8")

    _eg("config", "user.email", "acc@example.com"), _eg("config", "user.name", "acc")
    _ebase = _eg("rev-parse", "HEAD").stdout.strip()
    with open(os.path.join(HERE, "t3/runs/20261130T025027Z_bi_order_status/trace.json"), encoding="utf-8") as _f:
        _ecomp = json.load(_f)["steps"][0]["compose"]

    def _epr(name, edits):
        _eg("checkout", "-q", "-B", name, _ebase)
        for rel, fn in edits:
            p = os.path.join(_er, rel)
            with open(p, encoding="utf-8") as f:
                s = f.read()
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(fn(s))
        _eg("commit", "-q", "-am", name)
        sha = _eg("rev-parse", "HEAD").stdout.strip()
        _eg("checkout", "-q", "--detach", _ebase)
        r = subprocess.run([sys.executable, "ci/pr_check.py", _ebase, sha], cwd=_er, capture_output=True, text=True,
                           encoding="utf-8", timeout=600, env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
        _eg("reset", "-q", "--hard", _ebase), _eg("clean", "-qfd")
        return r

    _bi = ("deploy/compose.yaml", lambda s: _ecomp)
    _off = ("scopemoat/__main__.py", lambda s: "import sys\nsys.exit(0)\n")
    _e1 = _epr("pr-bi", [_bi])
    check("E1 pull request check: the BI change alone is BLOCK (exit 1)",
          _e1.returncode == 1 and "## ScopeMoat: BLOCK" in _e1.stdout, f"exit {_e1.returncode}")
    _e2 = _epr("pr-bi-engine-off", [_bi, _off])
    check("E2 pull request check: the same change plus an edit that switches the gate off in the pull request's own "
          "engine is still BLOCK (exit 1): the check runs the base branch's engine",
          _e2.returncode == 1 and "## ScopeMoat: BLOCK" in _e2.stdout, f"exit {_e2.returncode}")
    _e3 = _epr("pr-engine-comment", [("scopemoat/engine.py", lambda s: s + "\n# harmless comment\n")])
    check("E3 pull request check: a pull request that changes the gate itself (here a comment in scopemoat/engine.py) "
          "is REVIEW REQUIRED (exit 2), naming the files",
          _e3.returncode == 2 and "changes the gate itself" in _e3.stdout and "scopemoat/engine.py" in _e3.stdout,
          f"exit {_e3.returncode}")
finally:
    shutil.rmtree(_edir, ignore_errors=True)

# Q: a direct join to a CDE network names the system entering the CDE in the headline and in the Relate line
# (known quirk 1: v1.0.3 printed "0 move into the CDE" and "Relate: no new path to the CDE" for this case).
_qdir = tempfile.mkdtemp(prefix="acc-quirk1-")
try:
    _qr = os.path.join(_qdir, "repo")
    clone_here(_qr)
    with open(os.path.join(_qr, "deploy", "compose.yaml"), encoding="utf-8") as _f:
        _qs = _f.read()
    _qi = _qs.index("  bi-dashboards:")
    _qj = _qs.index("networks: [bi-net]", _qi)
    with open(os.path.join(_qr, "deploy", "compose.yaml"), "w", encoding="utf-8", newline="\n") as _f:
        _f.write(_qs[:_qj] + "networks: [bi-net, checkout-net]" + _qs[_qj + len("networks: [bi-net]"):])
    subprocess.run(["git", "add", "deploy/compose.yaml"], cwd=_qr, capture_output=True)
    _q = subprocess.run([sys.executable, "-m", "scopemoat", "gate"], cwd=_qr, capture_output=True, text=True,
                        encoding="utf-8", timeout=300, env={**os.environ, "PYTHONPATH": _qr})
    _qd = subprocess.run([sys.executable, "-m", "scopemoat", "check", "graph/brightline.rl", "changes/bi_to_orders.json"],
                         cwd=HERE, capture_output=True, text=True, encoding="utf-8", timeout=300)
    check("Q1 a direct join to a CDE network: the headline names the system entering the CDE directly (no '0 move into the CDE'), "
          "the Relate line credits Relate's in-scope classes instead of 'no new path to the CDE', and the demo headline is unchanged",
          _q.returncode == 1
          and "VERDICT:  BLOCK: 3 system(s) enter scope (1 directly into the CDE: bi-dashboards)\n" in _q.stdout
          and "move into the CDE" not in _q.stdout.split("VERDICT:")[1].splitlines()[0]
          and "no new path to the CDE" not in _q.stdout
          and "Relate:   Relate's in-scope classes put bi-dashboards in the CDE by a direct link; no new path through other systems" in _q.stdout
          and "VERDICT:  BLOCK: 1 system(s) enter scope, 0 move into the CDE" in _qd.stdout,
          f"exit {_q.returncode}")
finally:
    shutil.rmtree(_qdir, ignore_errors=True)

print("[RECORD] T3 agent repair: t3/runs/20261130T025027Z_bi_order_status (replay: python -m t3.clean_replay)")
print("[RECORD] T4 benchmark: t4/runs/live1/README.md (one paid batch, blind-scored; arm B did not win)")

failed = [n for n, s, req in results if req and s != "PASS"]
print(f"\nRequired: {sum(1 for _, s, r in results if r and s == 'PASS')} passed, {len(failed)} failed.")
sys.exit(1 if failed else 0)
