"""ScopeMoat command line.

  python -m scopemoat check BASELINE CHANGE [--explain] [--picture FILE.md]
      BASELINE is a Relate store (.rl, opened read-only) or a JSON fixture
      (Brightline loaded in memory with segmentation overrides). --explain also
      prints the Relate (Cypher) reachability query, its parameters and rows.
      --picture writes the new path as a Mermaid diagram drawn from those rows.
  python -m scopemoat build-store [PATH] [--force] [--policy in_scope|review]
      Write the Brightline baseline to a single-file Relate store
      (default graph/brightline.rl). --policy sets restricted_hops: whether a
      system that reaches the CDE only through a system with restricted CDE
      access is in scope (in_scope, the default; ScopeMoat's conservative choice, not PCI SSC text) or
      REVIEW REQUIRED (review). The policy is stored in the baseline, so
      changing it is a reviewed store change.
  python -m scopemoat gate [--explain]
      Judge the staged deploy/compose.yaml against HEAD (see scopemoat/gate.py).
  python -m scopemoat install-hook
      Install the gate as this repository's git pre-commit hook (a local check).
  python -m scopemoat suggest STORE.rl --consumer SYSTEM --candidates A,B,...
      For each candidate source, judge "consumer gets an open link to it" with
      the same engine as check (see scopemoat/suggest.py). Read-only.

Exit codes for check and gate: 0 PASS (no modeled scope expansion), 1 BLOCK,
2 REVIEW REQUIRED, 3 ERROR. Any error exits 3 and never prints PASS.
Exit codes for suggest: 0 some candidate adds no modeled scope, 1 none does,
3 usage or other errors.
"""
import json
import os
import sys

import relate

from scopemoat import environment, store
from scopemoat.engine import BLOCK, COVERAGE, PASS, REVIEW, evaluate

EXIT = {PASS: 0, BLOCK: 1, REVIEW: 2}


def load_baseline(path):
    """Return (working connection, label) for a .rl store or a JSON fixture."""
    if path.lower().endswith(".rl"):
        conn, info = store.open_baseline(path)
        return conn, f"Relate store, read-only, sha256 {info['sha256'][:12]}; {info['description']}"
    conn, spec = load_fixture(path)
    return conn, spec.get("description", "")


def load_fixture(path):
    spec = load_json(path)
    overrides = {(a, b): seg for a, b, seg in spec.get("overrides", [])}
    conn = relate.connect(":memory:")
    environment.load(conn, overrides)
    return conn, spec


def _no_duplicate_members(pairs):
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise ValueError(f"duplicate JSON member(s) {', '.join(dup)}; JSON would silently keep only the last")
    return dict(pairs)


def load_json(path):
    """Load JSON, refusing duplicate object members anywhere in the document."""
    with open(path, encoding="utf-8") as f:
        return json.load(f, object_pairs_hook=_no_duplicate_members)


def load_change(path):
    spec = load_json(path)
    if not isinstance(spec.get("ops"), list) or not spec["ops"]:
        raise ValueError(f"{path}: change has no ops")
    replaces = None
    if spec.get("replaces"):
        replaces = load_json(os.path.join(os.path.dirname(path), spec["replaces"]))["ops"]
    return spec, replaces


def check(fixture_path, change_path, out=print, explain=False, picture=None):
    conn, baseline = load_baseline(fixture_path)
    try:
        change, replaces = load_change(change_path)
        result = evaluate(conn, change["ops"], replaces)
    finally:
        conn.close()

    out(f"Baseline: {fixture_path}  ({baseline})")
    out(f"Change:   {change_path}  ({change.get('description', '')})")
    report(result, out, explain=explain, ops=change["ops"])
    if picture:
        from scopemoat import picture as _pic
        text = _pic.mermaid(result, change["ops"], title=change.get("description"))
        if text:
            ok, msg = _pic.write(picture, text, inputs=(fixture_path, change_path))
            out(f"Picture:  {msg}" if ok else f"Picture:  not written: {msg}")
    return result


def _op_for(pair, ops):
    from scopemoat import reach
    for op in ops or []:
        if op.get("op") == "add" and op.get("rel") == "CONNECTS_TO" and reach.change_id(op["source"], op["target"]) == tuple(pair):
            return op
    return None


def _link_text(op):
    what = op.get("attachment") or "added by the change file"
    return f"{what} (new link {op['source']} -- {op['target']})"


def _link_mattered(rule, pair, changed, conds):
    """Did adding this link change what the promotion rule tests? R1S and R2 test 'open in either direction', R2C
    'open or restricted in either direction' (rules_v5.scope_of), so widening one direction when the other was
    already open changes nothing for them. Other rules: the link must have created or widened a direction."""
    key = tuple(sorted(pair))
    c = (conds or {}).get(key)
    if rule in ("R1S", "R2") and c is not None:
        return c["open_after"] and not c["open_before"]
    if rule == "R2C" and c is not None:
        return c["possible_after"] and not c["possible_before"]
    return changed is None or key in changed


