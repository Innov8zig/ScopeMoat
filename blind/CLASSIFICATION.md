# Blind review: classification of disagreements (DRAFT 2, NOT APPROVED)

Status after ChatGPT review (Nov 29, 09:30): engine changes are on hold until the record is repaired and the unchanged engine is rerun on Daniel's PC.
- Record: Part B was blank in ac7fa38; restored from the 09:19 paste (README, Record correction). Official before-fix numbers come only from Daniel's rerun.
- Withdrawn: D4's one-hop limit. C7b has no hop limit; it requires usable onward access, over any number of intermediaries. Replacement under test: onward access recorded as link evidence (below).
- Withdrawn: D5's "endpoint farther from the CDE" choice. Use the actual direction and role of each endpoint.
- Corrected: C16 was not a fail-open. The committed engine returned REVIEW, matching. Only C02 and C09 are fail-open against the frozen answers; C14 is a false BLOCK.
- All prototype numbers below are unverified until inputs and outputs are reproduced on Daniel's PC.

Prepared Nov 29, 2026 by Claude. Nothing is fixed in the repo until Daniel approves each line.
Baseline result (engine at 4251c90, expectations frozen at 914bc6a and ac7fa38): Part A 32/60, Part B verdicts 14/17, after-state 289/510.

Candidate fixes were prototyped outside the repo and the same scorer was rerun against the same frozen expectations. Prototype numbers show impact only; they are not results.

| Variant | Part A | Part B verdicts | After-state |
|---|---|---|---|
| Engine as committed | 32/60 | 14/17 | 289/510 |
| D1 + D2 + D4 | 59/60 | 15/17 | 502/510 |
| D1 + D2 + D4 + D5 + D6 | 59/60 | 17/17 | 502/510 |
| v2: R-A..R-E, S relabeled restricted with onward 'none' | 60/60 | 17/17 | 510/510 |

v2 still uses the withdrawn distance rule for R-D (D5), so v2 is not approvable as is.

## D1. Flat zones are not modeled for reachability. Class: ENGINE BUG

- Evidence: README model facts and CRITERIA C1c say each zone is one flat, unsegmented network. The engine uses zones only for R1S (same segment as a card data handler); a system on the same zone as a non-handling CDE or in-scope system gets no connectivity from it. Drives log-aggregator and backup-server (S), the app-zone peers in C12, and the C14 BLOCK.
- Fix: same-zone pairs with no explicit link are an implicit open link. An explicit link between two same-zone systems keeps its own evidence (a tested host-level control between them, SSG p. 13).

## D2. A data flow with no network link is invisible. Class: ENGINE BUG (fail-open, C02)

- Evidence: C02 (vault pushes tokens to CRM, no link). Engine PASS; reviewer REVIEW under C7a. A flow is a transfer; the path it uses is unknown.
- Fix: a flow between two systems with no recorded link adds an implicit link with segmentation 'missing'. The existing worst-case logic then returns REVIEW and names the evidence gap.

## D4 replacement under test (v2): onward access as link evidence

