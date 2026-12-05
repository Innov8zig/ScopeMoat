# Provider reference baselines: results

How the run was set up:

- **Definitions and reporting rule:** `BASELINES.md`, committed and pushed before anything was computed (02f3c10).
- **Run:** `run_baselines.py`, run once with `.venv\Scripts\python.exe`. It imports neither `scopemoat` nor `relate`.
- **Scoring:** the committed scorer, unchanged (`run.py --score-only`, tag `provider-ref-scorer-2026-12-04`).
- **Inputs:** the PRIMARY graphs frozen at `provider-ref-frozen-2026-12-04`.
- **ScopeMoat's row:** copied from `results/scored.json` (tag `provider-ref-results-2026-12-04`), not re-run.

This is a comparison of scope models on published provider reference architectures. It is not a QSA assessment.

## Comparison (25 modelable labels; A1-02 not modelable and excluded)

| Arm | Match | Stricter | Looser | Other | Out of |
|---|---|---|---|---|---|
| ScopeMoat | 15 | 3 | 0 | 7 | 25 |
| B1, PAN-presence oracle | 18 | 0 | 7 | 0 | 25 |
| B2, permissive one-hop | 20 | 4 | 1 | 0 | 25 |

**Looser is the safety column**, because a looser result calls a system out of scope that the publisher put in scope.

- **ScopeMoat:** its 7 other results are all UNRESOLVED. ScopeMoat withheld OUT: in scope only if missing evidence
  is treated as open (fails closed).
- **B1 and B2:** they never return UNRESOLVED, by definition.

## Looser labels, by arm

| Arm | Label | System | Publisher | Arm |
|---|---|---|---|---|
| ScopeMoat | none | | | |
| B1 | A1-03 | Security-Tooling-Prod-Account | OTHER | OUT |
| B1 | A1-04 | Log-Archive-Prod-Account | OTHER | OUT |
| B1 | A1-05 | Shared-Services-Prod-Account | OTHER | OUT |
| B1 | A1-06 | Network-Prod-Account | OTHER | OUT |
| B1 | A2-02 | connected-account | OTHER | OUT |
| B1 | A3-01 | api-gateway | OTHER | OUT |
| B1 | G2-01 | transaction-processing-project | OTHER | OUT |
| B2 | A1-03 | Security-Tooling-Prod-Account | OTHER | OUT |

Every looser result above is OTHER -> OUT. No arm had a CDE -> OTHER result.

## What each arm shows

**B1 shows what data-presence labels alone conclude.**

- It finds every CDE label (4 of 4).
- It calls every connected-to or security-impacting system out of scope. Those are its 7 looser results.
- B1 reads perfect data annotations, so it is the best case for any card-number search.

**B2 shows a permissive one-hop rule.** It treats any link to a card-data system as in scope, whatever the link's
segmentation value.

- **Matches:** 20, the most of the three arms.
  - Some of those matches rest on links whose control the source does not state (GAPS.md G-SEG). B2 counts them
    as links, so A2-02, A3-01, A1-04 and G2-01 match: G2-01 through pubsub's link to cde-project.
- **Looser (1):** A1-03. Security-Tooling-Prod-Account provides security services to the PCI account but has no
  network link to it (GAPS.md A1). A one-hop link rule cannot see it.
- **Stricter (4):**
  - A1-07: the stated deny link between the Non-PCI and PCI production accounts counts as a link.
  - G1-03, G1-04 and G1-06: the same three labels on which ScopeMoat is stricter.

**ScopeMoat**, for comparison: 0 looser. It withholds OUT on the 7 labels whose class depends on missing evidence,
rather than assigning a class.

## Variants

For both baselines, no system's label differs from PRIMARY in any of the five variants (`scored_B1/tables.md`,
`scored_B2/tables.md`). Every variant changes only segmentation values, and neither baseline reads them. The variants
are not part of the headline.

## Notes on the scored files

- In `scored_B1/` and `scored_B2/`, the rule and basis columns read "none" and "no rule fired" on every row. The
  baseline raw files carry no findings (`BASELINES.md`, Scoring).
- The "Relate provider" column repeats the same class table, because each baseline has one implementation.
- Only the class and outcome columns carry information for B1 and B2.
