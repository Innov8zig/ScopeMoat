"""Reproduce the CLASSIFICATION.md draft 3 prototype numbers and checks on this machine.

    .\\.venv\\Scripts\\python.exe blind\\prototype\\run_prototype.py

Patches the engine IN MEMORY for this run only (blind/prototype/proto_v3.py). Does not modify
scopeguard/, the store, the fixtures, or the official blind/results.*. Writes
blind/prototype/results.md, results.csv and ablation.md, and prints:
  1. the proposed rule set (R-A to R-E, F1) scored against the frozen expectations,
  2. every rule check,
  3. an ablation matrix: each rule switched off in turn; every rule must break at least one check,
  4. the optional R-F (flow-carrying link with missing evidence is known connectivity), scored separately.
Exit 0 only if every check passes with all proposed rules on and every rule's ablation breaks a check.
"""
import contextlib
import io
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import proto_v3  # noqa: E402

proto_v3.install()
from scopeguard import cli  # noqa: E402
import scopeguard.engine as E  # noqa: E402

S_FIX = os.path.join(HERE, "s_relabeled.json")
M_FIX = os.path.join(ROOT, "fixtures", "t1_missing.json")
B_STORE = os.path.join(ROOT, "graph", "brightline.rl")
EXTRA = {}
F1 = {"on": True}
_orig = cli.load_baseline