- Each link records segmentation (validated / restricted / none / missing) and onward access (usable / none / unknown).
- A system with an open or restricted link to an in-scope transit system is in scope. CDE members are transit; another system is transit only if the link it reached the CDE by records onward access 'usable'. Open links default to 'unknown' (C7b: an open link alone does not prove traversal). Restricted links default per restricted_hops (C6b: in_scope -> usable). No hop limit.
- Worst case treats missing as open and unknown as usable, so unproven chains surface as UNRESOLVED / REVIEW.
- S: checkout-api -- orders-api restricted, onward 'none' (CDE-initiated token push only). B: restricted, onward usable (C6b).
- Prototype checks, all passing (workspace only, to be rerun on Daniel's PC):
  - a1 vault -> CRM TOKEN flow, no link (S): REVIEW, names crm. a2 a second ambiguous token flow is not BLOCK. a3 a PAN flow with no link is BLOCK (C1a on known facts).
  - b1 B: warehouse -> orders-db -> orders-api -> checkout-api with onward usable on both app links: warehouse UNRESOLVED -> OTHER (multi-intermediary path counts). b2 only one link usable: the chain stops there; bi-dashboards stays UNRESOLVED.
  - c1 orders-api OTHER in both S and B. c2 orders-db: S UNRESOLVED, B OTHER. c3 mutation: S with onward flipped to usable makes orders-db OTHER, so the attribute decides, not the label.

## D3. Worst case seeded from OTHER systems. Class: NOT NEEDED

- Prototype showed no gain once D1 is in (D1+D2+D4 with or without D3: identical scores). Drop.

## D4. Multi-hop open chains are treated as usable paths. Class: ENGINE vs CRITERIA (C7b). One-hop fix WITHDRAWN; see replacement above

- Evidence: R4 puts any system reachable over any chain of open links in scope as OTHER (stated simplification: "an open link gives access through the intermediate system"). CRITERIA C7b (Daniel): only a direct link to a CDE member (C2a), a direct link to a restricted-access system (C6b), or a stipulated usable path counts; anything farther is UNRESOLVED (in scope for planning, REVIEW at the gate).
- Fix: best case stops after one hop (C2a, and one open hop beyond a restricted-access system for C6b). Longer chains count only in the worst case, so they surface as UNRESOLVED / REVIEW.
- Effect on the gate: changes that only touch distant systems move from BLOCK to REVIEW. REVIEW still stops the commit (exit 2), so this is not fail-open; it is more precise labeling.

## D5. New reachability to an unresolved or in-scope system passes. Class: ENGINE BUG (fail-open, C09)

- Evidence: C09 (ML notebooks get an open link to Active Directory). ml-notebooks was already UNRESOLVED and AD in scope, so no classification changed and the engine passed. Reviewer: REVIEW (C7b, C2d). C16 is not evidence here: the committed engine already returned REVIEW; only the withdrawn one-hop prototype broke it.
- Fix: an added link that gives a system outside best-case scope new reachability (different zone, no existing link) to a system that is in scope or unresolved returns REVIEW for that system.
- Open: which endpoint is flagged must follow the direction and role of the new access (who gains access to what, and whose security can be affected), not distance from the CDE. Not yet designed.

## D6. Reductions are not reported. Class: FEATURE GAP (C7d)

- Evidence: C17. CRITERIA C7d requires PASS to carry each proposed removal or downgrade as "reduction pending validation"; the engine reports nothing.
- Fix: list systems that leave scope or move CDE -> OTHER under the verdict, marked pending validation (12.5.2, 11.4.5).

## F1. S labels a link 'validated' while a CDE-initiated token push crosses it. Class: FIXTURE DEFECT

- Evidence: every remaining after-state difference (8/8) and the one remaining Part A difference is orders-api in S (and in M's before-state). Reviewer reads the link as restricted, verified: the CDE connects to orders-api (C2a), and TOK 3.1.2 bars a token-only system connected to the CDE from leaving scope.
- Consequence: the T1 "segmented" baseline, which several acceptance tests and the demo use for the PASS leg, does not represent a scope-reducing segmentation under the reviewer's own criteria.
- Decision needed (Daniel): see recommendation below.

## F2. Validated link inside a flat zone (bi-dashboards -- data-warehouse, S). Class: FIXTURE CONVENTION, resolved by D1

- D1 treats explicit evidence between a same-zone pair as overriding the flat zone. Document that in the README model facts.

## F3. payment-gateway-link name. Class: FIXTURE WORDING. Closed by the README definition.

## Recommendation

1. Hold. Repair the record, rerun the unchanged engine on Daniel's PC, then decide D1, D2, the D4 replacement, D5 (once redesigned) and D6. Drop D3.
2. F1: relabel S's checkout-api -- orders-api link as restricted with onward 'none', recording the allowed direction and operation, so S and B diverge on onward access, not on the label. The T1 trio becomes open (orders-api CDE) / restricted (OTHER, BLOCK under restricted_hops=in_scope, REVIEW under review) / missing (REVIEW). The PASS leg of the demo moves to a change confined to systems that are already unresolved in the same zone (C07 type). This keeps T1 honest under the reviewer's criteria instead of keeping a PASS that the reviewer would not sign.
3. Every fix ships with regression tests from these cases, mutation-checked, and acceptance numbers are restated (Brightline CDE/other counts will change).
4. Rerun the scorer on Daniel's PC after the fixes and commit both results: before (this run) and after. Both go in the README. The before result is the honest finding: the blind review caught two fail-open verdicts.
