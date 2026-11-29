"""ScopeGuard command line.

  python -m scopeguard check FIXTURE CHANGE

Exit codes: 0 PASS (no modeled scope expansion), 1 BLOCK, 2 REVIEW REQUIRED,
3 ERROR. Any error exits 3 and never prints PASS.
"""
import json
import os
import sys

import relate

from scopeguard import environment
from scopeguard.engine import BLOCK, PASS, REVIEW, evaluate

EXIT = {PASS: 0, BLOCK: 1, REVIEW: 2}


def load_fixture(path):
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    overrides = {(a, b): seg for a, b, seg in spec.get("overrides", [])}
    conn = relate.connect(":memory:")
    environment.load(conn, overrides)
    return conn, spec


def load_change(path):
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    if not isinstance(spec.get("ops"), list) or not spec["ops"]:
        raise ValueError(f"{path}: change has no ops")
    replaces = None
    if spec.get("replaces"):
        with open(os.path.join(os.path.dirname(path), spec["replaces"]), encoding="utf-8") as f:
            replaces = json.load(f)["ops"]
    return spec, replaces


def check(fixture_path, change_path, out=print):
    conn, fixture = load_fixture(fixture_path)
    try:
        change, replaces = load_change(change_path)
        result = evaluate(conn, change["ops"], replaces)
    finally:
        conn.close()

    out(f"Baseline: {fixture_path}  ({fixture.get('description', '')})")
    out(f"Change:   {change_path}  ({change.get('description', '')})")
    if result.before:
        cde = sum(1 for f in result.before.values() if f.category == "CDE")
        out(f"Before:   {cde} CDE, {len(result.before) - cde} other in scope")
    if result.after:
        cde = sum(1 for f in result.after.values() if f.category == "CDE")
        out(f"After:    {cde} CDE, {len(result.after) - cde} other in scope")
    out(f"VERDICT:  {result.verdict}: {result.summary}")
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
    return result


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 3 or argv[0] != "check":
        print(__doc__)
        return 3
    try:
        result = check(argv[1], argv[2])
    except Exception as e:  # fail closed: never report a pass on error
        print(f"VERDICT:  ERROR: {type(e).__name__}: {e}")
        print("No pass is reported. Fix the input and rerun.")
        return 3
    return EXIT[result.verdict]


if __name__ == "__main__":
    sys.exit(main())
