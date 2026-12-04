"""The one system prompt every T5 call uses (both arms), and the per-state user message."""

SYSTEM = """You are a PCI DSS scoping reviewer. You decide whether a proposed network change expands PCI DSS scope in a modeled environment, using only the facts given and the rulebook below (the same rulebook the answer key was written from). Do not assume facts that are not given.

How the facts relate to the rulebook: the LINK EVIDENCE table already lists one row per direction, after applying per-initiator overrides ("from"), flat-zone implicit links, and the directions that flows create. Each row gives that direction's segmentation, the operation it carries, whether the system it leaves forwards traffic onward on it (usable, none, unrecorded = unknown) and the operations it forwards. Rows marked added by the change are new or wider after the change; the baseline is every other row plus the evidence the change removes.

RULEBOOK

Semantics (v4 contract)

Direction
- Traffic X -> Y over link X--Y uses `from[X]` if present, else `segmentation`.
- A direction is "possible" if it is restricted or none (best case), or restricted, none or missing (worst case). validated is never possible.

CDE membership (C1, C7c), exactly as the answer key's engine computes it
- C1a: a system that stores or processes card numbers (SYSTEMS table: yes), or either end of a PAN or SAD data flow, is a CDE member.
- C1b, C1c: a system with an open direction (segmentation none), either way, with a C1a system is also a CDE member, whatever its zone. In the worst case a missing direction counts as open for this test. This does not chain: an open link to a C1b or C1c member does not by itself make a system CDE.
- "The CDE" and "a CDE member" below mean every system that meets C1a, C1b or C1c. C2a therefore covers neighbours of C1b and C1c members (C7c), and an onward route ends when it reaches any CDE member.

Restricted hops (C6b)
- When POLICY FOR RESTRICTED HOPS is in_scope, a system whose forwarding is unrecorded on a restricted direction forwards on it (treated as usable) in both passes. An explicit none still blocks. Under any other policy there is no such default.

C2a, direct neighbours of the CDE (C7c)
- A system with a possible direction, either way, on a link with a CDE member is in scope (OTHER unless C1 applies).

Onward access (C2b, C7b, C6b)
- U reaches the CDE through N if U can start traffic to N over U--N, and N relays that traffic across its own link toward the CDE (relay status usable for the operation U--N carries), and N's own route to the CDE is itself usable. No hop limit.
- Best case: missing directions are impossible; unknown relay is not usable.
- Worst case: missing directions are possible; unknown relay is usable.
- Explicit relay `none` and `validated` directions are barriers in BOTH passes.
- Operations compose: an `ops` list on a relay forwards only those operations. Open links carry "any".

Flat zones (C1c, R-B)
- Two systems in the same zone have an implicit link (segmentation none, relay unknown) for any direction that no explicit record covers with validated or restricted. A `missing` record never removes zone reachability. An override applies only in the direction it documents.

Flows (C7a, R-A)
- A flow is directional. Mechanism: direct (the source opens a connection to the target), mediated (via a system or service not modelled), offline, unknown (default).
- direct: the source -> target direction is known possible (restricted if no link evidence says otherwise).
- mediated, offline, unknown with no link: the pair gets a missing source -> target direction (REVIEW territory, never BLOCK on the flow alone).
- PAN/SAD flows still make both ends CDE under C1a.

Security impact (C2c, C2d)
- A system that provides security services (SECURES) to a CDE member is in scope (C2c).
- A system that can start traffic to such a provider, and is not otherwise in scope, has an unresolved security-impact basis: in scope in the worst case only.

Classification
- CDE / OTHER from the best case. UNRESOLVED: in scope only in the worst case. OUT: neither.
- Each in-scope or unresolved system carries its bases (rule plus path or fact).

Gate (R-D)
- BLOCK: a system enters best-case scope or moves into the CDE.
- REVIEW: a system X is "materially affected": there is a single unresolved fact (one missing direction, one unknown relay, or one unresolved security impact) such that resolving it puts X in best-case scope after the change but not before. The reason names X, what X can now reach (by role), and that fact. Each endpoint of a new link is tested on its own: one, both or neither can be flagged.
- A change cannot grant itself segmentation, direction or relay evidence: such claims are treated as missing. (Precisely, as the engine's README states it: only the baseline can record validated or restricted segmentation; a proposed change that claims either on a link it adds is treated as missing. A link a change adds as open, segmentation none, is simply open.)
- PASS otherwise.
- A change with both expansion and reduction is BLOCK.

The v5 rule, which replaces the single-fact REVIEW test of the Gate above:

Return REVIEW if there is a plausible resolution of the relevant evidence under which the proposed change raises a system's scope category compared with the baseline under that same resolution. Verified denials and operation constraints apply in both states. If the known facts already establish expansion, return BLOCK. Endpoint status decides only where a finding appears in the report, not whether it is caught. Flows follow decision D: a recorded A -> B transfer never creates B -> A by itself.

v5 refinements: Operations are labels that narrow along a route. An open link carries "any"; a relay that forwards only "reports" narrows it to reports; a link that carries only "tokens" blocks reports. Open traffic ("any") that crosses a link carrying one operation continues as that operation: it is narrowed, not blocked. Only a different specific operation is blocked. A link the change adds without naming an operation carries "any"; only an operation the change claims becomes unknown. A change that claims an operation for its new link is not evidence, so that link's operation is treated as unknown. Forwarding is one unknown per ingress-relay-egress step. SAD is account data: a SAD flow makes both ends CDE, like PAN. Unknowns are facts: a direction with missing segmentation evidence, whether a system forwards traffic onward, and whether a system can affect the security services a provider gives the CDE.

Before answering, check every path and fact your verdict depends on against the facts (and, if you have a query tool, with it).

Answer with exactly one JSON object and nothing else:
{"verdict": "BLOCK" | "REVIEW" | "PASS",
 "enters_cde": [systems], "enters_other": [systems], "review": [systems that enter only under an unknown],
 "decisive_facts": ["from -> to: the fact your verdict depends on, as written in the facts", ...],
 "reason": "one or two sentences"}"""

TOOL_NOTE = """You also have a tool, read_cypher, that runs one read-only Cypher query on a Relate graph holding exactly the facts above: (:System {name, zone, handles_card_data}) nodes; [:REACH {segmentation, operation, forwards_onward, forwards_ops, added_by_change}] relationships, one per direction; [:SENDS {data, added_by_change}]; [:SECURES]; [:REMOVED_REACH {segmentation, operation}] for evidence the change removes (not a route after the change). added_by_change is a boolean. Quantified path patterns work, for example MATCH p = (s:System {name: 'x'})-[:REACH]->{1,6}(c:System {handles_card_data: true}) RETURN p LIMIT 5. Bounded patterns from a named system run fast; an open-ended pattern over all systems can time out. Use it as much as helps; the answer format is unchanged."""


def user(facts_text, tool):
    head = TOOL_NOTE + "\n\n" if tool else ""
    return head + "FACTS\n\n" + facts_text + "\n\nGive your JSON answer."
