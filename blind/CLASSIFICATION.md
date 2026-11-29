# Blind review: classification and proposed engine rules (DRAFT 3, for Daniel's approval)

Prepared Nov 29, 2026 by Claude. Nothing changes in scopeguard/, the store or the fixtures until Daniel approves each rule below. Draft 2 was reviewed by ChatGPT (QSA framing); its three approval checks are answered rule by rule.

## The record (official, Daniel's PC)

- Criteria frozen 4251c90. Part A frozen 914bc6a. Part B restored e08a71f (ac7fa38 held a blank sheet; see README, Record correction).
- Before-fix result, unchanged engine, 56b3669: Part A 32/60, Part B verdicts 14/17, after-state 289/510.
- Exactly three verdict disagreements:
  - C02 (vault pushes tokens to CRM, no link): engine PASS, criteria REVIEW (C7a). Allowed what should be held.
  - C09 (ML notebooks get an open link to Active Directory): engine PASS, criteria REVIEW (C7b, C2c, C2d). Allowed what should be held.
  - C14 (HR system to wiki, B): engine BLOCK, criteria PASS (flat office zone already connects them). Blocked what should pass.
- C16 matched (REVIEW) and is not evidence for any fix.
- Devpost claim (approved wording): "The blind review found two changes the engine allowed that the predeclared criteria required it to hold for review, and one change it blocked that should have passed."

## Rules proposed for approval

Each rule cites the criterion it implements and the check that tests it. Checks run in blind/prototype/run_prototype.py. Every rule is shown to be tested: switching it off breaks at least one check (ablation matrix below).

### R-A. A flow with no recorded link is evidence of a transfer, not of a link (C7a). Fixes C02.
- The pair gets a link with segmentation 'missing' and onward 'unknown'. Best case: no link. Worst case: open.
- Result: an ambiguous transfer is REVIEW and names the evidence gap. It never becomes BLOCK on the flow alone; a PAN flow is still BLOCK under C1a because the data itself establishes scope.
- Checks: a1 (vault to CRM tokens: REVIEW, names crm), a2 (another ambiguous token flow: not BLOCK), a3 (PAN flow with no link: BLOCK).

### R-B. Flat zones give reachability (C1c model note). Fixes C14 and the corp/app peer classifications.
- Two systems in the same zone with no explicit link between them are reachable (open, onward unknown).
- An explicit link between a same-zone pair keeps its own evidence and overrides the zone (a tested host-level control between them, SSG p. 13). This also settles fixture note F2 (validated warehouse -- BI link inside the analytics zone).
- Rule order: explicit links first, then zones, then flows, so a flow never downgrades a known flat-zone path to 'missing'. (The prototype first had this the other way round; a removal search caught it: removing orders-api -- fraud-scoring in B wrongly reported fraud-scoring leaving scope. No official case exercised it.)
- Checks: d4 (C07, same zone: PASS), d6 (C14, B: PASS, not BLOCK), e3 (removing an explicit link between same-zone systems is no reduction).

### R-C. Usable onward access, any number of hops (C2a, C2b, C7b, C6b). Answers approval check 1.
- Each link records segmentation (validated / restricted / none / missing) and onward access (usable / none / unknown).
- A system with an open or restricted link to a CDE member is in scope (C2a). A system with a link to an in-scope system is in scope only if that system is transit: CDE members are transit; any other system is transit only when the link it reaches the CDE by records onward 'usable'. No hop limit: a path through any number of intermediaries counts if every traversed link is 'usable'.
- Defaults: open links are 'unknown' (an open chain alone does not prove traversal); restricted links follow restricted_hops (in_scope gives 'usable', C6b). Explicit values override defaults.
- Worst case treats missing as open and unknown as usable, so an unproven chain is UNRESOLVED (REVIEW at the gate), never OUT and never silently OTHER.
- Checks: b1 (B: a path through two intermediaries, both links usable: warehouse UNRESOLVED -> OTHER), b2 (only one link usable: the path stops there; BI stays UNRESOLVED).

### R-D. New access whose effect on the CDE is unresolved is REVIEW, by who gained what (C7b, C2c, C2d). Fixes C09. Answers approval check 2.
- Applies when an added link creates new reachability (different zones, no existing link).
- The flagged system is the endpoint that gained access: it is outside best-case scope, and the other endpoint is either in scope or unresolved by a path that does not run through the flagged system. Operation order (source/target) does not matter.
- Each flag states what was gained, by role, and the missing fact that would change the verdict:
  - The other endpoint provides security services to CDE systems: "X can now reach Y, which provides security services to [CDE systems]. Missing fact: whether X can affect those services (identities or access for those systems)."
  - The other endpoint is in scope only if missing evidence is open: names that link's missing evidence and asks whether X can use Y's access.
  - The other endpoint is in scope otherwise: asks whether X can use Y's onward access to the CDE.
