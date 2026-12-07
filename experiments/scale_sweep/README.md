# Scale sweep: every possible added link, ScopeMoat against two simple checks

Pre-registered Sun Dec 6, 2026, ~16:55 PT, before any sweep verdict was computed (five Brightline edits had been timed). Run on v1.0.14 code (engine unchanged since).

## Question
On every possible single added network link across the 14 graphs in this repo, how often do the two simple checks from [blind/baselines/FREEZE.md](../../blind/baselines/FREEZE.md) (N1 one-hop, N2 plain reachability) miss a change ScopeMoat blocks, and how often do they alarm on a change ScopeMoat passes?

## Design
- Graphs (14): graph/brightline.rl; fixtures t1_segmented, t1_missing, t1_open; blind/heldout/fixtures B, BH, BV, M, S; provider_reference/graphs A1, A2, A3, G1, G2.
- Edits: every unordered pair of systems with no link between them, added as `none`, `restricted` and `validated` segmentation, one edit per evaluation: 11,397 edits.
- ScopeMoat: `rules_v5.evaluate`. N1 and N2: the functions in blind/baselines/compare.py, copied unchanged into `_baselines.py` (plus a read cache).
- The label is ScopeMoat's own rules, not an outside key: the sweep shows how far the simple checks diverge from PCI SSC scoping logic as ScopeMoat implements it, not that ScopeMoat is right on these edits.
- Publication rule (registered): headline only if, pooled, the better simple check misses at least 20% of ScopeMoat BLOCK edits and the provider graphs alone show at least 10 BLOCK edits with a miss rate of at least 10%. Otherwise report as measured.

## Result: the headline rule is not met
Pooled, the better simple check (N1, one-hop) misses 12.5% of the edits ScopeMoat blocks. Per graph: [SUMMARY.md](SUMMARY.md). 0 crashes and 0 ERROR verdicts.

| Graphs | Edits | BLOCK | REVIEW | PASS | N1 misses a BLOCK | N2 misses a BLOCK | N1 alarms on a PASS | N2 alarms on a PASS |
|---|---|---|---|---|---|---|---|---|
| Brightline and 8 variants | 10,908 | 1,500 | 7,875 | 1,533 | 156 (10.4%) | 1,057 (70.5%) | 10 (0.7%) | 210 (13.7%) |
| AWS and Google architectures | 489 | 66 | 264 | 159 | 39 (59.1%) | 34 (51.5%) | 4 (2.5%) | 6 (3.8%) |
| All | 11,397 | 1,566 | 8,139 | 1,692 | 195 (12.5%) | 1,091 (69.7%) | 14 (0.8%) | 216 (12.8%) |

ScopeMoat holds 71% of these edits for review. An edit that adds a `restricted` or `validated` link is never blocked and is held in 3,235 of 3,799 cases each: a change cannot certify its own segmentation (a new link's `validated` claim is treated as missing evidence, acceptance check F3), and ScopeMoat treats missing evidence as open. Most of these links are arbitrary, not changes a team would make.

Deviations, none affecting a verdict: the run was split across parallel workers to finish in one evening; rows from restarted workers were de-duplicated by (graph, pair, segmentation). rows.jsonl holds the 11,397 de-duplicated rows.

## Reproduce
`python experiments/scale_sweep/sweep.py` (about 90 minutes on 2 cores; writes rows.jsonl), then `python experiments/scale_sweep/analyze.py`.
