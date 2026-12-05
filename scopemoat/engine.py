"""ScopeMoat scope engine: decides modeled PCI DSS scope by walking the Relate graph.

Rules map to PCI SSC "Information Supplement: Guidance for PCI DSS Scoping and
Network Segmentation" v1.1 (May 2017), Section 3, pp. 11-12, and the PCI DSS
v4.0.1 glossary definition of the CDE, unless noted.

  R1  CDE: stores, processes or transmits card data (PAN flags, or either end
      of a PAN data flow)                                                      (p. 11)
  R1S CDE: same network segment as a system that handles card data             (p. 11)
  R2  CDE: unrestricted connectivity (an open link) to a system that handles
      card data                                         (PCI DSS v4.0.1 glossary, CDE)
  R2C Other in scope, connected-to: a restricted link to a CDE system, or an
      open link to a CDE system that does not itself handle card data          (p. 11)
  R3  Other in scope, security-impacting: provides security services to,
      supports PCI DSS requirements for, or can change the configuration of a
      CDE system (direct SECURES relationship)                                (p. 11)
  R4  Other in scope, connected-to via another system: reaches the CDE through
      a chain of open links, any length (jump-server case, p. 11; flat
      networks, p. 6)
  R4R Other in scope, connected-to through restricted access: reaches, over
      open links, a system whose own CDE access is restricted (the jump-server
      case: access via other systems, p. 11). Governed by the baseline's
      restricted_hops policy: 'in_scope' (default, PCI's "everything is in
      scope until verified otherwise", p. 4) or 'review' (REVIEW REQUIRED).

Segmentation evidence on each network link is one of:
  validated   a tested control blocks access to the CDE (testing required, p. 8)
  restricted  a tested control limits access (for example to specific ports)
  none        the link is open (unrestricted connectivity)
  missing     no evidence either way

Only the baseline graph can record validated or restricted segmentation. A
proposed change that claims either on a new link is treated as missing: a
claim in a change is not evidence.

Scope is computed twice: treating missing evidence as validated (best case) and
as open (worst case). A system in scope only in the worst case is REVIEW
REQUIRED (insufficient evidence). Unknown segmentation or data values are an
error, never a default. The engine never guesses.

Simplifications, stated openly (see README, "Limitations"):
  - Systems that receive only tokens are out of scope unless another rule applies.
  - Firewalls that provide segmentation (in scope per p. 11) are not modeled.
  - R3 covers direct SECURES relationships only, not chains of dependencies.
  - R4 assumes an open link gives access through the intermediate system.
  - Link direction is not modeled: a CDE-initiated push and an inbound
    connection are both connectivity.
  - Sensitive authentication data is not a separate data class.
"""

from dataclasses import dataclass, field

SEGMENTATION = ("validated", "restricted", "none", "missing")
DATA_CLASSES = ("PAN", "TOKEN", "OTHER")
CLAIMS = ("validated", "restricted")  # segmentation a change cannot grant itself
CDE_RULES = ("R1", "R1S", "R2")
HOP_POLICIES = ("in_scope", "review")
DEFAULT_HOP_POLICY = "in_scope"
PASS, BLOCK, REVIEW = "PASS", "BLOCK", "REVIEW REQUIRED"
PASS_TEXT = "no modeled scope expansion"
COVERAGE = ("Coverage: judged only on the systems, links, data flows and security services "
            "modeled in this graph. A scoping aid, not a QSA assessment.")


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
            "R2": f"unrestricted connectivity to card data system ({chain})",
            "R2C": f"connected to CDE system ({chain})",
            "R3": f"provides security services to CDE system ({chain})",
            "R4": f"reaches CDE through open links ({chain})",
            "R4R": f"reaches CDE through a system with restricted CDE access ({chain})",
        }[self.rule]