- Design choice for approval: when a new link joins two unresolved systems and neither reaches through the other, both are flagged, each with its own missing fact (check d5).
- Checks: d1 (C09: flags ml-notebooks only; reason names Active Directory's services to checkout-api, orders-api, pos-controller, token-vault), d2 (C16: flags bi-dashboards only; names orders-api -- checkout-api missing evidence), d3 (same change written in reverse: same flag), d5.

### R-E. Report reductions pending validation (C7d).
- PASS lists every system that would leave scope or move CDE -> OTHER as "reduction pending validation" (12.5.2, 12.5.2.1; 11.4.5, 11.4.6). The accepted classification stays until validated.
- Checks: e1 (S: removing the link and its token flow is PASS, orders-api pending validation), e2 (removing the link while the flow stays is REVIEW under C7a: the transfer still happens).

### F1. Encode S's token push and B's onward operation explicitly. Answers approval check 3.
- S (fixture): checkout-api -- orders-api segmentation restricted; onward none; initiator checkout-api; operation "token push from checkout-api to orders-api; orders-api cannot initiate".
- B (store): segmentation restricted; onward usable; operation "restricted token operation; systems that reach orders-api may use it (C6b)". This is a reviewed store change (hook REVIEW REQUIRED, committed alone after review).
- Result: orders-api is OTHER in both (C2a). Its neighbors differ: orders-db is UNRESOLVED in S and OTHER in B, because of onward access, not the label.
- Checks: c1, c2, and c3 (mutation: S with onward flipped to usable makes orders-db OTHER, so the attribute decides).
- Consequence: the T1 "segmented, PASS" leg no longer exists under the reviewer's criteria. Proposed T1 trio: open (orders-api CDE), restricted with onward none (OTHER; BI change REVIEW), missing (REVIEW). The PASS demonstration moves to a same-zone change (C07 type). T1 tests and demo are restated, not deleted.

### Dropped
- D3 (worst case seeded from every in-scope system): no effect once R-B and R-C are in.
- Withdrawn in draft 2: the one-hop limit; the "farther from the CDE" endpoint rule.

## Residual (not proposed for approval yet)

- C17, reductions_pending: the reviewer flags orders-api as a reduction in M; the prototype reports none. In M the checkout-api -- orders-api link has missing evidence, so the best case treats it as no link and orders-api is not in best-case scope before the change. The reviewer treats the CDE-initiated token push as an in-scope floor even without evidence (C2a: connectivity from the CDE).
- Candidate R-F (a link that carries a recorded flow is known connectivity, so the best case treats it as restricted even when its evidence is missing) was prototyped. Result: Part B verdicts fall from 17/17 to 15/17, after-state from 510/510 to 494/510, and it breaks checks a1, d2, d3 and e2. It turns an ambiguous token transfer into BLOCK, which contradicts C7a (a flow establishes a transfer; direct or reverse access needs evidence).
- Recommendation: reject R-F. Classify the C17 residual as a reviewer call: the C17 note treats the token push as an in-scope floor without evidence, which is in tension with C7a as decided. Keep the four Part A classes; no fifth class.

## Prototype numbers (reproducible, not results)

`.\.venv\Scripts\python.exe blind\prototype\run_prototype.py` patches the engine in memory for one run, writes blind/prototype/results.*, and prints the checks. It does not modify scopeguard/, the store, the fixtures or blind/results.*.

| Variant | Part A | Part B verdicts | Fully matching cases | After-state |
|---|---|---|---|---|
| Engine as committed (official, 56b3669) | 32/60 | 14/17 | 5/17 | 289/510 |
| Prototype v3: R-A to R-E, F1 | 60/60 | 17/17 | 16/17 (C17) | 510/510 |
| Prototype v3 plus R-F | 60/60 | 15/17 | 14/17 | 494/510 |

Rule checks: 17/17 pass (a1-a3, b1-b2, c1-c3, d1-d6, e1-e3).

Ablation matrix (each rule off in turn; blind/prototype/ablation.md):

| Rule off | Checks that fail |
|---|---|
| R-A | a1, e2 |
| R-B | d2, d4, d5, d6, e3 |
| R-C | b1, b2, c2, d1, d2, d3, d5, e1 |
| R-D | d1, d2, d3, d5 |
| R-E | e1 |
| F1 | c1, c3, e1 |

These rules were tuned against these 17 cases, so agreement on them is expected, not independent evidence. Before any after-fix accuracy claim: freeze a second, held-out set of cases blind (Daniel, before results), and add every rule's checks to acceptance.py as mutation-checked regressions.

## On approval

1. Implement R-A to R-E and F1 in scopeguard/ with the checks above as acceptance tests, each mutation-checked.
2. Rebuild the store with F1's B encoding (reviewed store change, committed alone).
3. Restate T1, T5, the gate tests, demo numbers and README limitations.
4. Rerun the official scorer on Daniel's PC; commit before and after.
5. Freeze blind/heldout/ (answers before any post-fix run) and score it once. Publish whatever it shows.