def _promotion(v, promoted, ops, seen=None, changed=None, conds=None):
    """Follow the evidence that put v into the CDE back to what in the change caused it: an added link that changed
    the condition v's rule tests, an added card-data flow on v's route or at v itself, and, when v's route ends at
    another promoted system, that system's cause too. When both a link and an endpoint promotion were needed, both
    are named. Never credit a link merely because it touches v or sits on v's route."""
    seen = (seen or set()) | {v}
    f = promoted[v]
    route = f"({f.rule}: {' -> '.join(f.path)})" if f.path else f"({f.rule})"
    texts = []
    for a, b in zip(f.path, f.path[1:]):
        op = _op_for((a, b), ops)
        if op and _link_mattered(f.rule, (a, b), changed, conds):
            texts.append(f"{_link_text(op)}, which puts {v} in the CDE {route}")
        for o in ops or []:
            if (o.get("op") == "add" and o.get("rel") == "SENDS" and o.get("data") in ("PAN", "SAD")
                    and (o["source"], o["target"]) in ((a, b), (b, a))):
                texts.append(f"new {o['data']} flow {o['source']} -> {o['target']}, which puts {v} in the CDE {route}")
    if not f.path and f.rule == "R1":  # handles card data itself: an added card-data flow at v is the cause
        for o in ops or []:
            if (o.get("op") == "add" and o.get("rel") == "SENDS" and o.get("data") in ("PAN", "SAD")
                    and v in (o["source"], o["target"])):
                texts.append(f"new {o['data']} flow {o['source']} -> {o['target']}, which puts {v} in the CDE (R1)")
    nxt = f.path[-1] if f.path else None
    if nxt and nxt != v and nxt in promoted and nxt not in seen:
        inner = _promotion(nxt, promoted, ops, seen, changed, conds)
        if inner and not inner[0].startswith("cause not traced"):
            texts += [f"{t.split(', which puts ')[0]}, which puts {nxt} in the CDE and so {v} {route}" for t in inner]
    if texts:
        return texts
    return [f"cause not traced: the change puts {v} in the CDE {route}, but no single added link or card-data flow "
            "on that route was found; review the whole change"]


def attribution(result, row, ops):
    """What in the change opened Relate's path. (1) Added links on the path itself, matched by their structured
    endpoint pair. (2) An added link that put a system on the path into the CDE (the path ends where the CDE now
    starts, so that link is not on the path). (3) Otherwise: said explicitly that the cause is not traced."""
    texts = []
    for pair in dict.fromkeys(tuple(c) for c in row["changes"] if c):
        op = _op_for(pair, ops)
        texts.append(_link_text(op) if op else f"new link {pair[0]} -- {pair[1]} (not found in the change)")
    promoted = {}
    for d in (getattr(result, "entered_scope", {}) or {}, getattr(result, "moved_to_cde", {}) or {}):
        for n, f in d.items():
            if f.category == "CDE":
                promoted[n] = f
    for v in reversed(row["path"]):
        if v in promoted:
            rec = getattr(result, "reach", None) or {}
            cand = rec.get("candidate") or {}
            changed = {tuple(p) for p in (cand.get("evidence_changes") or [])}
            conds = {tuple(c["pair"]): c for c in (cand.get("pair_conditions") or [])}
            texts.extend(f"{t}; this path reaches the CDE at {v}" for t in _promotion(v, promoted, ops, changed=changed,
                                                                                     conds=conds))
            break  # the path reaches the CDE at its first promoted system from the end
    if not texts:
        texts.append("not traced to a single attachment: the change altered evidence on or around this path "
                     "(forwarding, segmentation or flows); review the whole change")
    return texts


def report_reach(result, out=print, explain=False, ops=None):
    """The Relate (Cypher) reachability answer behind R4/R4R: the path and the change that opened it."""
    rec = getattr(result, "reach", None)
    if not rec:
        return
    if rec.get("error"):
        out("Relate:   the reachability query could not be trusted; REVIEW REQUIRED (see Problem)")
    else:
        cand = {r["system"]: r for r in (rec["candidate"] or {}).get("rows", [])}
        base = {r["system"] for r in (rec["baseline"] or {}).get("rows", [])}
        for name in sorted(rec["new"]):
            row = cand.get(name)
            if not row:
                continue
            out(f"Relate path: {' -> '.join(row['path'])}  (Cypher on the Relate copy of the baseline with the "
                "change applied; no such path before the change)")
            for t in attribution(result, row, ops):
                out(f"Opened by:   {t}")
        direct = sorted(n for n, f in (getattr(result, "entered_scope", None) or {}).items()
                        if getattr(f, "category", None) == "CDE")
        if not rec["new"] and direct:
            out(f"Relate:   Relate's in-scope classes put {', '.join(direct)} in the CDE by a direct link; "
                "no new path through other systems")
        elif not rec["new"]:
            out("Relate:   no new path to the CDE (Cypher on the Relate copy of the baseline, before and after the change)")
        kept = sorted(set(cand) & base & {op.get(e) for op in ops or [] for e in ("source", "target")})
        if kept:
            out(f"Relate:   already reaching the CDE before this change (no new path attributed to it): {', '.join(kept)}")
    if explain:
        for state in ("baseline", "candidate"):
            r = rec.get(state)
            out(f"--explain: Relate query for the {state}" + (f" (revision {r['revision']})" if r else ": not run"))
            if not r:
                continue
            for line in r["query"].splitlines():
                out(f"    {line}")
            out(f"    params: {json.dumps(r['params'], sort_keys=True)}")
            out(f"    rows ({len(r['rows'])}):")
            for row in r["rows"]:
                out(f"      {json.dumps(row, sort_keys=True)}")