def validate_graph(conn):
    """Raise ValueError if any value the rules depend on is missing or unknown."""
    problems = []
    names = [r["n"] for r in conn.execute("MATCH (s:System) RETURN s.name AS n")]
    if any(not isinstance(n, str) or not n for n in names):
        problems.append("a System has no name")
    if len(set(names)) != len(names):
        problems.append("System names are not unique")
    for row in conn.execute(
        "MATCH (s:System) WHERE NOT coalesce(s.zone IS :: STRING NOT NULL AND s.zone <> '' "
        "AND s.zone = trim(s.zone), false) RETURN s.name AS n ORDER BY n"
    ):
        problems.append(f"System '{row['n']}' has no usable zone (missing, blank or padded with spaces; "
                        "R1S compares zones to find systems on the same segment)")
    for row in conn.execute(
        "MATCH (s:System) WHERE NOT coalesce(s.stores_pan IN [true, false], false) "
        "OR NOT coalesce(s.processes_pan IN [true, false], false) RETURN s.name AS n ORDER BY n"
    ):
        problems.append(f"System '{row['n']}' lacks true/false stores_pan or processes_pan")
    for row in conn.execute(
        "MATCH (a)-[r:CONNECTS_TO]-(b) WHERE NOT r.segmentation IN $ok OR r.segmentation IS NULL "
        "RETURN DISTINCT a.name AS a, b.name AS b, r.segmentation AS s ORDER BY a, b",
        {"ok": list(SEGMENTATION)},
    ):
        problems.append(f"unknown segmentation {row['s']!r} on {row['a']} -- {row['b']}")
    for row in conn.execute(
        "MATCH (a)-[r:SENDS]->(b) WHERE NOT r.data IN $ok OR r.data IS NULL "
        "RETURN a.name AS a, b.name AS b, r.data AS d ORDER BY a, b",
        {"ok": list(DATA_CLASSES)},
    ):
        problems.append(f"unknown data classification {row['d']!r} on {row['a']} -> {row['b']}")
    for row in conn.execute(
        "MATCH (a)-[r]->(b) WHERE NOT (a:System AND b:System) RETURN type(r) AS t LIMIT 1"
    ):
        problems.append(f"{row['t']} relationship with a non-System endpoint")
    for row in conn.execute(
        "MATCH (b:Baseline) WHERE NOT coalesce(b.restricted_hops IN $ok, false) RETURN b.restricted_hops AS p",
        {"ok": list(HOP_POLICIES)},
    ):
        problems.append(f"unknown restricted_hops policy {row['p']!r} (expected {', '.join(HOP_POLICIES)})")
    if problems:
        raise ValueError("graph failed validation: " + "; ".join(problems))


def hop_policy(conn):
    """The baseline's restricted_hops policy (JSON fixtures have no Baseline node: default)."""
    rows = list(conn.execute("MATCH (b:Baseline) RETURN b.restricted_hops AS p"))
    return rows[0]["p"] if rows and rows[0]["p"] else DEFAULT_HOP_POLICY


def compute_scope(conn, missing_is_open=False):
    """Return {system: Finding} for every in-scope system.

    missing_is_open=False treats missing evidence as validated (best case);
    True treats it as an open link (worst case).
    """
    open_values = ["none", "missing"] if missing_is_open else ["none"]
    any_link = open_values + ["restricted"]
    scope = {}

    for row in conn.execute(
        "MATCH (s:System) WHERE s.stores_pan = true OR s.processes_pan = true RETURN s.name AS n ORDER BY n"
    ):
        scope[row["n"]] = Finding(row["n"], "R1")
    for row in conn.execute(
        "MATCH (a:System)-[:SENDS {data:'PAN'}]->(b:System) RETURN a.name AS a, b.name AS b ORDER BY a, b"
    ):
        scope.setdefault(row["b"], Finding(row["b"], "R1", [row["a"], row["b"]]))
        scope.setdefault(row["a"], Finding(row["a"], "R1", [row["a"], row["b"]]))
    chd = sorted(scope)

    for row in conn.execute(
        "MATCH (c:System), (s:System) WHERE c.name IN $chd AND s.zone = c.zone "
        "AND NOT s.name IN $chd RETURN s.name AS n, c.name AS c, s.zone AS z ORDER BY n, c",
        {"chd": chd},
    ):
        scope.setdefault(row["n"], Finding(row["n"], "R1S", [row["n"], row["c"]], row["z"]))
    for row in conn.execute(
        "MATCH (c:System)-[r:CONNECTS_TO]-(s:System) "
        "WHERE c.name IN $chd AND NOT s.name IN $chd AND r.segmentation IN $open "
        "RETURN s.name AS n, c.name AS c ORDER BY n, c",
        {"chd": chd, "open": open_values},
    ):
        scope.setdefault(row["n"], Finding(row["n"], "R2", [row["n"], row["c"]]))
    cde = sorted(scope)
    via_restricted = set()

    for row in conn.execute(
        "MATCH (c:System)-[r:CONNECTS_TO]-(s:System) "
        "WHERE c.name IN $cde AND NOT s.name IN $cde AND r.segmentation IN $link "
        "RETURN s.name AS n, c.name AS c, r.segmentation IN $open AS opened ORDER BY n, opened DESC, c",
        {"cde": cde, "link": any_link, "open": open_values},
    ):
        if row["n"] not in scope:
            scope[row["n"]] = Finding(row["n"], "R2C", [row["n"], row["c"]])
            if not row["opened"]:
                via_restricted.add(row["n"])

    for row in conn.execute(
        "MATCH (s:System)-[:SECURES]->(c:System) "
        "WHERE c.name IN $cde AND NOT s.name IN $cde RETURN s.name AS n, c.name AS c ORDER BY n, c",
        {"cde": cde},
    ):
        scope.setdefault(row["n"], Finding(row["n"], "R3", [row["n"], row["c"]]))

    # R4: breadth-first search from the CDE over open links, no hop limit.
    # Relate 1.4.0's shortest-path patterns enumerate tied paths and exhaust
    # memory on the 150-system environment, so Cypher returns the open links
    # and the walk runs here. Sorted sources and neighbors keep it deterministic.
    adj = {}
    for row in conn.execute(
        "MATCH (a:System)-[r:CONNECTS_TO]->(b:System) WHERE r.segmentation IN $open "
        "RETURN a.name AS a, b.name AS b", {"open": open_values},
    ):
        adj.setdefault(row["a"], set()).add(row["b"])
        adj.setdefault(row["b"], set()).add(row["a"])
    parent = {c: None for c in cde}
    frontier = sorted(cde)
    restricted_seeds = []
    if hop_policy(conn) == "in_scope" or missing_is_open:
        restricted_seeds = sorted(via_restricted)
        for k in restricted_seeds:
            parent[k] = scope[k].path[-1]
        frontier = sorted(set(frontier) | set(restricted_seeds))
    while frontier:
        nxt = []
        for node in frontier:
            for nb in sorted(adj.get(node, ())):
                if nb not in parent:
                    parent[nb] = node
                    nxt.append(nb)
        frontier = nxt
    for name in sorted(parent):
        if name in scope or parent[name] is None:
            continue
        path, node = [], name
        while node is not None:
            path.append(node)
            node = parent[node]
        rule = "R4R" if any(n in restricted_seeds for n in path) else "R4"
        scope[name] = Finding(name, rule, path)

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
    notes: list = field(default_factory=list)           # how the change was interpreted


