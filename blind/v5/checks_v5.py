"""v5 checks, written before any v5 code (Nov 29, 2026). Contract: blind/v4/FORMAT.md as amended by blind/v5/RULES.md.

    .\\.venv\\Scripts\\python.exe blind\\v5\\checks_v5.py                     run against scopeguard as installed
    .\\.venv\\Scripts\\python.exe blind\\v5\\checks_v5.py --patch PATH.py     run against a prototype that patches
                                                                          the engine in memory (install())

Uses only the public engine surface: cli.load_baseline, engine.compute_scope, engine.evaluate,
Result fields (verdict, entered_scope, moved_to_cde, review, reductions) and Finding.reason().
Every check is tied to a requirement in the approval table (Daniel and ChatGPT, Nov 29).
Exit 0 only if every check passes.
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FX = os.path.join(os.path.dirname(HERE), "v4", "fixtures")
FX5 = os.path.join(HERE, "fixtures")
sys.path.insert(0, ROOT)

if "--patch" in sys.argv:
    path = sys.argv[sys.argv.index("--patch") + 1]
    spec = importlib.util.spec_from_file_location("v4patch", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.install()

from scopeguard import cli  # noqa: E402
import scopeguard.engine as E  # noqa: E402

REVIEW = "REVIEW REQUIRED"


def fx(name):
    return os.path.join(FX5, name) if os.path.exists(os.path.join(FX5, name)) else os.path.join(FX, name)


def scopes(path):
    conn, _ = cli.load_baseline(path)
    try:
        return E.compute_scope(conn), E.compute_scope(conn, True)
    finally:
        conn.close()


def systems(path):
    conn, _ = cli.load_baseline(path)
    try:
        return {r["n"] for r in conn.execute("MATCH (s:System) RETURN s.name AS n")}
    finally:
        conn.close()


def cls(path):
    """Class lookup. An unknown system name raises: a check must never pass on a system that is not loaded."""
    best, worst = scopes(path)
    known = systems(path)

    def f(n):
        if n not in known:
            raise KeyError(f"system {n!r} is not in the loaded graph ({os.path.basename(path)})")
        return ("CDE" if best[n].category == "CDE" else "OTHER") if n in best else ("UNRESOLVED" if n in worst else "OUT")
    return f


def case(path, ops):
    conn, _ = cli.load_baseline(path)
    try:
        return E.evaluate(conn, ops)
    finally:
        conn.close()


def link(a, b, seg="none", **kw):
    return dict({"op": "add", "rel": "CONNECTS_TO", "source": a, "target": b, "segmentation": seg}, **kw)


def rmlink(a, b):
    return {"op": "remove", "rel": "CONNECTS_TO", "source": a, "target": b}


def flow(a, b, d, mech=None):
    o = {"op": "add", "rel": "SENDS", "source": a, "target": b, "data": d}
    if mech:
        o["mechanism"] = mech
    return o


def rmflow(a, b, d):
    return {"op": "remove", "rel": "SENDS", "source": a, "target": b, "data": d}


def red(r):
    return set(getattr(r, "reductions", []) or [])


def entered(r):
    return set(r.entered_scope) | set(r.moved_to_cde)


def text(r, n):
    if n in r.review:
        return r.review[n].reason()
    for p, members in (getattr(r, "review_groups", {}) or {}).items():
        if n in members:
            return r.review[p].reason()
    return ""


def affected(r):
    """Primary findings plus systems grouped under them."""
    out = set(r.review)
    for members in (getattr(r, "review_groups", {}) or {}).values():
        out |= set(members)
    return out


def hop(path, a, b):
    return any(x == a and y == b for x, y in zip(path, path[1:]))


CHECKS = []


def check(cid, req, fn):
    try:
        ok, ev = fn()
    except Exception as e:  # a crash is a failure, never a pass
        ok, ev = False, f"ERROR {type(e).__name__}: {e}"
    CHECKS.append((cid, req, bool(ok), ev))


S, M, B = fx("S.json"), fx("M.json"), fx("B.json")

# ---- Release checks (must hold at release) -------------------------------------------------
def _c01():
    before = cls(S)("ml-notebooks")
    r = case(S, [link("ml-notebooks", "jump-host")])
    return (before == "UNRESOLVED" and r.verdict == "BLOCK" and "ml-notebooks" in r.entered_scope
            and r.entered_scope["ml-notebooks"].category != "CDE",
            f"before {before}; {r.verdict}; entered {sorted(r.entered_scope)}")
check("REL-1", "C01 release: notebooks UNRESOLVED -> OTHER on a direct link to the CDE bastion, BLOCK", _c01)
check("REL-2", "C02 release: token push to CRM, unknown mechanism, no link: REVIEW with crm as the primary finding, naming token-vault -> crm",
      lambda: (lambda r: (r.verdict == REVIEW and sorted(r.review) == ["crm"] and "token-vault -> crm" in text(r, "crm"),
                          f"{r.verdict} primary {sorted(r.review)} | {text(r, 'crm')}"))(
          case(S, [flow("token-vault", "crm", "TOKEN")])))
check("REL-3", "C09 release: REVIEW with a finding at ml-notebooks whose reason names AD, a CDE target and the identity/access gap (other findings allowed only with their own route)",
      lambda: (lambda r: (r.verdict == REVIEW and "ml-notebooks" in r.review
                          and "active-directory" in text(r, "ml-notebooks") and "token-vault" in text(r, "ml-notebooks")
                          and "identit" in text(r, "ml-notebooks"), f"{r.verdict} {sorted(r.review)} | {text(r, 'ml-notebooks')}"))(
          case(S, [link("ml-notebooks", "active-directory")])))
check("REL-4", "C14 release: HR to wiki in B (same flat office zone): PASS",
      lambda: (lambda r: (r.verdict == "PASS", r.verdict))(case(B, [link("hr-system", "wiki")])))
check("REL-5", "C16 release: BI to order API in M: REVIEW with a finding at bi-dashboards naming the missing evidence (other findings allowed only with their own route)",
      lambda: (lambda r: (r.verdict == REVIEW and "bi-dashboards" in r.review
                          and "orders-api -> checkout-api" in text(r, "bi-dashboards"), f"{r.verdict} {sorted(r.review)} | {text(r, 'bi-dashboards')}"))(
          case(M, [link("bi-dashboards", "orders-api")])))

# ---- C7c transit fixture (A next to the bastion, B next to A) --------------------------------
for name, want in (("unknown", "UNRESOLVED"), ("usable", "OTHER"), ("denied", "OUT")):
    def _t(name=name, want=want):
        best, worst = scopes(fx(f"mini_transit_{name}.json"))
        f = cls(fx(f"mini_transit_{name}.json"))
        ok = f("A") == "OTHER" and f("B") == want
        if name == "denied":
            ok = ok and "B" not in worst  # a verified denial holds in both passes
        return ok, f"A {f('A')}, B {f('B')}"
    check(f"TRN-{name}", f"Transit: A OTHER; B {want} when A's relay is {name}" +
          (" (denial holds in the worst case too)" if name == "denied" else ""), _t)

# ---- Direction and operation through the normal loaders --------------------------------------
def _f_a():
    f = cls(S)
    best, worst = scopes(S)
    path = worst["orders-db"].path if "orders-db" in worst else []
    return (f("orders-api") == "OTHER" and f("orders-db") != "OTHER" and not hop(path, "orders-api", "checkout-api"),
            f"orders-api {f('orders-api')}, orders-db {f('orders-db')}, worst path {path}")
check("DIR-1", "S push cannot be used in reverse: orders-db never reaches checkout-api through orders-api, either pass", _f_a)
def _f_b():
    best, _ = scopes(B)
    f = cls(B)
    path = best["orders-db"].path if "orders-db" in best else []
    return f("orders-db") == "OTHER" and hop(path, "orders-api", "checkout-api"), f"orders-db {f('orders-db')} via {path}"
check("DIR-2", "B's stipulated operation is usable as documented: orders-db OTHER via orders-api -> checkout-api", _f_b)
check("DIR-3", "Same restricted label, orders-api may start traffic and relays: orders-db OTHER",
      lambda: (lambda f: (f("orders-db") == "OTHER", f("orders-db")))(cls(fx("S_var_initiator_both.json"))))
check("DIR-4", "Relay only flipped (usable), orders-api still cannot start traffic: orders-db exactly as in S",
      lambda: (lambda f, g: (f("orders-db") == g("orders-db") == "UNRESOLVED", f"variant {f('orders-db')}, S {g('orders-db')}"))(
          cls(fx("S_var_relay_no_initiation.json")), cls(S)))
check("DIR-8", "Initiation only flipped (orders-api may start traffic), relay still none: orders-db exactly as in S",
      lambda: (lambda f, g: (f("orders-db") == g("orders-db") == "UNRESOLVED", f"variant {f('orders-db')}, S {g('orders-db')}"))(
          cls(fx("S_var_initiation_only.json")), cls(S)))
check("DIR-5", "Operations compose: B with orders-api relaying only 'reports': orders-db UNRESOLVED (not OTHER through it)",
      lambda: (lambda f: (f("orders-db") == "UNRESOLVED", f("orders-db")))(cls(fx("B_var_ops_reports.json"))))
check("DIR-6", "Composition fixture: I1 relays only 'tokens'; X's 'reports' traffic does not compose: X OUT both passes",
      lambda: (lambda f: (f("I1") == "OTHER" and f("X") == "OUT", f"I1 {f('I1')}, X {f('X')}"))(cls(fx("mini_compose_tokens_only.json"))))
check("DIR-7", "Composition: X's 'reports' traffic, I1 relays 'reports' over a link that can carry it: X OTHER",
      lambda: (lambda f: (f("X") == "OTHER", f"X {f('X')}"))(cls(fx("mini_compose_reports_any.json"))))
check("DIR-7b", "Composition: I1 relays 'reports' but its link to card carries only 'tokens' (v4 fixture): X OUT",
      lambda: (lambda f: (f("X") == "OUT", f"X {f('X')}"))(cls(fx("mini_compose_reports.json"))))

# ---- R-A: flows keep direction and mechanism -------------------------------------------------
check("RA-1", "Documented direct transfer from the CDE: hr-system OTHER (connectivity from the CDE), BLOCK",
      lambda: (lambda r: (r.verdict == "BLOCK" and "hr-system" in r.entered_scope, f"{r.verdict} {sorted(r.entered_scope)}"))(
          case(S, [flow("checkout-api", "hr-system", "TOKEN", "direct")])))
check("RA-2", "Mediated transfer (path not modelled): REVIEW naming hr-system, not BLOCK",
      lambda: (lambda r: (r.verdict == REVIEW and "hr-system" in r.review, f"{r.verdict} {sorted(r.review)}"))(
          case(S, [flow("checkout-api", "hr-system", "TOKEN", "mediated")])))
check("RA-3", "Reason states the transfer direction (checkout-api -> hr-system)",
      lambda: (lambda r: ("checkout-api -> hr-system" in text(r, "hr-system"), text(r, "hr-system")))(
          case(S, [flow("checkout-api", "hr-system", "TOKEN", "mediated")])))
check("RA-7", "Reason names the transfer's own direction even when the reverse sorts first (token-vault -> crm)",
      lambda: (lambda r: ("token-vault -> crm" in text(r, "crm"), text(r, "crm")))(
          case(S, [flow("token-vault", "crm", "TOKEN")])))
check("RA-4", "PAN flow between two systems already in the CDE, no link: PASS (no expansion)",
      lambda: (lambda r: (r.verdict == "PASS", r.verdict))(case(S, [flow("token-vault", "payment-gateway-link", "PAN")])))
check("RA-5", "PAN flow to a system outside the CDE, no link: BLOCK (C1a)",
      lambda: (lambda r: (r.verdict == "BLOCK" and "crm" in entered(r), f"{r.verdict} {sorted(entered(r))}"))(
          case(S, [flow("checkout-api", "crm", "PAN")])))
check("RA-6", "Token flow orders-api -> marketing-email, unknown mechanism: REVIEW (per-step forwarding: systems behind orders-api could reach the CDE through the new direction while their existing route is closed; was PASS under the shared relay bit)",
      lambda: (lambda r: (r.verdict == REVIEW, f"{r.verdict} {sorted(r.review)} affected {len(affected(r))}"))(case(S, [flow("orders-api", "marketing-email", "TOKEN")])))

# ---- R-B: flat zones ---------------------------------------------------------------------------
check("RB-1", "Sole basis: a 'missing' record between same-zone x and h does not erase zone reachability: x OTHER",
      lambda: (lambda f: (f("x") == "OTHER", f"x {f('x')}"))(cls(fx("mini_zone_missing.json"))))
check("RB-2", "One-direction host control: x cannot start traffic to h: x OUT in both passes",
      lambda: (lambda f: (f("x") == "OUT", f"x {f('x')}"))(cls(fx("mini_zone_x_blocked.json"))))
check("RB-3", "Control documented for the other direction only: x keeps zone reachability to h: x OTHER",
      lambda: (lambda f: (f("x") == "OTHER", f"x {f('x')}"))(cls(fx("mini_zone_h_blocked.json"))))
check("RB-4", "C07: wiki to HR system in the same flat zone: PASS",
      lambda: (lambda r: (r.verdict == "PASS", r.verdict))(case(S, [link("wiki", "hr-system")])))

# ---- R-D: effective change, who gained what ----------------------------------------------------
check("RD-1", "Replacement: notebooks drop their warehouse link and gain an AD link: REVIEW names notebooks, AD, a CDE target, identity",
      lambda: (lambda r: (r.verdict == REVIEW and "ml-notebooks" in r.review and "active-directory" in text(r, "ml-notebooks")
                          and "identit" in text(r, "ml-notebooks"), f"{r.verdict} {sorted(r.review)}"))(
          case(S, [rmlink("ml-notebooks", "data-warehouse"), link("ml-notebooks", "active-directory")])))
check("RD-2", "AD to orders-api (both already in scope): under the uniform rule, REVIEW as one finding at orders-api naming the new route and the per-step relay facts (was PASS under the endpoint rule)",
      lambda: (lambda r: (r.verdict == REVIEW and len(r.review) == 1 and "Change at orders-api" in text(r, sorted(r.review)[0])
                          and "orders-api -> active-directory" in text(r, sorted(r.review)[0])
                          and "whether orders-api forwards traffic from" in text(r, sorted(r.review)[0]),
                          f"{r.verdict} {sorted(r.review)} | {text(r, sorted(r.review)[0]) if r.review else ''}"))(
          case(S, [link("active-directory", "orders-api")])))
check("RD-3", "Both sides materially affected: P -- Q, each one fact from in scope through the other: both flagged, each naming the other's missing link",
      lambda: (lambda r: (r.verdict == REVIEW and sorted(r.review) == ["P", "Q"] and "Q -> card" in text(r, "P") and "P -> card" in text(r, "Q"),
                          f"{r.verdict} {sorted(r.review)}"))(case(fx("mini_both_sided.json"), [link("P", "Q")])))
check("RD-4", "C16 written in the other operation order gives the same findings",
      lambda: (lambda r1, r2: (sorted(r1.review) == sorted(r2.review), f"{sorted(r1.review)} vs {sorted(r2.review)}"))(
          case(M, [link("orders-api", "bi-dashboards")]), case(M, [link("bi-dashboards", "orders-api")])))
check("RD-5", "A change cannot grant itself evidence: a claimed usable relay on a new link to the payment API is treated as missing: REVIEW",
      lambda: (lambda r: (r.verdict == REVIEW, r.verdict))(
          case(S, [link("erp", "checkout-api", "validated", relay={"erp": {"status": "usable"}})])))

# ---- R-E: reductions ---------------------------------------------------------------------------
c17 = [rmlink("checkout-api", "orders-api"), rmflow("checkout-api", "orders-api", "TOKEN")]
check("RE-1", "C17: decommissioning M's documented push and link: PASS, orders-api reported as a reduction pending validation",
      lambda: (lambda r, f: (r.verdict == "PASS" and "orders-api" in red(r) and f("orders-api") == "OTHER",
                             f"{r.verdict} reductions {sorted(red(r))}; M before orders-api {f('orders-api')}"))(case(M, c17), cls(M)))
check("RE-2", "Mixed change: expansion controls the verdict (BLOCK) and the reduction stays visible",
      lambda: (lambda r: (r.verdict == "BLOCK" and "orders-api" in red(r) and "cms" in entered(r),
                          f"{r.verdict} entered {sorted(entered(r))} reductions {sorted(red(r))}"))(
          case(S, c17 + [link("cms", "pos-controller")])))
check("RE-3", "C11: removing one of jump-host's two CDE links: PASS, no reduction (class unchanged)",
      lambda: (lambda r: (r.verdict == "PASS" and not red(r), f"{r.verdict} reductions {sorted(red(r))}"))(
          case(S, [rmlink("jump-host", "checkout-api")])))


# ---- v5: reproduced false PASS (ChatGPT, Nov 29) -------------------------------------------------
check("REL-6", "Repro 1: adding A -- card with missing evidence: A could move OTHER -> CDE: REVIEW names A",
      lambda: (lambda r: (r.verdict == REVIEW and "A" in r.review, f"{r.verdict} {sorted(affected(r))} | {text(r, 'A')}"))(
          case(fx("mini_repro.json"), [link("A", "card", "missing")])))
check("REL-7", "Repro 2: adding B -- A with missing evidence: B rises only if two unknowns line up: REVIEW names B and both facts",
      lambda: (lambda r: (r.verdict == REVIEW and "B" in r.review and "B -> A" in text(r, "B") and "A" in text(r, "B")
                          and "forward" in text(r, "B"), f"{r.verdict} | {text(r, 'B')}"))(
          case(fx("mini_repro.json"), [link("B", "A", "missing")])))

# ---- v5: bystander table (same resolution before and after) ---------------------------------------
def _bys1():
    best, worst = scopes(fx("mini_bystander.json"))
    r = case(fx("mini_bystander.json"), [link("Y", "I2")])
    ceiling_same = "Z" in worst and worst["Z"].category != "CDE"
    return (r.verdict == REVIEW and "Z" in affected(r) and ceiling_same,
            f"{r.verdict} affected {sorted(affected(r))}; Z worst before {worst['Z'].category if 'Z' in worst else 'OUT'}")
check("BYS-1", "Bystander Z: same possible ceiling (OTHER) before and after, but under 'I2 forwards' Z goes OUT -> OTHER only after: REVIEW includes Z", _bys1)
def _bys_table():
    """The bystander table with I1 and I2 made definite. A change cannot carry relay evidence, so Y's forwarding
    toward the new I2 link stays unknown, and Z can rise only through that unknown.
    Rows (Z before, Z after as an exact class, verdict):
      I1 forwards, I2 does not:  OTHER, OTHER, PASS
      I1 does not, I2 does:      OUT, UNRESOLVED, BLOCK (Y enters through I2: known facts establish expansion)
      neither:                   OUT, OUT, PASS"""
    import json, tempfile
    base = json.load(open(fx("mini_bystander.json")))
    rows, ok = [], True
    for i1, i2, want in (("usable", "none", ("OTHER", "OTHER", "PASS")),
                         ("none", "usable", ("OUT", "UNRESOLVED", "BLOCK")),
                         ("none", "none", ("OUT", "OUT", "PASS"))):
        g = json.loads(json.dumps(base))
        for l in g["graph"]["links"]:
            if l["b"] == "bastion" and l["a"] in ("I1", "I2"):
                l["relay"] = {l["a"]: {"status": i1 if l["a"] == "I1" else i2}}
        g2 = json.loads(json.dumps(g))
        g2["graph"]["links"].append({"a": "Y", "b": "I2", "segmentation": "none"})
        paths = []
        for gg in (g, g2):
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as t:
                json.dump(gg, t)
            paths.append(t.name)
        try:
            r = case(paths[0], [link("Y", "I2")])
            got = (cls(paths[0])("Z"), cls(paths[1])("Z"), r.verdict.replace("REVIEW REQUIRED", "REVIEW"))
        finally:
            for p in paths:
                os.remove(p)
        good = got == want
        ok = ok and good
        rows.append(f"I1 {i1}/I2 {i2}: Z {got[0]} -> {got[1]}, {got[2]}" + ("" if good else f" (expected {want})"))
    return ok, "; ".join(rows)
check("BYS-T", "Bystander table, I1 and I2 definite, Y's new forwarding unknown: OTHER->OTHER PASS; OUT->UNRESOLVED BLOCK (Y enters); OUT->OUT PASS", _bys_table)
check("BYS-2", "Negative control: Y and Z confirmed OTHER by verified routes; the new route cannot make them CDE: PASS",
      lambda: (lambda r: (r.verdict == "PASS", f"{r.verdict} {sorted(affected(r))}"))(case(fx("mini_bystander_verified.json"), [link("Y", "I2")])))

# ---- v5: flows (decision D) ---------------------------------------------------------------------------
check("FLOW-1", "Documented push A -> B alone: B OTHER; no reverse initiation inferred, so C (beyond B) is OUT in both passes",
      lambda: (lambda f: (f("B") == "OTHER" and f("C") == "OUT", f"B {f('B')}, C {f('C')}"))(cls(fx("mini_flow_push.json"))))
check("FLOW-2", "Same push plus an independently recorded A -- B connection with undocumented initiation: C UNRESOLVED",
      lambda: (lambda f: (f("B") == "OTHER" and f("C") == "UNRESOLVED", f"B {f('B')}, C {f('C')}"))(cls(fx("mini_flow_push_link.json"))))
check("RA-8", "Offline transfer (no link): REVIEW naming hr-system and the forward direction checkout-api -> hr-system",
      lambda: (lambda r: (r.verdict == REVIEW and "hr-system" in affected(r) and "checkout-api -> hr-system" in text(r, "hr-system"),
                          f"{r.verdict} | {text(r, 'hr-system')}"))(case(S, [flow("checkout-api", "hr-system", "TOKEN", "offline")])))
check("RA-9", "A documented direct flow against a verified denial in the same direction is an explicit evidence conflict: REVIEW, conflict named",
      lambda: (lambda r: (r.verdict == REVIEW and "conflict" in " ".join(list(r.problems) + list(r.notes)).lower(),
                          f"{r.verdict} problems {r.problems} notes {r.notes}"))(case(S, [flow("orders-api", "checkout-api", "TOKEN", "direct")])))

# ---- v5: R-D cases the labels implied ------------------------------------------------------------------
check("RD-6", "Same-pair control replaced across zones: blocked x -> h record removed, a missing-evidence link added: REVIEW names x",
      lambda: (lambda r: (r.verdict == REVIEW and "x" in affected(r), f"{r.verdict} {sorted(affected(r))}"))(
          case(fx("mini_pair_control.json"), [rmlink("x", "h"), link("x", "h", "missing")])))
check("RD-7", "Two unresolved endpoints, U1 -- U2 added; G's forwarding is unknown per ingress: REVIEW names U1 and U2 (G may forward for one and not the other)",
      lambda: (lambda r: (r.verdict == REVIEW and sorted(affected(r)) == ["U1", "U2"], f"{r.verdict} {sorted(affected(r))}"))(case(fx("mini_two_unresolved.json"), [link("U1", "U2")])))
check("RD-7c", "Negative control: G has one recorded forwarding policy: PASS (both depend on the same fact at G either way)",
      lambda: (lambda r: (r.verdict == "PASS", f"{r.verdict} {sorted(affected(r))}"))(case(fx("mini_two_unresolved_common.json"), [link("U1", "U2")])))
check("RD-8", "One-way grant: X cannot start traffic to the CDE member Y; Z gains a link to X: PASS (no resolution lets Z through X)",
      lambda: (lambda r: (r.verdict == "PASS", f"{r.verdict} {sorted(affected(r))}"))(case(fx("mini_oneway.json"), [link("Z", "X")])))
check("RD-9", "Contrast: X may start traffic to Y; Z gains a link to X: REVIEW names Z (if X forwards)",
      lambda: (lambda r: (r.verdict == REVIEW and "Z" in affected(r), f"{r.verdict} {sorted(affected(r))}"))(case(fx("mini_twoway.json"), [link("Z", "X")])))

# ---- v5: R-E informational basis removal ----------------------------------------------------------
check("RE-4", "C11: jump-host loses one CDE basis, class unchanged: reported as basis removed, not as a reduction",
      lambda: (lambda r: ("jump-host" in (getattr(r, "basis_removed", {}) or {}) and not red(r),
                          f"basis_removed {getattr(r, 'basis_removed', None)} reductions {sorted(red(r))}"))(
          case(S, [rmlink("jump-host", "checkout-api")])))

# ---- v5: store round trip -------------------------------------------------------------------------
def _store():
    import tempfile
    build = getattr(cli, "build_store_from_spec", None)
    if build is None:
        return False, "no store writer for the v4/v5 evidence format"
    out = os.path.join(tempfile.mkdtemp(), "b.rl")
    build(B, out)
    fj, fs = cls(B), cls(out)
    names = sorted(systems(B))
    diff = [n for n in names if fj(n) != fs(n)]
    r1 = case(B, [link("hr-system", "wiki")]).verdict
    r2 = case(out, [link("hr-system", "wiki")]).verdict
    return not diff and r1 == r2, f"class differences {diff}; C14 json {r1} store {r2}"
check("STORE-1", "B written to a real .rl store and read back by the production loader: identical classes and verdicts", _store)


# Counterexamples from the brute-force oracle (blind/v5/oracle.py), each the literal rule's answer.
ORACLE_CASES = {
 "oracle_flat_relay": {
  "ops": [
   {
    "op": "remove",
    "rel": "CONNECTS_TO",
    "source": "s2",
    "target": "s1"
   },
   {
    "op": "add",
    "rel": "SENDS",
    "source": "s3",
    "target": "s2",
    "data": "TOKEN"
   }
  ],
  "expect": "REVIEW",
  "risers": [
   "s3"
  ]
 },
 "oracle_dominance": {
  "ops": [
   {
    "op": "add",
    "rel": "SENDS",
    "source": "s2",
    "target": "s7",
    "data": "TOKEN"
   },
   {
    "op": "add",
    "rel": "CONNECTS_TO",
    "source": "s5",
    "target": "s3",
    "segmentation": "none"
   }
  ],
  "expect": "REVIEW",
  "risers": [
   "s2"
  ]
 },
 "oracle_relay_extra": {
  "ops": [
   {
    "op": "remove",
    "rel": "CONNECTS_TO",
    "source": "s5",
    "target": "s6"
   },
   {
    "op": "add",
    "rel": "CONNECTS_TO",
    "source": "s2",
    "target": "s8",
    "segmentation": "none"
   }
  ],
  "expect": "REVIEW",
  "risers": [
   "s4",
   "s5"
  ]
 }
}
for _name, _c in ORACLE_CASES.items():
    check(f"ORC-{_name}", f"{_name}: oracle says {_c['expect']} naming {', '.join(_c['risers'])}",
          lambda _name=_name, _c=_c: (lambda r: (r.verdict.startswith(_c["expect"]) and sorted(affected(r)) == _c["risers"],
                                                 f"{r.verdict} {sorted(affected(r))}"))(case(fx(_name + ".json"), _c["ops"])))
check("MULTI-1", "Two-pair change: x reaches the CDE only through both new links: REVIEW naming x",
      lambda: (lambda r: (r.verdict == REVIEW and "x" in affected(r), f"{r.verdict} {sorted(affected(r))}"))(
          case(fx("mini_two_pair.json"), [rmlink("u", "c"), link("u", "v"), link("x", "w")])))


# Release regressions with outcomes specified by hand from the case's meaning, not computed by scope_of
# (ChatGPT review of v5, Nov 29, 15:10 and 15:12).
check("OPS-1", "Open ingress into a verified reports-only chain (11 systems): the open link can carry reports: BLOCK, x enters",
      lambda: (lambda r: (r.verdict == "BLOCK" and sorted(r.entered_scope) == ["x"], f"{r.verdict} entered {sorted(r.entered_scope)}"))(
          case(fx("ops_chain.json"), [link("x", "i1")])))
check("OPS-2", "Ingress recorded as carrying only 'ssh' into the reports-only chain; y links to x: PASS, nobody enters or is named",
      lambda: (lambda r: (r.verdict == "PASS" and not r.entered_scope and not affected(r), f"{r.verdict} {sorted(r.entered_scope)} {sorted(affected(r))}"))(
          case(fx("ops_chain_ingress_ssh.json"), [link("y", "x")])))
check("OPS-2c", "Control: the same ingress recorded as carrying 'reports': BLOCK, y enters",
      lambda: (lambda r: (r.verdict == "BLOCK" and sorted(r.entered_scope) == ["y"], f"{r.verdict} entered {sorted(r.entered_scope)}"))(
          case(fx("ops_chain_ingress_reports.json"), [link("y", "x")])))
check("OPS-3", "Ingress whose operation is genuinely unknown (the change claims 'ssh'; a claim is not evidence): REVIEW names x and the operation fact",
      lambda: (lambda r: (r.verdict == REVIEW and sorted(affected(r)) == ["x"] and "which operations x -> i1 carries" in text(r, "x"),
                          f"{r.verdict} {sorted(affected(r))} | {text(r, 'x') if 'x' in r.review else ''}"))(
          case(fx("ops_chain.json"), [link("x", "i1", operation="ssh")])))
check("EGR-1", "Independently possible new egress (11 systems): r -> new0 added, r's forwarding unknown on both egresses: REVIEW names x and the new step",
      lambda: (lambda r: (r.verdict == REVIEW and sorted(affected(r)) == ["x"] and "whether r forwards traffic from x on to new0" in text(r, "x"),
                          f"{r.verdict} {sorted(affected(r))} | {text(r, 'x') if 'x' in r.review else ''}"))(
          case(fx("egress_two.json"), [link("r", "new0")])))
check("EGR-2", "Negative control: r has one recorded forwarding policy for both egresses: PASS",
      lambda: (lambda r: (r.verdict == "PASS" and not affected(r), f"{r.verdict} {sorted(affected(r))}"))(
          case(fx("egress_two_common.json"), [link("r", "new0")])))
check("SAD-1", "card -> B with data class SAD: B receives sensitive authentication data, so B is CDE (C1a): BLOCK",
      lambda: (lambda r: (r.verdict == "BLOCK" and "B" in set(r.entered_scope) | set(r.moved_to_cde), f"{r.verdict} entered {sorted(r.entered_scope)} moved {sorted(r.moved_to_cde)} problems {r.problems}"))(
          case(fx("mini_repro.json"), [flow("card", "B", "SAD")])))


# Per-change budget: running out must fail closed (REVIEW, all unresolved systems in one finding), never PASS.
def _with(name, value, fn):
    # with --patch: the prototype's module; without it: the rules the engine was ported to (scopeguard/rules_v5.py)
    m = sys.modules.get("v4patch") or (mod if "mod" in globals() else None) or sys.modules.get("scopeguard.rules_v5")
    if m is None or not hasattr(m, name):
        return False, f"prototype has no {name}"
    old = getattr(m, name)
    setattr(m, name, value)
    try:
        return fn()
    finally:
        setattr(m, name, old)


def _one_unresolved(r):
    heads = [h for h, f in r.review.items() if f.reason().startswith("Change at") is False and "Unresolved:" in f.reason()]
    return heads


check("BUD-1", "Budget spent before any system is settled (EGR-2, normally PASS): REVIEW, one unresolved finding naming x, not PASS",
      lambda: _with("CHANGE_BUDGET_S", 0.0, lambda: (lambda r: (r.verdict == REVIEW and len(_one_unresolved(r)) == 1
                                                                 and "x" in affected(r), f"{r.verdict} unresolved findings {_one_unresolved(r)} named {sorted(affected(r))}"))(
          case(fx("egress_two_common.json"), [link("r", "new0")]))))
check("BUD-2", "Exhaustive search cut off (step cap 0) on RD-7c, normally PASS: REVIEW, one unresolved finding with U1 and U2",
      lambda: _with("FORWARD_CAP", 0, lambda: (lambda r: (r.verdict == REVIEW and len(_one_unresolved(r)) == 1
                                                           and sorted(affected(r)) == ["U1", "U2"], f"{r.verdict} unresolved findings {_one_unresolved(r)} named {sorted(affected(r))}"))(
          case(fx("mini_two_unresolved_common.json"), [link("U1", "U2")]))))
check("BUD-3", "Budget 0 does not weaken BLOCK: the open ingress into the reports chain still BLOCKs with x entering",
      lambda: _with("CHANGE_BUDGET_S", 0.0, lambda: (lambda r: (r.verdict == "BLOCK" and sorted(r.entered_scope) == ["x"], f"{r.verdict} entered {sorted(r.entered_scope)}"))(
          case(fx("ops_chain.json"), [link("x", "i1")]))))
check("BUD-4", "Default budget: the same cases settle exactly (EGR-2 PASS, RD-7c PASS) with no unresolved finding",
      lambda: (lambda r1, r2: (r1.verdict == "PASS" and r2.verdict == "PASS" and not _one_unresolved(r1) and not _one_unresolved(r2),
                               f"{r1.verdict} {r2.verdict}"))(
          case(fx("egress_two_common.json"), [link("r", "new0")]), case(fx("mini_two_unresolved_common.json"), [link("U1", "U2")])))


def main():
    width = max(len(c[0]) for c in CHECKS)
    for cid, req, ok, ev in CHECKS:
        print(f"{'PASS' if ok else 'FAIL'} {cid:<{width}} {req}\n       {ev}")
    failed = [c[0] for c in CHECKS if not c[2]]
    print(f"\nv5 checks: {len(CHECKS) - len(failed)}/{len(CHECKS)} pass" + (f"; failing: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
