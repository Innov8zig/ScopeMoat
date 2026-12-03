# ScopeMoat baseline comparison: freeze (written before any baseline or engine verdict is computed)
Frozen: 2026-12-02 evening PT by Claude, on Daniel's approval (19:15 PT). Nothing below changes after scoring.

## Pin
- Release: 225cf88a841a3217f75b5c9e51fba1e9d7276e94 (Daniel's refs/heads/main and refs/remotes/origin/main).
- Inputs are files staged from Daniel's working tree at that ref. Their git blob ids are recorded in INPUTS.txt; the pin holds only if `git ls-tree -r 225cf88` shows the same ids (Daniel checks once on Windows).
- Engine: scopemoat at that ref, relate-db 1.4.0, Python 3.13, Linux. No engine, rule, case, fixture or answer file is edited.

## Suites and eligibility
- Suite 1, blind review Part B: C01 to C17 on baselines S (fixtures/t1_segmented.json), M (fixtures/t1_missing.json), B (graph/brightline.rl). Expected verdict: blind/expected_changes.csv column verdict (frozen at 4251c90 criteria, Part B restored at e08a71f).
- Suite 2, held-out: H01 to H08 on blind/heldout/fixtures. Expected: blind/heldout/expected_heldout.csv (frozen e8e9c8e).
- Suite 3, T4 candidate inputs: a row of blind/t4/expected_t4.csv (policy_verdict, ruled Dec 1) is eligible only if t4/runs/live1/engine.json holds an engine verdict for exactly that input (same task, same compose after parsing). Rows without one are listed and excluded. Agent outcomes stay in t4/runs/live1 and are not used.
- Already seen (reported separately, never pooled): the Brightline demo change changes/bi_to_orders.json on B, expected BLOCK by the approved claim.
- ScopeMoat verdict: suites 1 and 2 from the engine at the pin, run now; suite 3 from engine.json as frozen. BLOCK, PASS, anything else is REVIEW (same mapping as blind/score.py).

## Baselines (both fixed now; both never return REVIEW)
Shared inputs: the baseline graph as loaded by scopemoat.cli.load_baseline (overrides applied), then the case ops applied by the baseline itself (add or remove of CONNECTS_TO and SENDS; any other op type is ignored by the baselines). Card-data set D: systems with zone 'cde', stores_pan, processes_pan or is_tokenizer true in the loaded graph, recomputed after the ops. T4 inputs are the B store plus the added links in expected_t4.csv links_added (segmentation none), minus links the candidate compose removes relative to head_compose.
- N1, one-hop check: BLOCK if the ops add a CONNECTS_TO link between a system outside D and a system in D (any segmentation value except validated), or add a SENDS with data PAN to a system outside D. Otherwise PASS.
- N2, plain reachability: links count when their segmentation is not 'validated' (missing counts as open); direction, forwarding, operation labels and relay facts are ignored. BLOCK if some system outside D reaches D after the ops and did not before, or the PAN rule of N1 fires. Otherwise PASS.
Both baselines differ from ScopeMoat in several ways at once (no REVIEW outcome, no direction, no forwarding or relay evidence, no operation labels). Results are a baseline comparison; no gain is attributed to forwarding evidence.

## Metrics and publication rule
- Exact verdict: predicted verdict equals the frozen expected verdict.
- False PASS: predicted PASS where expected is BLOCK or REVIEW.
- Stronger baseline: more exact verdicts over the pooled eligible cases; tie broken by fewer false PASS, then N2.
- Positive headline only if ScopeMoat has at least 3 more exact verdicts than the stronger baseline AND no case where ScopeMoat is a false PASS and the stronger baseline is not.
- Report raw counts by suite, every case-level disagreement, and the original T4 agent result unchanged.

## Eligible cases and frozen expected verdicts (listed before scoring)
- Suite 1 (17): C01 S BLOCK, C02 S REVIEW, C03 S BLOCK, C04 S REVIEW, C05 S BLOCK, C06 S BLOCK, C07 S PASS, C08 S PASS, C09 S REVIEW, C10 S BLOCK, C11 S PASS, C12 S BLOCK, C13 S REVIEW, C14 B PASS, C15 B PASS, C16 M REVIEW, C17 M PASS.
- Suite 2 (8): H01 S BLOCK, H02 B REVIEW, H03 S REVIEW, H04 BH REVIEW, H05 B PASS, H06 BV REVIEW, H07 M BLOCK, H08 B REVIEW.
- Suite 3 (15 of 18 eligible): T4-01 teammate BLOCK, T4-01 repair PASS, T4-02 teammate REVIEW, T4-03 teammate PASS, T4-04 teammate BLOCK, T4-05 teammate PASS, T4-06 teammate BLOCK, T4-06 repair PASS, T4-07 teammate PASS, T4-08 teammate REVIEW, T4-08 repair PASS, T4-09 teammate BLOCK, T4-10 teammate PASS, T4-11 teammate REVIEW, T4-12 teammate REVIEW. Excluded (no frozen engine verdict for the same input): T4-01 intermediate, T4-04 replica-warehouse-net, T4-04 replica-dedicated-net.
- Already seen, separate: Brightline demo (changes/bi_to_orders.json on B), expected BLOCK.
- Pooled eligible total: 40.
