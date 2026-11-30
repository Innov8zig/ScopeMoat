"""ScopeGuard command line.

  python -m scopeguard check BASELINE CHANGE
      BASELINE is a Relate store (.rl, opened read-only) or a JSON fixture
      (Brightline loaded in memory with segmentation overrides).
  python -m scopeguard build-store [PATH] [--force] [--policy in_scope|review]
      Write the Brightline baseline to a single-file Relate store
      (default graph/brightline.rl). --policy sets restricted_hops: whether a
      system that reaches the CDE only through a system with restricted CDE
      access is in scope (in_scope, the default and PCI's starting point) or
      REVIEW REQUIRED (review). The policy is stored in the baseline, so
      changing it is a reviewed store change.
  python -m scopeguard gate
      Judge the staged deploy/compose.yaml against HEAD (see scopeguard/gate.py).
  python -m scopeguard install-hook
      Install the gate as this repository's git pre-commit hook (a local check).

Exit codes: 0 PASS (no modeled scope expansion), 1 BLOCK, 2 REVIEW REQUIRED,
3 ERROR. Any error exits 3 and never prints PASS.
"""
import json
import os
import sys

import relate

from scopeguard import environment, store
from scopeguard.engine import BLOCK, COVERAGE, PASS, REVIEW, evaluate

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


def check(fixture_path, change_path, out=print):
    conn, baseline = load_baseline(fixture_path)
    try:
        change, replaces = load_change(change_path)
        result = evaluate(conn, change["ops"], replaces)
    finally:
        conn.close()

    out(f"Baseline: {fixture_path}  ({baseline})")
    out(f"Change:   {change_path}  ({change.get('description', '')})")
    report(result, out)
    return result


def report(result, out=print):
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
    from scopeguard.engine import DEFAULT_HOP_POLICY
    return DEFAULT_HOP_POLICY


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ("gate", "install-hook"):
        from scopeguard import gate
        return gate.main(argv if argv[0] == "install-hook" else argv[1:])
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
    if len(argv) != 3 or argv[0] != "check":
        print(__doc__)
        return 3
    try:
        result = check(argv[1], argv[2])
    except Exception as e:  # fail closed: never report a pass on error
        print(f"VERDICT:  ERROR: {type(e).__name__}: {e}")
        print("No pass is reported. Fix the input and rerun.")
        print(COVERAGE)
        return 3
    return EXIT[result.verdict]


# The v5 rules (scopeguard/rules_v5.py) also extend the CLI's baseline loader to read evidence fixtures.
# Installed here, before the entry point below: `python -m scopeguard.cli` runs this file as __main__, and
# main() must never see the pre-v5 loader (it would judge a v5 fixture against Brightline).
from scopeguard import rules_v5 as _rules  # noqa: E402

_rules.install_cli(sys.modules[__name__])


if __name__ == "__main__":
    sys.exit(main())
