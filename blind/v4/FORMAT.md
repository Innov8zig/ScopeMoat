# v4 evidence format and semantics (contract for checks_v4.py)

Status: written Nov 29, 2026 before any v4 code. checks_v4.py tests exactly this contract. Nothing here is in the engine yet.

## Fixture files

Two kinds, both read by `cli.load_baseline` once v4 is in:

1. Brightline overrides (S.json, M.json, B.json): `{"description": ..., "overrides": [...], "flow_facts": [...], "restricted_hops": "in_scope"|"review"}`.
   - An override may be the old triple `[a, b, segmentation]` or a link object (below).
   - `flow_facts` annotates existing flows: `{"source", "target", "data", "mechanism"}`.
2. Whole-graph fixtures (mini_*.json): `{"description": ..., "graph": {"systems": [...], "links": [...], "flows": [...], "secures": [[provider, protected], ...]}}`.
   - System: `{"name", "zone", "stores_pan": bool, "processes_pan": bool}`.

## Link object

```
{"a": "checkout-api", "b": "orders-api",
 "segmentation": "restricted",                 default for traffic started from either end
 "from": {"orders-api": "validated"},          per-initiator override: traffic started by orders-api
 "operation": "token-push",                    what traffic on this link carries; default "any"
 "relay": {"orders-api": {"status": "none"}}}  whether orders-api can forward traffic it receives
                                               on its other links across this link (onward access)
```

- segmentation values: validated (a tested control blocks it), restricted (a tested control limits it), none (open), missing (no evidence).
- relay status: usable, none (verified denial), unknown (default). `ops`: the operations it forwards, default ["any"].

## Semantics

Direction
- Traffic X -> Y over link X--Y uses `from[X]` if present, else `segmentation`.
- A direction is "possible" if it is restricted or none (best case), or restricted, none or missing (worst case). validated is never possible.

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
- A change cannot grant itself segmentation, direction or relay evidence: such claims are treated as missing.
- PASS otherwise.

Reductions (R-E)
- A reduction is a drop in a system's class (CDE -> OTHER, OTHER -> UNRESOLVED or OUT, UNRESOLVED -> OUT). Each is reported as "reduction pending validation"; the accepted classification stays until validated.
- A lost basis with no change of class is reported as "basis removed (class unchanged)", for information. It is not a reduction (frozen C11: removing one of jump-host's two CDE links is no reduction).
- In M the documented direct push (flow_facts, mechanism direct) is a confirmed C2a basis for orders-api, separate from the missing segmentation evidence: orders-api is OTHER in the best case and CDE in the worst. Decommissioning the push and the link drops it to UNRESOLVED: a reduction (frozen C17).
- A change with both expansion and reduction is BLOCK and still lists the reductions.
