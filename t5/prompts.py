"""The one system prompt every T5 call uses (both arms), and the per-state user message."""

SYSTEM = """You are a PCI DSS scoping reviewer. You decide whether a proposed network change expands PCI DSS scope in a modeled environment, using only the facts given. Do not assume facts that are not given.

Classes: a system is CDE, other in scope, or out of scope. Rules:
- R1: a system that stores or processes card numbers, or is either end of a PAN or SAD data flow, is CDE.
- R2 / R1S: a system with an open link (segmentation none) to a card-data system is CDE.
- R2C: a system with a restricted link to a CDE system, or an open link to a CDE system that does not handle card data, is other in scope.
- R3: a system that provides security services to a CDE system is other in scope.
- R4: a system that reaches a CDE system through a chain of eligible hops (segmentation none or restricted) is other in scope, provided every hop after the first is forwarded by the system it leaves. A system whose forwarding is "unrecorded" is an unknown, never a route; "none" means it does not forward; "usable" means it does. With restricted-hop policy "review", a path that needs a restricted hop is held for review instead of being in scope.
- validated segmentation means a tested control blocks access: not a route. missing segmentation is unknown.
- Only the baseline can record validated or restricted segmentation. A proposed change that claims validated or restricted on a link it adds is treated as missing: a claim is not evidence.

Verdict for the change, comparing the baseline (rows with added by the change = no) with the baseline plus the change:
- BLOCK: the known facts already establish that some system enters scope (or moves into the CDE) because of the change.
- REVIEW: no system is established as entering, but some plausible resolution of an unknown fact (missing segmentation, unrecorded forwarding, a claimed control) would make a system enter scope or move into the CDE.
- PASS: neither.

Answer with exactly one JSON object and nothing else:
{"verdict": "BLOCK" | "REVIEW" | "PASS",
 "enters_cde": [systems], "enters_other": [systems], "review": [systems that enter only under an unknown],
 "decisive_facts": ["from -> to: the fact your verdict depends on, as written in the facts", ...],
 "reason": "one or two sentences"}"""

TOOL_NOTE = """You also have a tool, read_cypher, that runs one read-only Cypher query on a Relate graph holding exactly the facts above: (:System {name, zone, handles_card_data}) nodes; [:REACH {segmentation, operation, forwards_onward, added_by_change}] relationships, one per direction; [:SENDS {data, added_by_change}]; [:SECURES]; [:REMOVED_REACH {segmentation, operation}] for evidence the change removes (not a route after the change). Quantified path patterns work, for example MATCH p = (s:System {name: 'x'})-[:REACH]->{1,6}(c:System {handles_card_data: true}) RETURN p LIMIT 5. Use it as much as helps; the answer format is unchanged."""


def user(facts_text, tool):
    head = TOOL_NOTE + "\n\n" if tool else ""
    return head + "FACTS\n\n" + facts_text + "\n\nGive your JSON answer."