def same(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def load_baseline(path):
    conn, label = _orig(path)
    if F1["on"] and same(path, S_FIX):  # F1, S: CDE-initiated token push only
        conn.execute("MATCH (:System {name:'checkout-api'})-[r:CONNECTS_TO]-(:System {name:'orders-api'}) "
                     "SET r.onward = 'none', r.initiator = 'checkout-api', "
                     "r.operation = 'token push from checkout-api to orders-api; orders-api cannot initiate'")
    if F1["on"] and same(path, B_STORE):  # F1, B: stipulated usable restricted onward operation (C6b)
        conn.execute("MATCH (:System {name:'checkout-api'})-[r:CONNECTS_TO]-(:System {name:'orders-api'}) "
                     "SET r.onward = 'usable', r.initiator = 'either', "
                     "r.operation = 'restricted token operation; systems that reach orders-api may use it (C6b)'")
    for p, pairs in EXTRA.items():
        if same(path, p):
            for a, b in pairs:
                conn.execute("MATCH (:System {name:$a})-[r:CONNECTS_TO]-(:System {name:$b}) SET r.onward = 'usable'",
                             {"a": a, "b": b})
    return conn, label


cli.load_baseline = load_baseline


def S():
    # F1 off (ablation): the committed segmented fixture, link still labeled validated
    return S_FIX if F1["on"] else os.path.join(ROOT, "fixtures", "t1_segmented.json")


def cls(path):
    conn, _ = cli.load_baseline(path)
    try:
        best, worst = E.compute_scope(conn), E.compute_scope(conn, True)
    finally:
        conn.close()
    return lambda n: (("CDE" if best[n].category == "CDE" else "OTHER") if n in best
                      else ("UNRESOLVED" if n in worst else "OUT"))


def case(path, ops):
    conn, _ = cli.load_baseline(path)
    try:
        return E.evaluate(conn, ops)
    finally:
        conn.close()


def link(a, b, seg="none"):
    return {"op": "add", "rel": "CONNECTS_TO", "source": a, "target": b, "segmentation": seg}


def flow(a, b, d):
    return {"op": "add", "rel": "SENDS", "source": a, "target": b, "data": d}


REVIEW = "REVIEW REQUIRED"


def checks():
    out = []

    def add(name, ok, ev):
        out.append((name, bool(ok), ev))

    # R-A
    r = case(S(), [flow("token-vault", "crm", "TOKEN")])
    add("a1 R-A token-vault -> crm TOKEN, no link (S): REVIEW naming crm",
        r.verdict == REVIEW and "crm" in r.review, f"{r.verdict} review={sorted(r.review)}")
    r = case(S(), [flow("orders-api", "marketing-email", "TOKEN")])
    add("a2 R-A another ambiguous token flow is not BLOCK", r.verdict != "BLOCK", r.verdict)
    r = case(S(), [flow("checkout-api", "crm", "PAN")])
    add("a3 R-A a PAN flow with no link is BLOCK (C1a)", r.verdict == "BLOCK", r.verdict)
    # R-C (with F1 and C6b)
    EXTRA.clear()
    base = cls(B_STORE)("data-warehouse")
    EXTRA[B_STORE] = [("orders-db", "orders-api"), ("data-warehouse", "orders-db")]
    f2 = cls(B_STORE)
    EXTRA[B_STORE] = [("orders-db", "orders-api")]
    f3 = cls(B_STORE)
    EXTRA.clear()
    add("b1 R-C B: path through two intermediaries, both usable: warehouse UNRESOLVED -> OTHER",
        base == "UNRESOLVED" and f2("data-warehouse") == "OTHER", f"before {base}, after {f2('data-warehouse')}")
    add("b2 R-C only one link usable: warehouse OTHER, BI beyond it stays UNRESOLVED",
        f3("data-warehouse") == "OTHER" and f3("bi-dashboards") == "UNRESOLVED",
        f"warehouse {f3('data-warehouse')}, bi {f3('bi-dashboards')}")
    fS, fB = cls(S()), cls(B_STORE)
    add("c1 F1 orders-api OTHER in S and B (restricted link to the CDE, C2a)",
        fS("orders-api") == "OTHER" and fB("orders-api") == "OTHER", f"S {fS('orders-api')}, B {fB('orders-api')}")
    add("c2 F1 orders-db: S UNRESOLVED (onward none), B OTHER (onward usable, C6b)",
        fS("orders-db") == "UNRESOLVED" and fB("orders-db") == "OTHER", f"S {fS('orders-db')}, B {fB('orders-db')}")
    EXTRA[S()] = [("checkout-api", "orders-api")]
    fM = cls(S())
    EXTRA.clear()
    add("c3 F1 mutation: same S label with onward usable makes orders-db OTHER", fM("orders-db") == "OTHER",
        f"orders-db {fM('orders-db')}")
    # R-D, and R-B for d4 and d6
    r = case(S(), [link("ml-notebooks", "active-directory")])
    add("d1 R-D C09: REVIEW, flags ml-notebooks only, names AD's security services to CDE systems",
        r.verdict == REVIEW and sorted(r.review) == ["ml-notebooks"]
        and "security services" in r.review["ml-notebooks"].reason(), f"{r.verdict} {sorted(r.review)}")
    r = case(M_FIX, [link("bi-dashboards", "orders-api")])
    r2 = case(M_FIX, [link("orders-api", "bi-dashboards")])
    add("d2 R-D C16: REVIEW, flags bi-dashboards only, names the missing-evidence link",
        r.verdict == REVIEW and sorted(r.review) == ["bi-dashboards"]
        and "orders-api -- checkout-api" in r.review["bi-dashboards"].reason(), f"{r.verdict} {sorted(r.review)}")
    add("d3 R-D same change written in reverse flags the same system", sorted(r2.review) == ["bi-dashboards"],
        f"{sorted(r2.review)}")
    r = case(S(), [link("wiki", "hr-system")])
    add("d4 R-B C07 same flat zone: no new reachability, PASS", r.verdict == "PASS", r.verdict)
    r = case(S(), [link("hr-system", "cms")])
    add("d5 R-D design choice: link between two unresolved systems flags both",
        r.verdict == REVIEW and sorted(r.review) == ["cms", "hr-system"], f"{r.verdict} {sorted(r.review)}")
    r = case(B_STORE, [link("hr-system", "wiki")])
    add("d6 R-B C14 (B) same flat office zone: PASS, not BLOCK", r.verdict == "PASS", r.verdict)
    # R-E
    rm = [{"op": "remove", "rel": "CONNECTS_TO", "source": "checkout-api", "target": "orders-api"},
          {"op": "remove", "rel": "SENDS", "source": "checkout-api", "target": "orders-api", "data": "TOKEN"}]
    r = case(S(), rm)
    add("e1 R-E S: removing the link and its token flow is PASS with orders-api pending validation",
        r.verdict == "PASS" and getattr(r, "reductions", []) == ["orders-api"],
        f"{r.verdict} reductions={getattr(r, 'reductions', [])}")
    r = case(S(), rm[:1])
    add("e2 R-A/C7a S: removing the link while the token flow stays is REVIEW (the transfer still happens)",
        r.verdict == REVIEW, f"{r.verdict} review={sorted(r.review)}")
    r = case(B_STORE, [{"op": "remove", "rel": "CONNECTS_TO", "source": "orders-api", "target": "fraud-scoring"}])
    add("e3 R-B B: removing an explicit link between same-zone systems is no reduction (the zone still connects)",
        not getattr(r, "reductions", []), f"{r.verdict} reductions={getattr(r, 'reductions', [])}")
    return out


def score():
    os.environ["SCORE_OUT"] = HERE
    g = runpy.run_path(os.path.join(ROOT, "blind", "score.py"), run_name="prototype")
    g["compute_scope"] = E.compute_scope
    g["evaluate"] = E.evaluate
    g["BASELINES"]["S"] = S()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = g["main"]()
    return code, [line for line in buf.getvalue().splitlines() if line.startswith("Part")]


def main():
    print("== 1. Proposed rules (R-A to R-E, F1) against the frozen expectations")
    code, lines = score()
    print("\n".join(lines))

    print("\n== 2. Rule checks, all proposed rules on")
    base = checks()
    for n, ok, ev in base:
        print(("PASS " if ok else "FAIL ") + n + " :: " + ev)
    failed = sum(1 for _, ok, _ in base if not ok)
    print(f"Rule checks: {len(base) - failed}/{len(base)} pass")

    print("\n== 3. Ablation: each rule off in turn; it must break at least one check")
    rows, untested = [], []
    for rule in ("R-A", "R-B", "R-C", "R-D", "R-E", "F1"):
        if rule == "F1":
            F1["on"] = False
        else:
            proto_v3.RULES[rule] = False
        res = checks()
        if rule == "F1":
            F1["on"] = True
        else:
            proto_v3.RULES[rule] = True
        broke = [n.split(" ")[0] for n, ok, _ in res if not ok]
        rows.append((rule, broke))
        if not broke:
            untested.append(rule)
        print(f"{rule} off: breaks {', '.join(broke) if broke else 'NOTHING (rule untested)'}")

    print("\n== 4. Optional R-F: a link carrying a recorded flow is known connectivity even when evidence is missing")
    proto_v3.RULES["R-F"] = True
    _, rf_lines = score()
    rf = checks()
    proto_v3.RULES["R-F"] = False
    code2, _ = score()  # leave results.* written for the proposed set
    print("\n".join(rf_lines))
    rf_broke = [n.split(" ")[0] for n, ok, _ in rf if not ok]
    print(f"Checks with R-F on: {len(rf) - len(rf_broke)}/{len(rf)} pass"
          + (f" (breaks {', '.join(rf_broke)})" if rf_broke else ""))

    with open(os.path.join(HERE, "ablation.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# Prototype v3 ablation matrix\n\n"
                 "Each rule switched off in turn. A rule whose removal breaks no check is untested.\n\n"
                 "| Rule off | Checks that fail |\n|---|---|\n")
        for rule, broke in rows:
            fh.write(f"| {rule} | {', '.join(broke) if broke else 'none (untested)'} |\n")
        fh.write("\nProposed rules, scored:\n\n" + "\n".join(f"- {line}" for line in lines) + "\n")
        fh.write("\nWith optional R-F on:\n\n" + "\n".join(f"- {line}" for line in rf_lines) + "\n"
                 + (f"- checks broken by R-F: {', '.join(rf_broke)}\n" if rf_broke else "- no check broken by R-F\n"))

    ok = code == 0 and code2 == 0 and failed == 0 and not untested
    print("\nWrote blind/prototype/results.md, results.csv, ablation.md")
    print(f"Prototype only; the engine is unchanged. Overall: {'OK' if ok else 'NOT OK'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