def _known_systems(conn):
    return {row["n"] for row in conn.execute("MATCH (s:System) RETURN s.name AS n")}


def _apply(conn, op):
    rel, a, b = op["rel"], op["source"], op["target"]
    params = {"a": a, "b": b}
    if op["op"] == "add" and rel == "CONNECTS_TO":
        params["v"], params["o"] = op["segmentation"], op.get("origin")
        conn.execute("MATCH (a:System {name:$a}), (b:System {name:$b}) "
                     "CREATE (a)-[r:CONNECTS_TO {segmentation:$v}]->(b) SET r.origin = $o", params)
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
        where = " WHERE r.origin = $o" if op.get("origin") else ""
        params["o"] = op.get("origin")
        rows = list(conn.execute("MATCH (:System {name:$a})-[r:CONNECTS_TO]-(:System {name:$b})" + where +
                                 " RETURN count(r) AS c", params))
        if rows[0]["c"] == 0:
            raise LookupError(f"no connection {a} -- {b} to remove")
        conn.execute("MATCH (:System {name:$a})-[r:CONNECTS_TO]-(:System {name:$b})" + where + " DELETE r", params)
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


def _evidence_links(finding, scope):
    """Links on the finding's path and on the paths that put each anchor in scope,
    back to a system that handles card data (so the decisive evidence is named)."""
    links, seen, todo = [], set(), [finding]
    while todo:
        f = todo.pop()
        if f.system in seen:
            continue
        seen.add(f.system)
        links.extend(zip(f.path, f.path[1:]))
        anchor = f.path[-1] if f.path else None
        if anchor and anchor in scope and anchor != f.system:
            todo.append(scope[anchor])
    return links


def _op_key(op):
    return (op["op"], op["rel"], op["source"], op["target"], op.get("data"))


def _normalize(ops):
    """Validate a change's operations. Return (normalized ops, problems, notes)."""
    out, problems, notes = [], [], []
    for op in ops:
        op = dict(op)
        kind, rel = op.get("op"), op.get("rel")
        if kind not in ("add", "remove") or rel not in ("CONNECTS_TO", "SENDS"):
            problems.append(f"unsupported operation: {kind} {rel}")
            continue
        if rel == "SENDS" and op.get("data") not in DATA_CLASSES:
            problems.append(f"unknown data classification {op.get('data')!r} in {kind} SENDS "
                            f"{op.get('source')} -> {op.get('target')}; expected one of {', '.join(DATA_CLASSES)}")
            continue
        if kind == "add" and rel == "CONNECTS_TO":
            seg = op.get("segmentation", "none")
            if seg not in SEGMENTATION:
                problems.append(f"unknown segmentation {seg!r} on new link {op.get('source')} -- {op.get('target')}")
                continue
            if seg in CLAIMS:
                notes.append(f"the change claims '{seg}' segmentation on new link {op['source']} -- {op['target']}; "
                             "a claim is not evidence, so it is treated as missing")
                seg = "missing"
            op["segmentation"] = seg
        out.append(op)
    return out, problems, notes


