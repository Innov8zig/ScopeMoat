"""Cross-check: v5 transit (R4/R4R, known facts) computed by Relate's Cypher vs the v5 Python transit table.

The engine now asks Relate (scopeguard/reach.py). The Python table is still in rules_v5 (worst case and
resolved-fact searches use it), so on the same model the two must put the same systems in scope with the same
rule. This script compares them on:
  - every fixture this repo ships (Brightline fixtures, blind v4/v5 fixtures, held-out fixtures), before and
    after every frozen and held-out case that applies to them;
  - random graphs from blind/v5/oracle.py (both shapes), with random changes, plus a third shape with
    operation labels and relay operation lists (the label-narrowing part of the rule).
Paths may differ where several routes exist, and with them the R4/R4R label; membership must not.

Run: python blind/v5/reach_crosscheck.py [N per shape, default 300]
Exit 0 only if every shipped fixture loaded and was compared, and there is no membership mismatch.
"""
import glob
import json
import os
import random
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from scopeguard import engine as E, reach, rules_v5 as V  # noqa: E402
import oracle  # noqa: E402

OPS = ["any", "any", "reports", "token-push", "unknown"]


def rand_graph_ops(rng, n):
    g, names, pairs = oracle.rand_graph_b(rng, n)
    for l in g["graph"]["links"]:
        if rng.random() < .4:
            l["operation"] = rng.choice(OPS)
        for e in list(l.get("relay", {})):
            if rng.random() < .5:
                l["relay"][e]["ops"] = rng.sample(["any", "reports", "token-push"], rng.randint(1, 2))
    return g, names, pairs


def compare(m, conn, state, ops=(), before=None):
    py = V.scope_of(m, False)
    prov = reach.Provider(conn, state, ops, E._apply, before)
    cy = V.scope_of(m, False, transit=prov)
    a = {n: f.rule for n, f in py.items()}
    b = {n: f.rule for n, f in cy.items()}
    paths_differ = sum(1 for n in a if n in b and a[n] == b[n] and py[n].path != cy[n].path)
    return set(a) == set(b), a, b, paths_differ


