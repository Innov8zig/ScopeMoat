# T5: does connected context make an AI reviewer more reliable? (pre-registered)

Pre-registered before any paid call: this file, the prompts (`t5/prompts.py`), the facts (`t5/facts.py`), the
cases and twins (`t5/cases.py`), the scorer (`t5/score.py`) and the twin labels (`t5/labels.json`) are committed
first; the run comes after. Every result is published, including ties, losses and malformed answers.

## Question
Asked "does this change expand PCI DSS scope, and which systems enter?", does an AI reviewer decide better when
it can query the facts in Relate than when it reads the same facts as text?

## Arms (same model, system prompt, facts, output format and turn limit)
- A, facts as text: the baseline and the proposed change as tables (systems, data flows, security services,
  per-direction link evidence with the change applied as written). No derived path, class or verdict.
- B, the same text plus one tool: `read_cypher`, a read-only Cypher query on a Relate store holding exactly
  those facts (Relate refuses writes). No verdict tool.
- The gate's own verdict is recorded separately for every state. A first decision the gate later holds is
  credited to the gate, not to Relate.

## Cases
- 23 frozen change cases on JSON fixtures (blind Part B and held-out), scored against the frozen blind key.
- 11 twin pairs: a base case and a twin that differs in exactly one fact (`t5/cases.py`, PAIRS). Families:
  forwarding (the demo change, with orders-api's onward forwarding recorded as none), claim (a new link
  claimed as validated), loosen (a new link open instead of controlled), irrelevant (a hardened link inside
  the CDE that should change nothing). Twin answers come from the written rules, not from anyone's judgment
  and not from the engine: each label in `t5/labels.json` cites the rule that fixes it (the claim rule, R2, or
  invariance against the frozen base answer). One label (P01b) needs graph tracing and is marked for audit. All
  12 agree with the engine; any later disagreement is published.
- `python -m t5.metamorphic` checks the engine itself against two relations the rules guarantee (hardening a
  link between two card-data systems changes nothing; a claimed control on a new link equals missing evidence):
  148 checks over the 23 cases, 0 violations.

## Metrics (primary first)
1. Twin pairs fully right: both sides' verdicts right, and for a decisive twin the cited facts name the decisive
   link. This catches a one-answer reviewer: always REVIEW scores 10 of 23 singles with 0 false PASS.
2. False PASS on singles (the key holds or blocks, the reviewer passes).
3. Exact verdict and exact entering systems on singles.
4. Malformed answers, turns, Relate tool calls, cost.

## Hypotheses
H1: B gets more twin pairs fully right than A. H2: B has no more false PASS than A. A tie or loss is published as is.

## Limits stated in advance
One model (claude-sonnet-5-5), one repeat, 34 states per arm: small. Brightline has one chokepoint, so the
multi-hop twins concentrate on the orders-api hop; results are shown by family. 17 of the singles were used in
rule development (the split is reported as in the comparison). Synthetic data.

## Reproduce
`python -m t5.run --dry-run` (no network, no spend) checks the harness. `python -m t5.run --batch NAME` runs it
(needs `ANTHROPIC_API_KEY`; spend is capped by `t3/budget.py`: $5 a day, $20 lifetime). `python -m t5.score NAME`
rescores the committed transcripts.

## Amendment 1 (Dec 4, 2026, 08:40 PT, before any rerun)
Batch `fri1` (Dec 4, 08:06 to 08:20 PT, 70 slots, about $1.95) failed on a harness defect, not a result: the
output cap of 1,500 tokens cut most replies off before the JSON answer finished (most malformed slots cost the same
$0.026, the cap's price). The prompts could not be checked against a real model in the dry run, which uses a scripted model.
`fri1` stays committed as run, unscored. Changes, and nothing else: output cap 4,096 tokens; every reply's stop
reason is recorded and a reply cut off at the cap is reported as truncated (dry-run checks D12 and D13). Prompts,
facts, cases, labels, metrics and hypotheses are unchanged. The registered run is `fri2`.

## Amendment 2 (Dec 4, 2026, 08:45 PT, before any rerun)
Batch `fri2` (Dec 4, from 08:27 PT; stopped partway) ran with a fact-export defect, found on case C02: a data flow
the change adds also creates a transfer direction (segmentation missing, operation transfer), and the export marked
that direction "added by the change: no", so it read as baseline. Every flow-adding case leaned toward PASS in both
arms. Fixes, and nothing else: a fact row is marked added whenever the baseline has no row for that direction with
the same segmentation and operation; link evidence the change removes is listed (text) and loaded as
REMOVED_REACH (Relate); dry-run checks D14 and D15. Prompts (apart from naming REMOVED_REACH in the tool note),
cases, labels, metrics and hypotheses are unchanged. `fri2` stays committed as run, unscored. The registered run is `fri3`.