def evaluate(conn, ops, replaces=None):
    """Judge a proposed change (a list of add/remove operations) without saving it.

    replaces: the ops of an earlier proposal this change supersedes. Additions in
    that proposal that this change drops are reported as removed.
    """
    validate_graph(conn)
    ops, problems, notes = _normalize(ops)
    known = _known_systems(conn)
    for op in ops:
        for end in ("source", "target"):
            if op.get(end) not in known:
                problems.append(f"unknown system '{op.get(end)}' in {op['op']} {op.get('rel')}")
    if problems:
        return Result(REVIEW, "change could not be judged against the model", problems=problems, notes=notes)

    before_best = compute_scope(conn)
    before_worst = compute_scope(conn, missing_is_open=True)
    conn.autocommit = False
    try:
        for op in ops:
            try:
                _apply(conn, op)
            except (LookupError, ValueError) as e:
                return Result(REVIEW, "change could not be applied to the model", problems=[str(e)], notes=notes)
        after_best = compute_scope(conn)
        after_worst = compute_scope(conn, missing_is_open=True)
        touched = {op["source"] for op in ops} | {op["target"] for op in ops}
        deps = _dependencies(conn, touched)
        def cde(scope, k):
            return k in scope and scope[k].category == "CDE"
        review = {k: v for k, v in after_worst.items()
                  if (k not in before_worst and k not in after_best)
                  or (cde(after_worst, k) and not cde(before_worst, k) and not cde(after_best, k))}
        missing = []
        for f in review.values():
            for a, b in _evidence_links(f, after_worst):
                rows = list(conn.execute(
                    "MATCH (x:System {name:$a})-[r:CONNECTS_TO]-(y:System {name:$b}) "
                    "WHERE r.segmentation IN ['missing', 'restricted'] RETURN r.segmentation AS s", {"a": a, "b": b}))
                for r in rows:
                    link = f"{a} -- {b}" + (" (restricted: whether access through it reaches the CDE is not modeled)"
                                            if r["s"] == "restricted" else "")
                    if link not in missing:
                        missing.append(link)
    finally:
        conn.rollback()
        conn.autocommit = True

    entered = {k: v for k, v in after_best.items() if k not in before_best}
    moved = {k: v for k, v in after_best.items()
             if k in before_best and v.category == "CDE" and before_best[k].category != "CDE"}
    kept = {_op_key(op) for op in ops}
    removed = [f"{op['rel']} {op['source']} -> {op['target']}"
               + (f" ({op['data']})" if op.get("data") else f" ({op.get('segmentation', 'none')})")
               for op in (replaces or []) if op["op"] == "add" and _op_key(op) not in kept]

    if entered or moved:
        verdict = BLOCK
        direct = sorted(k for k, v in entered.items() if v.category == "CDE")
        summary = (f"{len(entered)} system(s) enter scope"
                   + (f" ({len(direct)} directly into the CDE: {', '.join(direct)})" if direct else "")
                   + ("" if direct and not moved else f", {len(moved)} move into the CDE"))
    elif review:
        verdict = REVIEW
        summary = (f"{len(review)} system(s) enter scope or the CDE unless the evidence below is resolved")
    else:
        verdict, summary = PASS, PASS_TEXT
    return Result(verdict, summary, entered, moved, review, missing, [], removed,
                  deps if replaces else {}, before_best, after_best, notes)


# The engine's rules are the v5 rules (scopemoat/rules_v5.py, ported Nov 29, 2026 after the blind review and
# the held-out score). Installing them rebinds compute_scope and evaluate in this module, so every caller
# (the CLI, the commit gate, the T3 harness) uses them. The functions above are the pre-v5 rules, kept only
# as the reference the blind review's before-fix score (56b3669) was taken on; nothing calls them after this.
RULES = "v5"
from scopemoat import rules_v5 as _rules  # noqa: E402

if hasattr(_rules, "install"):  # else rules_v5 is the module being imported first; it installs itself at its end
    _rules.install()

