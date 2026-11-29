"""Deterministic large environment for the benchmark.

Starts from the 30-system Brightline core and adds business units of generated
systems. The same seed always produces the same graph, so benchmark results can
be reproduced exactly.
"""
import random

from scopeguard import environment as core

UNIT_NAMES = [
    "loyalty", "giftcards", "wholesale", "returns", "subscriptions",
    "marketplace", "store-ops", "supply-chain",
]
ROLES = ["api", "db", "worker", "cache", "queue", "reports", "admin-ui",
         "etl", "search", "scheduler", "notifier", "exporter", "auth-proxy",
         "metrics", "sftp-drop"]
CORE_HUBS = ["orders-api", "data-warehouse", "log-aggregator", "customer-db", "erp"]


def build(seed=42, units=8):
    """Return (systems, connections, flows, secures) lists in the core formats."""
    rng = random.Random(seed)
    systems = list(core.SYSTEMS)
    connections = list(core.CONNECTIONS)
    flows = list(core.FLOWS)
    secures = list(core.SECURES)

    legacy_unit = rng.randrange(units)  # one unit hides a forgotten card data store
    for u in range(units):
        unit = UNIT_NAMES[u]
        names = [f"{unit}-{role}" for role in ROLES]
        for name in names:
            stores = (u == legacy_unit and name.endswith("sftp-drop"))
            role = "legacy export of full card numbers" if stores else name.split("-", 1)[1]
            systems.append((name, unit, role, stores, False, False))

        # Each unit is internally flat: a chain plus a few random extra links.
        for a, b in zip(names, names[1:]):
            connections.append((a, b, False))
        for _ in range(4):
            a, b = rng.sample(names, 2)
            connections.append((a, b, False))

        # Links into the core: most are firewalled, some are not.
        for _ in range(2):
            local = rng.choice(names)
            hub = rng.choice(CORE_HUBS)
            connections.append((local, hub, rng.random() < 0.6))

        # Token flows from the order system into some units.
        if rng.random() < 0.5:
            flows.append(("orders-api", f"{unit}-api", "TOKEN"))

        # Identity provider covers every unit's admin UI.
        secures.append(("active-directory", f"{unit}-admin-ui"))

    return systems, connections, flows, secures


def load(conn, seed=42, units=8):
    systems, connections, flows, secures = build(seed, units)
    for name, zone, role, stores, processes, tokenizer in systems:
        conn.execute(
            "CREATE (:System {name:$n, zone:$z, role:$r, stores_pan:$s, "
            "processes_pan:$p, is_tokenizer:$t})",
            {"n": name, "z": zone, "r": role, "s": stores, "p": processes, "t": tokenizer},
        )
    for a, b, seg in connections:
        conn.execute(
            "MATCH (a:System {name:$a}), (b:System {name:$b}) "
            "CREATE (a)-[:CONNECTS_TO {segmentation:$seg}]->(b)",
            {"a": a, "b": b, "seg": core.seg_value(seg)},
        )
    for a, b, data in flows:
        conn.execute(
            "MATCH (a:System {name:$a}), (b:System {name:$b}) "
            "CREATE (a)-[:SENDS {data:$d}]->(b)",
            {"a": a, "b": b, "d": data},
        )
    for a, b in secures:
        conn.execute(
            "MATCH (a:System {name:$a}), (b:System {name:$b}) CREATE (a)-[:SECURES]->(b)",
            {"a": a, "b": b},
        )
    return len(systems)
