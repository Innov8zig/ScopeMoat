"""Check the large environment: size, scope, and how long a scope check takes."""
import time

import relate

from scopeguard.generator import load
from scopeguard.engine import compute_scope

conn = relate.connect(":memory:")
n = load(conn)
t = time.perf_counter()
scope = compute_scope(conn)
elapsed = time.perf_counter() - t
by_rule = {}
for f in scope.values():
    by_rule[f.rule] = by_rule.get(f.rule, 0) + 1
print(f"{n} systems, {len(scope)} in scope, {elapsed:.2f}s")
print("by rule:", dict(sorted(by_rule.items())))
legacy = [f for f in scope.values() if f.rule in ("R1", "R1S") and "-" in f.system and f.system.split("-")[0] not in ("checkout", "token", "payment", "pos", "chargeback")]
for f in sorted(legacy, key=lambda f: f.system)[:5]:
    print(" ", f.rule, f.system, "|", f.reason())
conn.close()
