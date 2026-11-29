"""ScopeGuard scope engine: decides PCI DSS scope by walking the Relate graph.

Rules map to PCI SSC "Information Supplement: Guidance for PCI DSS Scoping and
Network Segmentation" v1.1 (May 2017), Section 3, pp. 11-12, unless noted.

  R1  CDE: stores, processes or transmits card data, or receives a card data flow  (p. 11)
  R1S CDE: same network segment as a system that handles card data                 (p. 11)
  R2  Other in scope, connected-to: direct open connection to a CDE system         (p. 11)
  R3  Other in scope, security-impacting: provides security services to, supports
      PCI DSS requirements for, or can change the configuration of a CDE system    (p. 11)
  R4  Other in scope, connected-to via another system: reaches the CDE through a
      chain of open links (jump-server case, p. 11; flat networks, p. 6)

Segmentation evidence on each network link is one of:
  validated  a tested control blocks access to the CDE (testing required, p. 8)
  none       the link is open
  missing    no evidence either way

Scope is computed twice: treating missing evidence as validated (best case) and
as none (worst case). A system in scope only in the worst case is REVIEW REQUIRED
(insufficient evidence). The engine never guesses.

Simplifications, stated openly:
  - Systems that receive only tokens are out of scope unless another rule applies.
    The guidance does not address token-only systems directly.
  - Firewalls that provide segmentation (in scope per p. 11) are not modeled.
"""

from dataclasses import dataclass, field

CDE_RULES = ("R1", "R1S")
PASS, BLOCK, REVIEW = "PASS", "BLOCK", "REVIEW REQUIRED"
PASS_TEXT = "no modeled scope expansion"


@dataclass
class Finding:
    system: str
    rule: str
    path: list = field(default_factory=list)  # chain of systems back to the CDE
    segment: str = ""

    @property
    def category(self):
        return "CDE" if self.rule in CDE_RULES else "other in scope"

    def reason(self):
        chain = " -> ".join(self.path)
        return {
            "R1": f"handles card data ({chain})" if self.path else "stores or processes card data",
            "R1S": f"same network segment '{self.segment}' as card data system "
                   f"{self.path[-1] if self.path else ''}",
            "R2": f"open connection to CDE system ({chain})",
            "R3": f"provides security services to CDE system ({chain})",
            "R4": f"reaches CDE through open links ({chain})",
        }[self.rule]


def compute_scope(conn, missing_is_open=False):
    """Return {system: Finding} for every in-scope system.

    missing_is_open=False treats missing evidence as validated (best case);
    True treats it as an open link (worst case).
    """
    open_values = ["none", "missing"] if missing_is_open else ["none"]
    scope = {}

    for row in conn.execute(
        "MATCH (s:System) WHERE s.stores_pan = true OR s.processes_pan = true RETURN s.name AS n"
    ):
        scope[row["n"]] = Finding(row["n"], "R1")
    for row in conn.execute(
        "MATCH (src:System)-[:SENDS {data:'PAN'}]->(s:System) RETURN s.name AS n, src.name AS src"
    ):
        scope.setdefault(row["n"], Finding(row["n"], "R1", [row["src"], row["n"]]))
    for row in conn.execute(
        "MATCH (c:System), (s:System) WHERE c.name IN $cde AND s.zone = c.zone "
        "AND NOT s.name IN $cde RETURN s.name AS n, c.name AS c, s.zone AS z",
        {"cde": sorted(scope)},
    ):
        scope.setdefault(row["n"], Finding(row["n"], "R1S", [row["n"], row["c"]], row["z"]))
    cde = sorted(scope)

    for row in conn.execute(
        "MATCH (c:System)-[r:CONNECTS_TO]-(s:System) "
        "WHERE c.name IN $cde AND NOT s.name IN $cde AND r.segmentation IN $open "
        "RETURN s.name AS n, c.name AS c",
        {"cde": cde, "open": open_values},
    ):
        scope.setdefault(row["n"], Finding(row["n"], "R2", [row["n"], row["c"]]))

    for row in conn.execute(
        "MATCH (s:System)-[:SECURES]->(c:System) "
        "WHERE c.name IN $cde AND NOT s.name IN $cde RETURN s.name AS n, c.name AS c",
        {"cde": cde},
    ):
        scope.setdefault(row["n"], Finding(row["n"], "R3", [row["n"], row["c"]]))

    best = {}
    for row in conn.execute(
        "MATCH p=(c:System)-[:CONNECTS_TO*2..8]-(s:System) "
        "WHERE c.name IN $cde AND NOT s.name IN $cde "
        "AND all(r IN relationships(p) WHERE r.segmentation IN $open) "
        "RETURN s.name AS n, [x IN nodes(p) | x.name] AS path",
        {"cde": cde, "open": open_values},
    ):
        path = list(reversed(row["path"]))
        if row["n"] not in best or len(path) < len(best[row["n"]]) or (
            len(path) == len(best[row["n"]]) and path < best[row["n"]]
        ):
            best[row["n"]] = path
    for name in sorted(best):
        scope.setdefault(name, Finding(name, "R4", best[name]))

    return scope


@dataclass
class Result:
    verdict: str
    summary: str
    entered_scope: dict = field(default_factory=dict)   # new systems now in scope
    moved_to_cde: dict = field(default_factory=dict)    # already in scope, now CDE
    review: dict = field(default_factory=dict)          # in scope only if missing evidence is open
    missing_evidence: list = field(default_factory=list)  # links whose evidence decides the review
    problems: list = field(default_factory=list)        # why the change could not be judged
    removed_flows: list = field(default_factory=list)
    dependencies: dict = field(default_factory=dict)    # remaining links of touched systems
    before: dict = field(default_factory=dict)
    after: dict = field(default_factory=dict)


