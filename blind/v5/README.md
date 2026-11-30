# Prototype v5: one rule for every system

Status (Nov 29, evening): this branch fixes the two false PASS cases ChatGPT reproduced against 00395bb. Not approved, not merged.

What changed after the review
- Operations are labels that narrow along a route. An open link carries "any"; a relay that forwards only "reports" narrows it to reports; a link that carries only "tokens" blocks reports. A change that claims an operation for its new link is not evidence, so that link's operation is treated as unknown (REVIEW, with the fact named).
- The shared relay bit (choice 1 below) is withdrawn. Forwarding is one unknown per ingress-relay-egress step. A fixture can record one forwarding policy for a system (`"forwarding": "common"`); then one fact covers all its steps.
- SAD is account data (C1a): a SAD flow makes both ends CDE, like PAN.
- The route search now finds each system's cheapest route first, then runs a loop-free exhaustive search only where that route fails the test, with sound prunes and a step cap that fails closed.
- Checks: 63 (new: OPS-1, OPS-2, OPS-2c, OPS-3, EGR-1, EGR-2, SAD-1, RD-7c, DIR-7b). Expectations of RA-6, RD-7, REL-3, REL-5 and RD-4 changed with the per-step model; see checks_v5.py. Mutation test: 8 broken copies; 6 fail checks, 2 make the search exceed its limits.
- Frozen comparison: 60/60, 17/17 verdicts, 15/17 fully (heads), 509/510. Membership (every named system against the frozen review lists): 5/5 expected systems named, 75 more named beyond the lists.
- Budget claim, as reviewed (ChatGPT, Nov 29 evening): an unfinished search returns REVIEW, never PASS. The budget is cooperative: it counts from the start of evaluate() and is checked between systems, inside the cheapest-route search every 2,000 steps, and in the exhaustive search every 200 steps. One step that runs long (a single scope computation) can overrun it; ChatGPT measured 109 ms against a 10 ms budget with a deliberately slow call. There is no hard 30 s guarantee.
- Per-change budget (Daniel approved, Nov 29 18:16): 30 s wall clock per change. Phase 1, the cheapest change-using route per system, is polynomial; no route proves a system cannot rise. Phase 2a tries loop-free candidate routes for every unresolved system. Phase 2b, the exhaustive search, runs only while PASS is still possible (no confirmed witness yet). Systems still unresolved when the verdict is already REVIEW or the budget runs out are reported in one fail-closed finding. Results carry `budget` (budget_s, spent_s, deadline_hit with the phase, confirmed, unresolved).
- Budget checks BUD-1 to BUD-4 (67 checks in all); mutation test of the budget code: 6 broken copies, each fails a check. With the budget or the search cap forced to zero, every changed check becomes REVIEW, none PASS.
- 150 systems, 8 random changes: slowest 21.8 s, none reached the budget; every REVIEW has a confirmed witness. `deadline_test.py` cuts the budget to 40% of a full run so the deadline fires mid-run and asserts the result fails closed.

The text below describes the version at 00395bb.

Prototype only. The engine in scopeguard/ is unchanged. Run:

    .\.venv\Scripts\python.exe blind\v5\run_v5.py

## The rule (Daniel, Nov 29, 10:48)

Return REVIEW if there is a plausible resolution of the relevant evidence under which the proposed change raises a system's scope category compared with the baseline under that same resolution. Verified denials and operation constraints apply in both states. If the known facts already establish expansion, return BLOCK. Endpoint status decides only where a finding appears in the report, not whether it is caught. Flows follow decision D: a recorded A -> B transfer never creates B -> A by itself.

## How v5 applies it

1. Unknowns are facts: a direction with missing segmentation evidence, whether a system forwards traffic onward, and whether a system can affect the security services a provider gives the CDE (C2c, C2d).
2. For every system below OTHER, v5 searches the routes that use the change and records the facts each route needs. A route is a witness when, with exactly those facts resolved, the system's class after the change is above its class before.
3. One backward search from every possible CDE end covers all systems at once. Routes with fewer facts are tried first (budgets 0, 1, 2, 3, 4, 6, 8, 12 facts; up to 40 hops).
4. Three prunes keep it fast, and each is sound for the question asked. A route needing a superset of another route's facts at the same point is skipped. A candidate is dropped when the baseline already reaches the CDE under its facts, because resolving more facts only widens the baseline too. For a change on one pair of systems, a route is not extended past a system the baseline already forwards to the CDE under the route's facts.
5. The search never passes a system it did not finish. If it hits the step limit (200,000), or the largest budget or the hop limit still cut a route off, every undecided system that can reach the change is reported as unresolved (fail-closed REVIEW).
6. A relay record that disappears counts as a change. Removing a link inside a flat zone can delete a verified "does not forward" record, and the zone's implicit link then brings that relay back as unknown.
7. A new conflict (a documented direct transfer against a verified denial of the same direction) returns REVIEW with the conflict named.

