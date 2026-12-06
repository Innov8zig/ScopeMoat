"""Persistent baseline: the Brightline environment as a single-file Relate store.

Checks never write to the store. They open it read-only, copy the graph into an
in-memory Relate database, and run the what-if there inside a rolled-back
transaction. Relate 1.4.0 rewrites a single-file store even when a writable
transaction is rolled back, so a read-only open is the only way to guarantee the
committed file stays byte-identical. acceptance.py verifies this with a hash.

Copying fails closed: an unknown label or relationship type in the store raises
instead of being skipped, so the engine never judges a partial graph.
"""
import hashlib
import os
import weakref

import relate

from scopemoat import engine, environment

SCHEMA_VERSION = 1
LABELS = {"System", "Baseline"}
REL_TYPES = {"CONNECTS_TO", "SENDS", "SECURES"}
DEFAULT_STORE = os.path.join("graph", "brightline.rl")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def build(path, force=False, overrides=None, description=None, policy=engine.DEFAULT_HOP_POLICY):
    """Write the Brightline baseline to a new single-file store at path.

    overrides and description exist for test stores (for example a baseline
    with missing segmentation evidence); the committed store uses neither.
    """
    if policy not in engine.HOP_POLICIES:
        raise ValueError(f"unknown policy {policy!r}; choose {', '.join(engine.HOP_POLICIES)}")
    if os.path.exists(path):
        if not force:
            raise FileExistsError(f"{path} exists; pass --force to rebuild it")
        os.remove(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    conn = relate.connect(path)
    try:
        environment.load(conn, overrides)
        conn.execute(
            "CREATE (:Baseline {name:$n, description:$d, source:$s, schema_version:$v, restricted_hops:$p})",
            {"n": "brightline",
             "d": description or "Brightline Outfitters core environment, no overrides (fictional)",
             "s": "scopemoat/environment.py", "v": SCHEMA_VERSION, "p": policy},
        )
    finally:
        conn.close()
    return path


def _copy(src, dst):
    ids = {}
    for row in src.execute("MATCH (n) RETURN id(n) AS i, labels(n) AS l, properties(n) AS p ORDER BY i"):
        if len(row["l"]) != 1 or row["l"][0] not in LABELS:
            raise ValueError(f"store holds an unsupported node label: {row['l']}")
        label = row["l"][0]  # checked against LABELS above, safe to format
        new = list(dst.execute(f"CREATE (n:{label}) SET n = $p RETURN id(n) AS i", {"p": row["p"]}))
        ids[row["i"]] = new[0]["i"]
    for row in src.execute(
        "MATCH (a)-[r]->(b) RETURN id(a) AS a, id(b) AS b, type(r) AS t, properties(r) AS p ORDER BY a, b, t"
    ):
        if row["t"] not in REL_TYPES:
            raise ValueError(f"store holds an unsupported relationship type: {row['t']}")
        dst.execute(
            f"MATCH (a) WHERE id(a) = $a MATCH (b) WHERE id(b) = $b CREATE (a)-[r:{row['t']}]->(b) SET r = $p",
            {"a": ids[row["a"]], "b": ids[row["b"]], "p": row["p"]},
        )


# Working connections whose graph passed validate_graph when the store was opened. A later ValueError from the
# same checks on one of these is Relate answering differently, not an invalid input (rules_v5.evaluate: REVIEW).
VALIDATED = weakref.WeakSet()


def open_baseline(path):
    """Return (in-memory working connection, info dict) for a stored baseline."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"store not found: {path}")
    digest = sha256(path)
    src = relate.connect(path, read_only=True)
    try:
        meta = list(src.execute(
            "MATCH (b:Baseline) RETURN b.name AS name, b.description AS description, "
            "b.schema_version AS v"))
        if len(meta) != 1:
            raise ValueError(f"{path}: expected one Baseline node, found {len(meta)}")
        if meta[0]["v"] != SCHEMA_VERSION:
            raise ValueError(f"{path}: schema_version {meta[0]['v']}, this ScopeMoat reads {SCHEMA_VERSION}")
        work = relate.connect(":memory:")
        try:
            _copy(src, work)
            # the working copy must hold exactly the stored graph: two independent reads, one per connection
            from scopemoat import reach
            src_rows = reach.graph_rows(src)
            if reach.identity_of(src_rows) != reach.graph_identity(work):
                raise ValueError(f"{path}: the in-memory copy does not match the stored graph")
            # the header read above must agree with the Baseline node in those rows
            base = [dict(r[3]) for r in src_rows if r[1] == "Baseline"]
            if len(base) != 1 or any(base[0].get(k) != meta[0][f] for k, f in
                                     (("name", "name"), ("description", "description"), ("schema_version", "v"))):
                raise ValueError(f"{path}: the Baseline header read does not match the stored graph")
            engine.validate_graph(work)
            VALIDATED.add(work)
        except Exception:
            work.close()
            raise
    finally:
        src.close()
    policy = engine.hop_policy(work)
    if policy != (base[0].get("restricted_hops") or engine.DEFAULT_HOP_POLICY):  # checked against the stored rows
        work.close()
        raise ValueError(f"{path}: the hop policy read does not match the stored graph")
    return work, {"description": meta[0]["description"], "sha256": digest, "policy": policy}


def signature(conn):
    """Order-independent description of the System graph, for drift checks."""
    nodes = sorted(
        tuple(sorted(row["p"].items()))
        for row in conn.execute("MATCH (n:System) RETURN properties(n) AS p"))
    rels = sorted(
        (row["a"], row["t"], row["b"], tuple(sorted(row["p"].items())))
        for row in conn.execute(
            "MATCH (a:System)-[r]->(b:System) RETURN a.name AS a, type(r) AS t, b.name AS b, properties(r) AS p"))
    return nodes, rels


def matches_source(path):
    """True if the store's System graph equals what environment.py would load."""
    work, _ = open_baseline(path)
    ref = relate.connect(":memory:")
    try:
        environment.load(ref)
        return signature(work) == signature(ref)
    finally:
        work.close()
        ref.close()