def report(result, out=print, explain=False, ops=None):
    """Print a verdict with its findings. Shared by check and the commit gate."""
    if result.before:
        cde = sum(1 for f in result.before.values() if f.category == "CDE")
        out(f"Before:   {cde} CDE, {len(result.before) - cde} other in scope")
    if result.after:
        cde = sum(1 for f in result.after.values() if f.category == "CDE")
        out(f"After:    {cde} CDE, {len(result.after) - cde} other in scope")
    out(f"VERDICT:  {result.verdict}: {result.summary}")
    out(COVERAGE)
    for n in result.notes:
        out(f"Note:     {n}")
    for title, items in (("Enters scope", result.entered_scope),
                         ("Moves into the CDE", result.moved_to_cde),
                         ("Review required (insufficient segmentation evidence)", result.review)):
        if items:
            out(f"{title}:")
            for name in sorted(items, key=lambda n: (items[n].rule, n)):
                f = items[name]
                out(f"  [{f.rule}] {name} ({f.category}): {f.reason()}")
    report_reach(result, out, explain, ops)
    for link in result.missing_evidence:
        out(f"Missing segmentation evidence: {link}")
    for p in result.problems:
        out(f"Problem:  {p}")
    if result.removed_flows:
        out("Removed from the replaced proposal:")
        for r in result.removed_flows:
            out(f"  - {r}")
    if result.dependencies and result.verdict == PASS:
        out("Remaining dependencies of changed systems:")
        for name, lines in result.dependencies.items():
            out(f"  {name}:")
            for line in lines:
                out(f"    {line}")


def engine_default_policy():
    from scopemoat.engine import DEFAULT_HOP_POLICY
    return DEFAULT_HOP_POLICY


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ("gate", "install-hook"):
        from scopemoat import gate
        return gate.main(argv if argv[0] == "install-hook" else argv[1:])
    if argv and argv[0] in ("export-reach", "chokepoints"):
        from scopemoat import chokepoints
        return chokepoints.main(argv)
    if argv and argv[0] == "suggest":
        from scopemoat import suggest
        return suggest.main(argv[1:])
    if argv and argv[0] == "build-store":
        rest, policy, force = argv[1:], engine_default_policy(), False
        args = []
        while rest:
            a = rest.pop(0)
            if a == "--force":
                force = True
            elif a == "--policy" and rest:
                policy = rest.pop(0)
            elif a.startswith("--policy="):
                policy = a.split("=", 1)[1]
            else:
                args.append(a)
        if len(args) > 1:
            print(__doc__)
            return 3
        try:
            path = store.build(args[0] if args else store.DEFAULT_STORE, force=force, policy=policy)
        except Exception as e:
            print(f"ERROR: {type(e).__name__}: {e}")
            return 3
        print(f"Wrote {path} (sha256 {store.sha256(path)[:12]}, restricted_hops={policy})")
        return 0
    explain = "--explain" in argv
    argv = [a for a in argv if a != "--explain"]
    picture = None
    if "--picture" in argv:
        i = argv.index("--picture")
        if i + 1 >= len(argv):
            print(__doc__)
            return 3
        picture = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if len(argv) != 3 or argv[0] != "check":
        print(__doc__)
        return 3
    try:
        result = check(argv[1], argv[2], explain=explain, picture=picture)
    except Exception as e:  # fail closed: never report a pass on error
        print(f"VERDICT:  ERROR: {type(e).__name__}: {e}")
        print("No pass is reported. Fix the input and rerun.")
        print(COVERAGE)
        return 3
    return EXIT[result.verdict]


# The v5 rules (scopemoat/rules_v5.py) also extend the CLI's baseline loader to read evidence fixtures.
# Installed here, before the entry point below: `python -m scopemoat.cli` runs this file as __main__, and
# main() must never see the pre-v5 loader (it would judge a v5 fixture against Brightline).
from scopemoat import rules_v5 as _rules  # noqa: E402

_rules.install_cli(sys.modules[__name__])


if __name__ == "__main__":
    sys.exit(main())
