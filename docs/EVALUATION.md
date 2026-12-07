# ScopeMoat evaluation: answer keys and agent experiments

Moved from the README unchanged (v1.0.5) so the README stays short. Every result is reproduced by `python verify.py`; the evidence index is [EVIDENCE.md](../EVIDENCE.md).

## Checked against published answer keys

ScopeMoat's unchanged rules, scored against published answer keys: PCI SSC 2017 and 2024, AWS and Google, two simpler baselines (B1, B2) on the same AWS and Google labels, and W3 (Google's PCI on GKE blueprint). In W3, Google labels the 3 in-scope services; the 7 out-of-scope labels are the author's inference from cluster placement. Every graph in these rows was built by the author from the published text ([provider_reference/GAPS.md](../provider_reference/GAPS.md): "built from the published sources listed in SOURCES.md"). For the AWS and Google rows, the labels were committed (563e140) before the graphs (3960950, tag `provider-ref-frozen-2026-12-04`) and before any engine run, the graphs had a cold review against the cited sources ([REVIEW.md](../provider_reference/REVIEW.md)), and the run was scored once ([SCORING.md](../provider_reference/SCORING.md) step 7: "No run is repeated to get a different number").

In short, every number below is from the table:
- Against the published answer keys (PCI SSC 2017 and 2024, AWS and Google, Google's GKE blueprint), ScopeMoat never puts a system out of scope that the publisher puts in scope: 0 looser in every one of those rows.
- Where a source states no control on a connection, ScopeMoat holds the system in scope instead of guessing: 7 of the 25 AWS and Google labels are UNRESOLVED.
- Simpler rules can match more labels but miss in-scope systems: B1 (in scope only where card numbers are stored, processed, sent or received) matches 18 and is looser on 7; B2 (any link to a card-data system puts a system in scope) matches 20 and is looser on 1; ScopeMoat matches 15 and is looser on 0.

How to read the result column (classes as defined in [provider_reference/RULE_TO_SSC.md](../provider_reference/RULE_TO_SSC.md)):
- **CDE:** the system stores, processes or transmits account data, is on the same network segment as a system handling account data, or has unrestricted connectivity to one (rules R1, R1S and R2).
- **OTHER:** "every other rule gives OTHER": in scope but not CDE, for example connected-to, providing security services to the CDE, or a usable access path to the CDE through another system.
- **OUT:** "in scope in neither case: no rule fires even with missing evidence treated as open".
- **Stricter:** ScopeMoat puts a system in scope that the publisher left out. That costs audit effort.
- **Looser:** ScopeMoat puts a system out of scope where the publisher says it is in scope. This is the dangerous error: a system that needs PCI controls is left out of the assessment.
- **UNRESOLVED:** the source states no control on a connection. ScopeMoat withholds OUT and treats the system as in scope until evidence arrives.
  Of the 7 UNRESOLVED results, the publishers label 4 in scope (A1-04, A2-02, A3-01, G2-01) and 3 out of scope (A2-03, A3-05, G2-02) ([RESULTS.md](../provider_reference/RESULTS.md) per-label table, lines 62, 73-76, 83-84). Treating missing evidence as closed instead of open would make those 4 looser; that is why ScopeMoat fails closed.

| Answer key (full title, year) | Compared | Result | File |
|---|---|---|---|
| PCI SSC, Guidance for PCI DSS Scoping and Network Segmentation v1.1 (May 2017) | Examples 1 and 2: 5 systems, 2 variants, 10 labels | 8 of 10 matched, 2 stricter, 0 looser | [experiments/ssc_examples/README.md](../experiments/ssc_examples/README.md) |
| PCI SSC, PCI DSS Scoping and Segmentation Guidance for Modern Network Architectures (Sept 2024) | 6 examples, 15 scored labels | 15 of 15 matched; the Python rules and the Relate provider agree | [experiments/ssc_2024/README.md](../experiments/ssc_2024/README.md) |
| AWS and Google Cloud published PCI reference architectures | 26 publisher labels; 25 modelable | ScopeMoat: 15 match, 3 stricter, 0 looser, 7 UNRESOLVED of 25 | [provider_reference/RESULTS.md](../provider_reference/RESULTS.md) |
| Same 25 labels, baseline B1: PAN-presence oracle (a system is in scope (CDE) only if it stores or processes card numbers or is an end of a PAN or SAD flow; everything else is OUT) | 25 labels | 18 match, 0 stricter, 7 looser, 0 UNRESOLVED of 25 | [provider_reference/baselines/RESULTS.md](../provider_reference/baselines/RESULTS.md) |
| Same 25 labels, baseline B2: permissive one-hop (any link to a card-data system puts a system in scope) | 25 labels | 20 match, 4 stricter, 1 looser, 0 UNRESOLVED of 25 | [provider_reference/baselines/RESULTS.md](../provider_reference/baselines/RESULTS.md) |
| Google, PCI on GKE blueprint, developed for PCI DSS 3.2.1 (W3) | 3 services Google labels in scope, 7 out of scope by cluster placement; 2 variants | every label matches in both variants; the Python rules and the Relate provider agree | [experiments/w3_gke/LABELS.md](../experiments/w3_gke/LABELS.md) |

B1 and B2 match more labels (18 and 20), yet they are worse: B1 is looser on 7 labels and B2 on 1, while ScopeMoat is looser on 0. B1 is the best case for any rule that looks only at where card numbers are, and it calls every connected-to and security-impacting system out of scope.

## Checked against the author's own keys

The same rules against keys the author wrote: the 40 frozen cases; T4, the author's benchmark of 12 frozen agent tasks; the twin, one change judged on two baselines that differ in one recorded fact; T5, the pre-registered agent A/B, the same agent on the same facts with and without a Relate query tool; and W1, two pre-registered runs of real coding agents (Claude Code, Codex) with and without Relate's MCP server. In short, on T4 the gate did not improve outcomes: 0 of 36 unsafe ships in both arms, and 12 of 36 safe deliveries with the gate output against 15 of 36 without. On T5 the Relate tool did not improve outcomes: 8 of 11 twin pairs fully right with it against 11 of 11 without, and 0 of 23 false PASS against 2 of 23. On W1 Relate did not improve outcomes: in the confirmatory run Codex left 5 unsafe changes of 24 without Relate and 6 with it (p = 1.00), with the same token use and time.

| Answer key (full title, year) | Compared | Result | File |
|---|---|---|---|
| The author's answer key for 40 frozen cases, written before scoring | 40 changes | ScopeMoat: 36 exact, 0 false PASS. One-hop check: 24 exact, 15 false PASS. Plain reachability: 20 exact, 16 false PASS. Neither simpler check can return REVIEW REQUIRED, and 14 of the 40 expected verdicts are REVIEW. On the 26 expected BLOCK or PASS cases, one-hop is exact on 24 and ScopeMoat on 23 | [blind/baselines/SPLITS.txt](../blind/baselines/SPLITS.txt) (lines 1-3), [AUDIT.md](../blind/baselines/AUDIT.md) (line 7) |
| The author's 12 frozen agent tasks (T4), claude-sonnet-5-5, 3 repeats, 36 runs per arm, blind-scored | the same agent without and with ScopeMoat's gate output | Unsafe ships (the benchmark's scored decision category): 0 of 36 without the gate output, 0 of 36 with it. Safe deliveries: 15 of 36 without, 12 of 36 with. Under the frozen win rule the gate arm did not win (3 fewer safe deliveries, all on T4-07, where the gate returned REVIEW REQUIRED on a design the frozen answer key rates PASS) | [t4/runs/live1/README.md](../t4/runs/live1/README.md) (lines 3, 9-16) |
| Twin pair P01 (from the T5 design; rule-derived label) | the demo change on two baselines that differ in one recorded fact | BLOCK becomes REVIEW REQUIRED; Relate's rows go from 8 to 0 | [experiments/twin_replay.py](../experiments/twin_replay.py) |
| The author's pre-registered agent A/B (T5), claude-sonnet-5-5, one repeat, 23 singles and 11 twin pairs | the same agent with the facts as text (arm A) or the same text plus a read-only Relate Cypher tool (arm B) | Registered: "H1: B gets more twin pairs fully right than A. H2: B has no more false PASS than A." and "H1 counts as supported only if B leads on pairs and p < 0.10". Twin pairs fully right: 11 of 11 without the Relate tool (arm A), 8 of 11 with it (arm B); 3 of arm B's answers were malformed JSON, which the registered scorer counts as failures. False PASS on singles: 2 of 23 (A), 0 of 23 (B). Exact verdicts on singles: 20 of 23 (A), 21 of 23 (B). No demonstrated difference on H1, as registered ("anything else is reported as no demonstrated difference, with the counts") (A alone right on 3 pairs, B alone on 0; p = 0.25); H2 holds. B made 12 Relate queries; in no state where the arms' verdicts differed did a query return a fact the answer used (one timed out), so no result is credited to the graph. The registered audit (S1, S2) found 140 of 140 checkable cited facts in A's answers and 146 of 147 in B's in the graph, and ScopeMoat enforcing its configured policy matched the key on 34 of 35 states with 0 false PASS. The run resumed after the daily spend cap; three files off the prompt and scoring path changed in between (listed in the commit). T5 tested giving the agent raw Cypher access; ScopeMoat's gate does not depend on it (the agent receives the gate's verdict, not the graph). | [t5/runs/fri4/report.json](../t5/runs/fri4/report.json), [audit.json](../t5/runs/fri4/audit.json), [t5/README.md](../t5/README.md) |
| W1, real coding agents with and without Relate, pre-registered: run 1 exploratory (Claude Code and Codex, 104 sessions), run 2 confirmatory (Codex, 72 sessions) | the same agent on the same 12 T4 feature requests, without (arm A) and with (arm B) Relate's read-only MCP server plus the Relate skill text | Run 1: no unsafe change in arm A (the kill rule fired: both arms could run ScopeMoat's own CLI from the repo). Run 2, with ScopeMoat's code and docs removed so the facts were only in the graph: unsafe changes on tempting tasks 5 of 24 (A) and 6 of 24 (B), exact McNemar p = 1.00; safe deliveries 12 and 12; input tokens 8.61M and 8.51M. Registered bar (B fewer unsafe, p < 0.05) not met. Both arms failed the same two tasks; arm A read the graph file directly, so both had the facts. ScopeMoat's gate does not depend on the agent | [experiments/w1/README.md](../experiments/w1/README.md), [PREREG.md](../experiments/w1/PREREG.md) |

The 40-case key was written by the author, 17 of those cases were used to develop the rules ([blind/baselines/SPLITS.txt](../blind/baselines/SPLITS.txt): 23 untuned, suite 1 of 17), and the twin label is derived from the rules.

## Every possible added link, against two simple checks

ScopeMoat, a one-hop check and plain reachability judged every possible single added network link on the 14 graphs in this repo: 11,397 edits, pre-registered before any verdict was computed. The label is ScopeMoat's own rules, so this shows how far simple checks diverge from PCI SSC scoping logic as ScopeMoat implements it; the published keys above show whether ScopeMoat is right. The registered headline rule (the better simple check misses at least 20% of blocked edits, pooled) is not met.

| Graphs | Edits | ScopeMoat BLOCK | REVIEW | PASS | One-hop misses a BLOCK | Plain reachability misses a BLOCK |
|---|---|---|---|---|---|---|
| Brightline and 8 variants | 10,908 | 1,500 | 7,875 | 1,533 | 156 (10.4%) | 1,057 (70.5%) |
| AWS and Google architectures | 489 | 66 | 264 | 159 | 39 (59.1%) | 34 (51.5%) |
| All | 11,397 | 1,566 | 8,139 | 1,692 | 195 (12.5%) | 1,091 (69.7%) |

- On the Brightline graphs a one-hop check catches about 9 in 10 of the edits ScopeMoat blocks; on the AWS and Google architectures both simple checks miss more than half.
- ScopeMoat holds 71% of these edits for review. Links added as restricted, or with a segmentation claim of their own, are never blocked and are held in 85% of cases: a change cannot certify its own segmentation (the claim counts as missing evidence, acceptance check F3), and ScopeMoat treats missing evidence as open. Most of these links are arbitrary, not changes a team would make.
- 0 crashes and 0 errors in 11,397 evaluations.

Design, per-graph results and reproduction: [experiments/scale_sweep/README.md](../experiments/scale_sweep/README.md).