## Three choices that need approval

1. An unrecorded relay is one fact per system: "does X forward traffic onward at all". A relay record with status unknown stays a fact about that one pair. Reason: per-destination facts let a new link at an in-scope system create a new unknown even when that system already forwards elsewhere. Measured with per-destination facts: 47/50 checks (RA-6 becomes a false REVIEW; REL-5 and RD-4 fail) and C16 reports 8 findings, 7 of them fail-closed.
2. RD-2 changed from PASS to REVIEW. Adding active-directory -- orders-api gives orders-api its first outbound route to the CDE (orders-api -> active-directory -> jump-host). Under the resolution "orders-api and active-directory forward traffic", 13 systems that reach orders-api go from OUT to OTHER only because of this change. Under the endpoint rule both ends were already in scope, so it passed. Under the uniform rule it is caught, as one finding at orders-api.
3. Report grouping: one finding per change endpoint the routes run through. The head is the rising system closest to the change; the finding names the others. Full routes and facts for every system are in review_detail. The frozen scorer reads only the heads.

## Results (clean copy of the repo, Nov 29)

| Measure | v5 |
|---|---|
| v5 checks | 54/54 |
| Brute-force oracle, 1,500 random graphs after the fix, every resolution tried | 0 disagreements after one fix (below) |
| Broken copies of v5 (mutation test) | 5 of 5 fail at least one check |
| Frozen Part A | 60/60 |
| Frozen Part B verdicts | 17/17 |
| Frozen Part B, every field (heads only) | 17/17 |
| Frozen after-state classes | 509/510 |
| Same, B from the committed store | identical |
| Findings per REVIEW case (C02, C04, C09, C13, C16) | 1 each, covering 13, 13, 13, 13 and 6 systems |
| 150 systems, 40 random changes (links of each kind, token flows) | 31 REVIEW, 3 BLOCK, 6 PASS; max 5.8 s, mean 1.6 s; at most 2 findings; 0 fail-closed |
| Official scorer, engine unchanged | 32/60, 14/17, 289/510 (unchanged) |
| Acceptance | 71/71 |
| T3 harness | 18/18 |

The 17/17 full-field match is a comparison, not a target. It counts heads only. The systems grouped under each head are not scored.

## Brute-force oracle (blind/v5/oracle.py)

The oracle applies the rule literally. On small random graphs (up to 9 systems and 14 unknowns) it tries every combination of unknowns. A system is flagged if any combination makes its class higher after the change than before; the verdict is BLOCK if the empty combination already does. Two generators: plain random graphs, and harder shapes (relay chains, flat zones, recorded relays, security providers, two-operation changes).

- It found one fail-open in v5: removing a link inside a flat zone deleted a verified relay denial, and v5 did not count a deleted relay record as a change. Fixed (item 6 above).
- After the fix: 0 verdict and 0 flagged-system disagreements over 1,500 cases (1,100 plain, 400 harder).
- Mutation test: five deliberately broken copies (the relay fix reverted, the superset prune reversed, the one-pair prune adding the wrong forwarding fact, the one-pair prune applied to multi-pair changes, small budgets with the cutoff report removed). The random oracle caught four. The fifth needed a hand-built case (MULTI-1). Each oracle counterexample is now a fixed check (ORC-*), so all five fail the checks every run.
- Limit: the oracle shares v5's scope_of semantics. It proves the search, the prunes and change detection match the rule, not that the scoping semantics are right.

## New release assertions

- BYS-1 and BYS-2: the bystander case and its negative control.
- BYS-T: the bystander table with I1 and I2 made definite. A change cannot carry relay evidence, so Y's forwarding over the new link stays unknown. Rows: OTHER to OTHER, PASS; OUT to UNRESOLVED, BLOCK (Y itself enters through I2); OUT to OUT, PASS. An earlier version of this check passed for the wrong reason (it never looked at Z after the change).
- ORC-oracle_flat_relay, ORC-oracle_dominance, ORC-oracle_relay_extra: oracle counterexamples.
- MULTI-1: a two-pair change where x reaches the CDE only through both new links.
- FLOW-1 and FLOW-2: the same A -> B push without and with an independently recorded connection.
- REL-6 and REL-7: the two reproduced false PASS cases.
- Plus DIR, RA, RB-1, RD and RE items from the v4 review, and STORE-1 (store round-trip).

## Known limits

- The superset prune compares routes at the same point without tracking which systems each route already passed through. The oracle found no case where this matters in 1,500 graphs; that is evidence, not proof, and graphs larger than 9 systems are untested by the oracle.
- The one-pair prune is off for changes that touch more than one pair (replacements, multi-op changes). Those use the full search and stay inside the same limits.
- 31 of 40 random changes on the 150-system graph return REVIEW. That is the uniform rule on a graph where 105 of 150 systems are in scope in the worst case. Whether that rate is acceptable is a product question, not a defect.
- Held-out cases have not been run. They are frozen until v5 is approved.