def check_case(conn, ops, label, stats):
    before = V.Model.from_conn(conn)
    ok, a, b, pd = compare(before, conn, "baseline")
    stats["paths_differ"] += pd
    stats["label_only"] += ok and a != b
    if not ok:
        stats["mismatch"].append((label, "baseline", a, b))
    if ops:
        nops, problems, _ = V._normalize(ops)
        if problems or any(o.get(e) not in before.zone for o in nops for e in ("source", "target")):
            return  # evaluate() refuses these before any reachability question is asked
        after = before.copy()
        try:
            for op in nops:
                V._apply_model(after, op)
        except (LookupError, ValueError):
            return
        ok, a, b, pd = compare(after, conn, "candidate", nops, before)
        stats["paths_differ"] += pd
        stats["label_only"] += ok and a != b
        if ok and a != b and (stats["label_example"] is None or len(label) < len(stats["label_example"][0])):
            stats["label_example"] = (label, {k: (a[k], b.get(k)) for k in a if a[k] != b.get(k)})
        if not ok:
            stats["mismatch"].append((label, "candidate", a, b))
    stats["cases"] += 1


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    stats = {"cases": 0, "mismatch": [], "paths_differ": 0, "label_only": 0, "label_example": None}
    from scopeguard import cli
    inv = json.load(open(os.path.join(HERE, "reach_inventory.json"), encoding="utf-8"))
    fixtures = [os.path.join(ROOT, f) for f in inv["fixtures"]]
    cases = [os.path.join(ROOT, c) for c in inv["cases"]]
    shipped = set(glob.glob(os.path.join(ROOT, "fixtures", "t1_*.json")) + [os.path.join(ROOT, "graph", "brightline.rl")]
                  + glob.glob(os.path.join(ROOT, "blind", "v4", "fixtures", "*.json"))
                  + glob.glob(os.path.join(HERE, "fixtures", "*.json"))
                  + glob.glob(os.path.join(ROOT, "blind", "heldout", "fixtures", "*.json"))
                  + glob.glob(os.path.join(ROOT, "blind", "cases", "*.json"))
                  + glob.glob(os.path.join(ROOT, "blind", "heldout", "cases", "*.json"))
                  + glob.glob(os.path.join(ROOT, "changes", "*.json")))
    listed = set(fixtures) | set(cases) | {os.path.join(ROOT, e) for e in inv["excluded"]}
    norm = lambda ps: {os.path.normpath(p) for p in ps}
    inventory_problems = [f"missing: {os.path.relpath(p, ROOT)}" for p in sorted(norm(listed) - norm(shipped))]
    inventory_problems += [f"shipped but not in reach_inventory.json: {os.path.relpath(p, ROOT)}"
                           for p in sorted(norm(shipped) - norm(listed))]
    case_ops = []
    for c in cases:
        try:
            case_ops.append((os.path.basename(c), cli.load_json(c)["ops"]))
        except Exception as e:
            inventory_problems.append(f"case does not parse: {os.path.relpath(c, ROOT)}: {type(e).__name__}: {e}")
    load_failed = []
    for fx in sorted(fixtures):
        for name, ops in [("(none)", [])] + case_ops:
            try:
                conn, _ = cli.load_baseline(fx)
            except Exception as e:
                load_failed.append(f"{os.path.relpath(fx, ROOT)}: {type(e).__name__}: {e}")
                break
            try:
                check_case(conn, ops, f"{os.path.relpath(fx, ROOT)} + {name}", stats)
            finally:
                conn.close()
    fixed = stats["cases"]
    for shape, gen in (("a", oracle.rand_graph), ("b", oracle.rand_graph_b), ("ops", rand_graph_ops)):
        rng = random.Random(f"reach-{shape}")
        done = 0
        while done < n:
            g, names, pairs = gen(rng, rng.randint(5, 8))
            ops = oracle.rand_ops(rng, names, pairs, g)
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as t:
                json.dump(g, t)
            try:
                conn, _ = cli.load_baseline(t.name)
            except Exception:
                os.unlink(t.name)
                continue
            try:
                check_case(conn, ops, f"random {shape} #{done}: {json.dumps(g)} ops {json.dumps(ops)}", stats)
            finally:
                conn.close()
                os.unlink(t.name)
            done += 1
    print(f"inventory: {len(inv['fixtures'])} fixtures, {len(inv['cases'])} cases; problems: {len(inventory_problems)}")
    for p in inventory_problems:
        print(f"  INVENTORY {p}")
    print(f"shipped fixtures loaded: {len(fixtures) - len(load_failed)} of {len(fixtures)}")
    for f in load_failed:
        print(f"  NOT LOADED {f}")
    print(f"fixture x case comparisons: {fixed}; random graphs: {stats['cases'] - fixed}")
    print(f"membership mismatches (a system in scope by one and not the other): {len(stats['mismatch'])}")
    print(f"same membership, R4 vs R4R label differs (Cypher prefers an all-open route): {stats['label_only']}")
    if stats["label_example"]:
        print(f"  smallest label example: (python, cypher) {stats['label_example'][1]}\n    {stats['label_example'][0][:2500]}")
    print(f"same systems and rules, different path chosen: {stats['paths_differ']}")
    for m in stats["mismatch"][:5]:
        label, state, a, b = m
        only_py = {k: v for k, v in a.items() if b.get(k) != v}
        only_cy = {k: v for k, v in b.items() if a.get(k) != v}
        print(f"  {state}: python {only_py} cypher {only_cy}\n    {label[:1500]}")
    if fixed != inv.get("expected_comparisons"):
        print(f"FAIL: {fixed} fixture x case comparisons, the inventory expects {inv.get('expected_comparisons')}")
        return 1
    if inventory_problems or load_failed or not fixtures or fixed == 0:
        print("FAIL: shipped fixtures were not all compared; a cross-check without them proves nothing")
        return 1
    return 0 if not stats["mismatch"] else 1


if __name__ == "__main__":
    sys.exit(main())
