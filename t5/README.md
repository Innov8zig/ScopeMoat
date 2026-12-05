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

## Amendment 3 (Dec 4, 2026, 08:50 PT, during batch fri3)
`fri3` hung on its second slot (C01, arm B): an agent's open-ended path query made Relate 1.4.0 enumerate trails
without end, and the tool had no time limit. Fix, and nothing else: each read_cypher query has a 15-second statement
timeout (relate-db's statement_timeout); a cancelled query returns an error advising a bounded pattern (dry-run check
D16). `fri3` (one finished slot, C01 arm A) stays committed as run, unscored, because the prompt below changed too.
Before the registered run `fri4`, a pilot batch `pilot1` (5 states, both arms, selected with `--states`) is run, committed and
inspected transcript by transcript; it is never scored. If it shows another harness defect, that is amendment 4
and the registered run is renamed `fri5`.
Also in amendment 3, before any scored answer: the system prompt's rules were a paraphrase, and a mechanical
solver applying only that paraphrase to the facts matched the answer key on 26 of 35 states, so the task was
under-specified for both arms. The prompt now quotes the rulebook the key was written from (blind/v4/FORMAT.md,
Semantics and Gate; blind/v5/README.md, the v5 rule and its refinements on operations, forwarding steps and SAD),
and each link-evidence row now shows the operations its relay forwards. Same prompt and facts for both arms.
Decision rule, fixed before any scored answer (also amendment 3): the comparison is paired, item by item. For the
twin pairs and for the singles, the scorer counts items B got right and A got wrong, and the reverse, and reports an
exact two-sided sign test (McNemar's exact test) on those discordant items. H1 counts as supported only if B leads on
pairs and p < 0.10; anything else is reported as no demonstrated difference, with the counts. With 11 pairs and one
repeat the test has little power; that limit is stated with the result.

## Amendment 4 (Dec 4, 2026, 09:15 PT, after pilot1, before any scored run)
Pilot1 transcripts (C01, C02, H04, P01b, P08b; both arms) showed: no malformed or truncated answers; C02 now
answered REVIEW as the key says. Two harness defects: (1) the facts labeled every proposed segmentation
"claimed", and agents in C01 and P01b applied the claim rule to an open link (the rule covers only validated
or restricted claims); (2) added_by_change was a string in Relate, and an agent's boolean filter missed it.
Fixes: the change lists "segmentation: none" (not "claimed"); the prompt adds the README's precise wording of the
claim rule; added_by_change is a boolean in Relate. Arm B used the tool in 2 of 5 states, so both arms now get
the same instruction to check every path and fact their verdict depends on (arm A against the table, arm B also
with the tool). A second pilot (pilot2: C01, P01b, P02b) checks the fixes before `fri4`.

## Amendment 5 (Dec 4, 2026, 09:45 PT, after pilot2, before any scored run)
Pilot2 transcripts (C01, P01b, P02b; both arms) showed amendment 4 working: the claim rule is now applied only
to the validated claim in P02b, and arm B queried Relate in both twin states. Two harness defects remained:
(1) the prompt never defined CDE membership. The key's engine makes jump-host a CDE member under C1b (an open
link to checkout-api), so ml-notebooks' new open link to it is a direct C2a basis and C01 is BLOCK. Both arms
treated jump-host as OTHER and needed an unknown relay, so both answered REVIEW. The rulebook in the prompt
omitted C1 and the C6b restricted-hops default, which the engine applies. (2) C01 arm A spent all 4096 output
tokens on thinking and returned no answer. Fixes: the prompt quotes C1a, C1b, C1c and C6b exactly as the engine
applies them; MAX_TOKENS rises to 12000 (the per-run cap of $0.60 is unchanged). Pilot3 (C01, P01a) checks the
fixes before `fri4`. No case, label or decision rule changes.

## Amendment 6 (Dec 4, 2026, 10:40 PT, after pilot3, before any scored run)
Pilot3 (C01, P01a; both arms): amendment 5 works. Both arms answered C01 BLOCK, citing jump-host as a C1b
member, and nothing was truncated. P01a: arm B answered BLOCK (correct); arm A answered REVIEW. It treated the
new open link's operation as a claim and was unsure whether open traffic crosses orders-api's token-api link.
The prompt's operations rule said a tokens-only link blocks reports, but not what happens to open traffic. The
engine narrows it: "any" crossing a token-api link continues as token-api (rules_v5._meet). One sentence now
says so, and also that an added link with no named operation carries "any". The text is the same for both arms,
and no mechanics change, so `fri4` runs next without another pilot. No case, label or decision rule changes.


## Secondary metrics S1 and S2 (registered Dec 4, 2026, about 12:15 PT, after 20 of 35 states of fri4 and before any twin state ran)
Both are computed by `python -m t5.audit NAME` from the saved answers, with no model calls. Neither changes the
primary test, the cases, the labels or the scorer (t5/score.py is untouched).

S1, Relate audits the cited facts. Every "x -> y" claim in an answer's decisive_facts (both names systems in the
facts) is checked with Cypher against a Relate store of exactly the facts that arm saw: supported (a REACH,
REMOVED_REACH, SENDS or SECURES relationship x -> y exists, and a segmentation stated right after the pair matches),
misquoted (it exists, the stated segmentation differs) or unsupported (no such relationship). Prediction, written
before fri4's results were audited: on the never-scored pilots, 75 of 76 claims were supported (one unsupported, in
arm B). Agents' errors so far are wrong rules applied to right facts, so S1 is expected to show little difference
between arms. It is reported either way.

S2, three columns per keyed state: Claude alone (arm A), Claude with a raw Relate graph (arm B), and ScopeMoat's own
gate on the same change (Relate supplies its onward routes; Python applies the policy). Reported separately for
development cases (C, used while the rules were written), held-out cases (H, written blind) and twin states (P,
labels derived from the rules, so the gate's column there is not independent evidence). Measures: exact verdict and
false PASS (the key says BLOCK or REVIEW, the answer says PASS). Before any twin ran, the gate matched the key on 34
of 35 states; its one miss is H04 (gate BLOCK, key REVIEW: stricter, not a false PASS). Wording for any result:
the gate is "ScopeMoat enforcing its configured policy", not an independent oracle.

## Erratum (Dec 4, 2026, after 21 singles of fri4, before any twin ran; registered text above left unchanged)
Two counts in "Limits stated in advance" are wrong. Each arm has 35 states, not 34: 23 singles (development C01-C13,
C16, C17; held-out H01-H08), the twin base P01a, and the 11 twin states P01b-P11b. The other ten twin bases reuse
singles (P02 C01, P03 C06, P04 H01, P05 H07, P06 C04, P07 C13, P08 C07, P09 C02, P10 C05, P11 H05). Of the 23
singles, 15 were used in rule development, not 17 (C14 and C15 are in the frozen key but not in T5). No case, label,
metric, decision rule or scorer changes.