def _known_systems(conn):
    return {row["n"] for row in conn.execute("MATCH (s:System) RETURN s.name AS n")}


def _apply(conn, op):
    rel, a, b = op["rel"], op["source"], op["target"]
    params = {"a": a, "b": b}
    if op["op"] == "add" and rel == "CONNECTS_TO":
        from scopeguard.environment import seg_value
        params["v"] = seg_value(op.get("segmentation", "none"))
        conn.execute("MATCH (a:System {name:$a}), (b:System {name:$b}) "
                     "CREATE (a)-[:CONNECTS_TO {segmentation:$v}]->(b)", params)
    elif op["op"] == "add" and rel == "SENDS":
        params["d"] = op["data"]
        conn.execute("MATCH (a:System {name:$a}), (b:System {name:$b}) "
                     "CREATE (a)-[:SENDS {data:$d}]->(b)", params)
    elif op["op"] == "remove" and rel == "SENDS":
        params["d"] = op["data"]
        rows = list(conn.execute("MATCH (:System {name:$a})-[r:SENDS {data:$d}]->(:System {name:$b}) "
                                 "RETURN count(r) AS c", params))
        if rows[0]["c"] == 0:
            raise LookupError(f"no {op['data']} flow {a} -> {b} to remove")
        conn.execute("MATCH (:System {name:$a})-[r:SENDS {data:$d}]->(:System {name:$b}) DELETE r", params)
    elif op["op"] == "remove" and rel == "CONNECTS_TO":
        rows = list(conn.execute("MATCH (:System {name:$a})-[r:CONNECTS_TO]-(:System {name:$b}) "
                                 "RETURN count(r) AS c", params))
        if rows[0]["c"] == 0:
            raise LookupError(f"no connection {a} -- {b} to remove")
        conn.execute("MATCH (:System {name:$a})-[r:CONNECTS_TO]-(:System {name:$b}) DELETE r", params)
    else:
        raise ValueError(f"unsupported operation: {op}")


def _dependencies(conn, names):
    deps = {}
    for n in sorted(names):
        rows = conn.execute(
            "MATCH (s:System {name:$n})-[r]-(o:System) "
            "RETURN type(r) AS t, o.name AS o, r.data AS d, r.segmentation AS seg, "
            "startNode(r).name = $n AS outgoing ORDER BY t, o",
            {"n": n},
        )
        lines = []
        for row in rows:
            arrow = "->" if row["outgoing"] else "<-"
            extra = row["d"] if row["t"] == "SENDS" else (row["seg"] or "")
            lines.append(f"{row['t']} {arrow} {row['o']} ({extra})" if extra else f"{row['t']} {arrow} {row['o']}")
        deps[n] = lines
    return deps


def _op_key(op):
    return (op["op"], op["rel"], op["source"], op["target"], op.get("data"))


def evaluate(conn, ops, replaces=None):
    """Judge a proposed change (a list of add/remove operations) without saving it.

    replaces: the ops of an earlier proposal this change supersedes. Additions in
    that proposal that this change drops are reported as removed.
    """
    known = _known_systems(conn)
    problems = []
    for op in ops:
        for end in ("source", "target"):
            if op.get(end) not in known:
                problems.append(f"unknown system '{op.get(end)}' in {op['op']} {op.get('rel')}")
    if problems:
        return Result(REVIEW, "change references systems not in the model", problems=problems)

    before_best = compute_scope(conn)
    before_worst = compute_scope(conn, missing_is_open=True)
    conn.autocommit = False
    try:
        for op in ops:
            try:
                _apply(conn, op)
            except (LookupError, ValueError) as e:
                return Result(REVIEW, "change could not be applied to the model", problems=[str(e)])
        after_best = compute_scope(conn)
        after_worst = compute_scope(conn, missing_is_open=True)
        touched = {op["source"] for op in ops} | {op["target"] for op in ops}
        deps = _dependencies(conn, touched)
    finally:
        conn.rollback()
        conn.autocommit = True

    entered = {k: v for k, v in after_best.items() if k not in before_best}
    moved = {k: v for k, v in after_best.items()
             if k in before_best and v.category == "CDE" and before_best[k].category != "CDE"}
    review = {k: v for k, v in after_worst.items()
              if k not in before_worst and k not in after_best}
    missing = []
    for f in review.values():
        for a, b in zip(f.path, f.path[1:]):
            rows = list(conn.execute(
                "MATCH (x:System {name:$a})-[r:CONNECTS_TO {segmentation:'missing'}]-(y:System {name:$b}) "
                "RETURN count(r) AS c", {"a": a, "b": b}))
            link = f"{a} -- {b}"
            if rows[0]["c"] and link not in missing:
                missing.append(link)
    kept = {_op_key(op) for op in ops}
    removed = [f"{op['rel']} {op['source']} -> {op['target']}"
               + (f" ({op['data']})" if op.get("data") else f" ({op.get('segmentation', 'none')})")
               for op in (replaces or []) if op["op"] == "add" and _op_key(op) not in kept]

    if entered or moved:
        verdict = BLOCK
        summary = f"{len(entered)} system(s) enter scope, {len(moved)} move into the CDE"
    elif review:
        verdict = REVIEW
        summary = f"{len(review)} system(s) enter scope unless missing segmentation evidence is validated"
    else:
        verdict, summary = PASS, PASS_TEXT
    return Result(verdict, summary, entered, moved, review, missing, [], removed,
                  deps if replaces else {}, before_best, after_best)
