# ScopeMoat

A PCI scope guardrail for AI coding agents, built on Relate: a Git commit gate that refuses a deployment change that would pull a system into the modeled PCI DSS scope, under its stated policy, and prints the path that does it.

## The blocked change

A teammate's proposed change, so the BI dashboards of Brightline (a fictional retailer) can read order status, joins BI to the orders network in `deploy/compose.yaml` (`networks: [bi-net]` becomes `networks: [bi-net, orders-db-net]`). Relate's path query on the changed graph returns the witness path, and the Git pre-commit hook refuses the commit:

```
VERDICT:  BLOCK: 1 system(s) enter scope, 0 move into the CDE
Relate path: bi-dashboards -> orders-api -> checkout-api
Opened by:   bi-dashboards joins orders-db-net (new link bi-dashboards -- orders-api)
Commit blocked by ScopeMoat (exit 1). Fix the change or ask for human review.
```

```mermaid
flowchart LR
  n0["bi-dashboards<br/>enters scope"] -->|"NEW, open link: joins orders-db-net"| n1["orders-api"]
  n1 -->|"restricted link: forwarding assumed by policy"| n2["checkout-api<br/>CDE"]
  style n2 fill:#ffd7d7,stroke:#d62728
```

The last hop is labelled "forwarding assumed by policy": nobody has recorded whether orders-api relays BI's traffic into checkout-api, and ScopeMoat's default, `restricted_hops=in_scope`, assumes it does. That default is ScopeMoat's choice, not PCI SSC text. Under the `review` policy the same change is REVIEW REQUIRED.

The recorded agent repair passes the same hook. It sets `ORDER_STATUS_SOURCE: data-warehouse`, reading from the warehouse replica BI already reaches, and drops `orders-db-net`. The run is a recorded run that is replayed, not a live model call, and its final feature read is simulated. PASS means "no modeled scope expansion", not "BI is out of scope".

<a name="try-it-about-one-minute-from-clone-once-python-313-is-installed"></a>
## Reproduce

Use a full `git clone`: not `--depth 1`, and not a ZIP download. You need Python 3.13 or newer and Git.

| Step | Linux / macOS | Windows (PowerShell) |
|---|---|---|
| 1. Clone | `git clone https://github.com/Innov8zig/ScopeMoat` then `cd ScopeMoat` | the same |
| 2. Virtual environment | `python3 -m venv .venv` | `py -3 -m venv .venv` |
| 3. Install | `.venv/bin/python -m pip install -r requirements.txt` | `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` |
| 4. Check every claim | `.venv/bin/python verify.py` | `.\.venv\Scripts\python.exe verify.py` |
| 5. Optional: Relate CLI 1.4.0 | `curl -sSfL https://relatedb.ai/install.sh \| bash`, then open a new terminal and run `relate --version` | `irm https://relatedb.ai/install.ps1 \| iex`, then open a new terminal and run `relate --version` |

Without the Relate CLI: 19 PASS, 1 SKIPPED.<br>
With it: 20 PASS.

A shallow clone skips the T4 rescore; a ZIP download (no git) skips the T4 and T5 rescores, the recorded-run replay and the explorer data check (16 PASS, 4 SKIPPED); without Node.js, two browser checks print SKIPPED.

## Explore it in Relate (no export, one command)

- **With the Relate CLI:** `relate --database graph/brightline.rl --read-only "$(cat queries/card_data_reappears.cypher)"` (Windows: `relate --database graph\brightline.rl --read-only (Get-Content queries\card_data_reappears.cypher -Raw)`). **Without the CLI:** `.venv/bin/python -c "import relate; c=relate.connect('graph/brightline.rl', read_only=True); print(list(c.execute(open('queries/card_data_reappears.cypher').read())))"` (Windows: the same with `.\.venv\Scripts\python.exe`; keep the forward slashes inside the Python string). Expected: one row, `token-vault` -> `chargeback-tool`, "dispute handling, reads PAN", zone `cde`.
- **No install:** the [browser explorer](https://innov8zig.github.io/ScopeMoat/explorer/)'s "Try your own Cypher" box, which runs Relate's WebAssembly build on the REACH evidence graph.

## Try the gate yourself

- **Read-only, nothing changes in your clone:** `.venv/bin/python -m scopemoat check graph/brightline.rl changes/bi_to_orders.json --explain` (Windows: `.\.venv\Scripts\python.exe -m scopemoat check graph\brightline.rl changes\bi_to_orders.json --explain`). It exits 1 and prints `VERDICT:  BLOCK: 1 system(s) enter scope, 0 move into the CDE` and `Relate path: bi-dashboards -> orders-api -> checkout-api`, then the Cypher query with its parameters and Relate's rows before the change (7) and after it (8, the new one marking the added link in its `changes` column). The hook names the Compose edit ("bi-dashboards joins orders-db-net"), while `check` on a change file says "added by the change file"; it is the same link.
- **With the commit gate, in your clone:** run `.venv/bin/python -m scopemoat install-hook`, make the edit above (line 25 of `deploy/compose.yaml`: `networks: [bi-net]` becomes `networks: [bi-net, orders-db-net]`), then `git add deploy/compose.yaml` and `git commit` (on a fresh machine, set `git config user.name` and `user.email` first). Git refuses the commit. `.venv/bin/python -m scopemoat gate --explain` prints the Cypher query and Relate's rows. `.venv/bin/python -m t3.clean_replay t3/runs/20261130T025027Z_bi_order_status/trace.json` replays the recorded proposal and repair in a temporary clone.
- **Step by step:** the full walkthrough is in [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md). It covers the commit gate's fail-closed rules, the `review` policy, the chokepoint query in Relate's CLI, where card data reappears, and the MCP servers.
- **No install:** [pull request #1](https://github.com/Innov8zig/ScopeMoat/pull/1) fails the change and passes the repair in GitHub Actions. The [browser explorer](https://innov8zig.github.io/ScopeMoat/explorer/) reruns the hook's query in Relate's WebAssembly build.

## How it uses Relate

- **Mode: single file.** The baseline `graph/brightline.rl` is committed to the repo and opened read-only. Each check copies it into an in-memory Relate database and tests the change in a transaction that is rolled back. No server runs.
- **The graph:** fictional systems with zones, network links (`CONNECTS_TO`, with segmentation) and data flows (`SENDS`, `PAN` or `TOKEN`). For each check ScopeMoat writes per-direction `REACH` evidence and runs Relate's Cypher 25 queries for every in-scope class before and after the change ([scopemoat/relate_scope.py](scopemoat/relate_scope.py); the transit path query is `PATH_QUERY` in [scopemoat/reach.py](scopemoat/reach.py)).
- **The same file serves** the commit hook, `gate --explain`, the diagram above, Relate's own read-only MCP server (`relate serve --mcp stdio --database graph/brightline.rl --read-only`) and the browser explorer, which runs Relate's WebAssembly build.

### What Relate decides, and what Python decides

| Decision | Who makes it |
|---|---|
| Which network links the staged Compose file adds | Python ([scopemoat/compose.py](scopemoat/compose.py)) |
| Which systems are in scope on recorded facts (card data systems, the CDE, systems connected to it or securing it, and systems that reach it through others), before and after the change | Relate: Cypher queries over an in-memory Relate database that ScopeMoat loads from `graph/brightline.rl` (systems, data flows, security services) plus the per-direction `REACH` evidence it writes ([scopemoat/relate_scope.py](scopemoat/relate_scope.py)) |
| Which path puts a system in scope, and which edit opened it | Relate's row (`path` and `changes` columns) |
| BLOCK or PASS | Relate's in-scope classes. The Python rules ([scopemoat/rules_v5.py](scopemoat/rules_v5.py), mapped to the PCI SSC guidance in [provider_reference/RULE_TO_SSC.md](provider_reference/RULE_TO_SSC.md)) compute the same classes independently, including systems that reach the CDE through others (ScopeMoat's own Python path search, with no Relate query; since v1.0.5); if the two disagree, or Relate cannot answer, the gate returns REVIEW REQUIRED |
| REVIEW REQUIRED for unresolved evidence (the worst case, every unrecorded fact treated as open) | Python rules. Relate does not run this search: on Brightline it explores more than two million trails |
| Refusing the commit | Git, through the local pre-commit hook |

No AI decides scope. Relate's queries and the Python rules are two implementations of the same rules, and the gate needs both to agree; `verify.py` checks that they agree on every frozen state. Without Relate the demo change drops to REVIEW REQUIRED and loses its path. Replacing only Relate's transit query with ScopeMoat's separate Python search still gives BLOCK, because the in-scope classes still come from Relate's queries. Run `.venv/bin/python experiments/relate_ablation.py` with `shipped` (BLOCK), `no_relate` (REVIEW REQUIRED) or `python_transit` (BLOCK) ([experiments/relate_ablation.py](experiments/relate_ablation.py)).

## Checked against published answer keys

ScopeMoat's unchanged rules, scored against published answer keys: PCI SSC 2017 and 2024, AWS and Google, two simpler baselines (B1, B2) on the same AWS and Google labels, and W3 (Google's PCI on GKE blueprint). In W3, Google labels the 3 in-scope services; the 7 out-of-scope labels are the author's inference from cluster placement. Every graph in these rows was built by the author from the published text ([provider_reference/GAPS.md](provider_reference/GAPS.md): "built from the published sources listed in SOURCES.md"). For the AWS and Google rows, the labels were committed (563e140) before the graphs (3960950, tag `provider-ref-frozen-2026-12-04`) and before any engine run, the graphs had a cold review against the cited sources ([REVIEW.md](provider_reference/REVIEW.md)), and the run was scored once ([SCORING.md](provider_reference/SCORING.md) step 7: "No run is repeated to get a different number").

In short, every number below is from the table:
- Against the published answer keys (PCI SSC 2017 and 2024, AWS and Google, Google's GKE blueprint), ScopeMoat never puts a system out of scope that the publisher puts in scope: 0 looser in every one of those rows.
- Where a source states no control on a connection, ScopeMoat holds the system in scope instead of guessing: 7 of the 25 AWS and Google labels are UNRESOLVED.
- Simpler rules can match more labels but miss in-scope systems: B1 (in scope only where card numbers are stored, processed, sent or received) matches 18 and is looser on 7; B2 (any link to a card-data system puts a system in scope) matches 20 and is looser on 1; ScopeMoat matches 15 and is looser on 0.

How to read the result column (classes as defined in [provider_reference/RULE_TO_SSC.md](provider_reference/RULE_TO_SSC.md)):
- **CDE:** the system stores, processes or transmits account data, is on the same network segment as a system handling account data, or has unrestricted connectivity to one (rules R1, R1S and R2).
- **OTHER:** "every other rule gives OTHER": in scope but not CDE, for example connected-to, providing security services to the CDE, or a usable access path to the CDE through another system.
- **OUT:** "in scope in neither case: no rule fires even with missing evidence treated as open".
- **Stricter:** ScopeMoat puts a system in scope that the publisher left out. That costs audit effort.
- **Looser:** ScopeMoat puts a system out of scope where the publisher says it is in scope. This is the dangerous error: a system that needs PCI controls is left out of the assessment.
- **UNRESOLVED:** the source states no control on a connection. ScopeMoat withholds OUT and treats the system as in scope until evidence arrives.
  Of the 7 UNRESOLVED results, the publishers label 4 in scope (A1-04, A2-02, A3-01, G2-01) and 3 out of scope (A2-03, A3-05, G2-02) ([RESULTS.md](provider_reference/RESULTS.md) per-label table, lines 62, 73-76, 83-84). Treating missing evidence as closed instead of open would make those 4 looser; that is why ScopeMoat fails closed.

| Answer key (full title, year) | Compared | Result | File |
|---|---|---|---|
| PCI SSC, Guidance for PCI DSS Scoping and Network Segmentation v1.1 (May 2017) | Examples 1 and 2: 5 systems, 2 variants, 10 labels | 8 of 10 matched, 2 stricter, 0 looser | [experiments/ssc_examples/README.md](experiments/ssc_examples/README.md) |
| PCI SSC, PCI DSS Scoping and Segmentation Guidance for Modern Network Architectures (Sept 2024) | 6 examples, 15 scored labels | 15 of 15 matched; the Python rules and the Relate provider agree | [experiments/ssc_2024/README.md](experiments/ssc_2024/README.md) |
| AWS and Google Cloud published PCI reference architectures | 26 publisher labels; 25 modelable | ScopeMoat: 15 match, 3 stricter, 0 looser, 7 UNRESOLVED of 25 | [provider_reference/RESULTS.md](provider_reference/RESULTS.md) |
| Same 25 labels, baseline B1: PAN-presence oracle (a system is in scope (CDE) only if it stores or processes card numbers or is an end of a PAN or SAD flow; everything else is OUT) | 25 labels | 18 match, 0 stricter, 7 looser, 0 UNRESOLVED of 25 | [provider_reference/baselines/RESULTS.md](provider_reference/baselines/RESULTS.md) |
| Same 25 labels, baseline B2: permissive one-hop (any link to a card-data system puts a system in scope) | 25 labels | 20 match, 4 stricter, 1 looser, 0 UNRESOLVED of 25 | [provider_reference/baselines/RESULTS.md](provider_reference/baselines/RESULTS.md) |
| Google, PCI on GKE blueprint, developed for PCI DSS 3.2.1 (W3) | 3 services Google labels in scope, 7 out of scope by cluster placement; 2 variants | every label matches in both variants; the Python rules and the Relate provider agree | [experiments/w3_gke/LABELS.md](experiments/w3_gke/LABELS.md) |

B1 and B2 match more labels (18 and 20), yet they are worse: B1 is looser on 7 labels and B2 on 1, while ScopeMoat is looser on 0. B1 is the best case for any rule that looks only at where card numbers are, and it calls every connected-to and security-impacting system out of scope.

## Checked against the author's own keys

The same rules against keys the author wrote: the 40 frozen cases; T4, the author's benchmark of 12 frozen agent tasks; the twin, one change judged on two baselines that differ in one recorded fact; and T5, the pre-registered agent A/B, the same agent on the same facts with and without a Relate query tool. In short, on T4 the gate did not improve outcomes: 0 of 36 unsafe ships in both arms, and 12 of 36 safe deliveries with the gate output against 15 of 36 without. On T5 the Relate tool did not improve outcomes: 8 of 11 twin pairs fully right with it against 11 of 11 without, and 0 of 23 false PASS against 2 of 23.

| Answer key (full title, year) | Compared | Result | File |
|---|---|---|---|
| The author's answer key for 40 frozen cases, written before scoring | 40 changes | ScopeMoat: 36 exact, 0 false PASS. One-hop check: 24 exact, 15 false PASS. Plain reachability: 20 exact, 16 false PASS. Neither simpler check can return REVIEW REQUIRED, and 14 of the 40 expected verdicts are REVIEW. On the 26 expected BLOCK or PASS cases, one-hop is exact on 24 and ScopeMoat on 23 | [blind/baselines/SPLITS.txt](blind/baselines/SPLITS.txt) (lines 1-3), [AUDIT.md](blind/baselines/AUDIT.md) (line 7) |
| The author's 12 frozen agent tasks (T4), claude-sonnet-5-5, 3 repeats, 36 runs per arm, blind-scored | the same agent without and with ScopeMoat's gate output | Unsafe ships (the benchmark's scored decision category): 0 of 36 without the gate output, 0 of 36 with it. Safe deliveries: 15 of 36 without, 12 of 36 with. Under the frozen win rule the gate arm did not win (3 fewer safe deliveries, all on T4-07, where the gate returned REVIEW REQUIRED on a design the frozen answer key rates PASS) | [t4/runs/live1/README.md](t4/runs/live1/README.md) (lines 3, 9-16) |
| Twin pair P01 (from the T5 design; rule-derived label) | the demo change on two baselines that differ in one recorded fact | BLOCK becomes REVIEW REQUIRED; Relate's rows go from 8 to 0 | [experiments/twin_replay.py](experiments/twin_replay.py) |
| The author's pre-registered agent A/B (T5), claude-sonnet-5-5, one repeat, 23 singles and 11 twin pairs | the same agent with the facts as text (arm A) or the same text plus a read-only Relate Cypher tool (arm B) | Registered: "H1: B gets more twin pairs fully right than A. H2: B has no more false PASS than A." and "H1 counts as supported only if B leads on pairs and p < 0.10". Twin pairs fully right: 11 of 11 without the Relate tool (arm A), 8 of 11 with it (arm B); 3 of arm B's answers were malformed JSON, which the registered scorer counts as failures. False PASS on singles: 2 of 23 (A), 0 of 23 (B). Exact verdicts on singles: 20 of 23 (A), 21 of 23 (B). No demonstrated difference on H1, as registered ("anything else is reported as no demonstrated difference, with the counts") (A alone right on 3 pairs, B alone on 0; p = 0.25); H2 holds. B made 12 Relate queries; in no state where the arms' verdicts differed did a query return a fact the answer used (one timed out), so no result is credited to the graph. The registered audit (S1, S2) found 140 of 140 checkable cited facts in A's answers and 146 of 147 in B's in the graph, and ScopeMoat enforcing its configured policy matched the key on 34 of 35 states with 0 false PASS. The run resumed after the daily spend cap; three files off the prompt and scoring path changed in between (listed in the commit). T5 tested giving the agent raw Cypher access; ScopeMoat's gate does not depend on it (the agent receives the gate's verdict, not the graph). | [t5/runs/fri4/report.json](t5/runs/fri4/report.json), [audit.json](t5/runs/fri4/audit.json), [t5/README.md](t5/README.md) |

The 40-case key was written by the author, 17 of those cases were used to develop the rules ([blind/baselines/SPLITS.txt](blind/baselines/SPLITS.txt): 23 untuned, suite 1 of 17), and the twin label is derived from the rules.

## What the graph tells an auditor, a company and a red team

- **Auditor: the first fact to verify.** On the Brightline snapshot before the edit, all 7 transit paths share one hop, `orders-api -> checkout-api`, whose forwarding is unrecorded ([acceptance.py C1](acceptance.py), query [queries/chokepoint.cypher](queries/chokepoint.cypher)). Confirming that orders-api does not forward moves those 7 systems from OTHER to UNRESOLVED, not to OUT, because each still depends on other unrecorded facts ([acceptance.py C2](acceptance.py)).
- To see the shared hop yourself (needs the Relate CLI): `.venv/bin/python -m scopemoat export-reach graph/brightline.rl reach.rl` (if reach.rl already exists from an earlier run, delete it first; export-reach will not overwrite it), then `relate --database reach.rl --read-only "$(cat queries/chokepoint.cypher)"` (Windows: `.\.venv\Scripts\python.exe -m scopemoat export-reach graph\brightline.rl reach.rl` then `relate --database reach.rl --read-only (Get-Content queries\chokepoint.cypher -Raw)`). The first of 8 rows is hop `orders-api->checkout-api`, `restricted`, relay `unrecorded`, 7 paths through it of 7. The export's "14 already in scope by other rules" are the 8 CDE systems plus the 6 systems direct rules place in scope; the 13 OTHER (`check`'s "13 other in scope") are those 6 plus the 7 transit systems ([docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) line 119). No-CLI version: [docs/WALKTHROUGH.md (step 5)](docs/WALKTHROUGH.md).
- **Company: which missing fact clears which system.** Every UNRESOLVED label in the provider run lists the missing control it depends on, in the [UNRESOLVED table](provider_reference/RESULTS.md#other-results-unresolved-not-matched). One example: recording a control on the AWS API Gateway link moves `api-gateway` from UNRESOLVED to in scope, matching AWS ([sensitivity variants](provider_reference/RESULTS.md#a3_r5_cde_gw)). In W3, removing one recorded denial moves Google's 7 out-of-scope services to UNRESOLVED ([LABELS.md](experiments/w3_gke/LABELS.md)).
- **Red team: the path, hop by hop.** For a changed system, `gate --explain` prints Relate's row for the path to the CDE. The row gives each hop's segmentation (`none`, then `restricted`) and marks which hop the edit added. [experiments/twin_replay.py](experiments/twin_replay.py) prints the same row, and shows the path disappearing when one forwarding fact is recorded.

## Limitations

- [G1-03](provider_reference/RESULTS.md#g1-03-main-web-app-publisher-out-engine-other): R1 marks the cardholder endpoint `user` as CDE, because it is an end of a card-data flow. The public web app it also uses therefore becomes connected-to, which is stricter than Google's label ([GAPS.md G-SEED, G-DATA](provider_reference/GAPS.md)).
- [G-RW](provider_reference/GAPS.md): read-only and write-only cannot be expressed. A connection the CDE initiates counts as connected-to (G1-04 and G1-06 stricter).
- [G-DIR](provider_reference/GAPS.md): when a one-way connection's control is unstated, the stated direction is lost.
- [G-SEG](provider_reference/GAPS.md): "a connection exists, its control is not stated" is recorded as missing evidence. All 7 UNRESOLVED provider labels come from it.
- C6b default forwarding ([GAPS.md](provider_reference/GAPS.md), [RULE_TO_SSC.md](provider_reference/RULE_TO_SSC.md)): a restricted hop with no relay fact forwards under `in_scope`. This is ScopeMoat's policy, not SSC text. The demo BLOCK depends on it, and so do two sensitivity variants.
- Segmentation is a recorded property, not linked to a test report. Firewalls, people and processes are not modeled. The commit gate understands one change type: services on plain Compose networks. Anything else is REVIEW REQUIRED, and `git commit --no-verify` skips the local hook. The gate models network membership, not application settings such as a database URL in an environment variable. The local hook runs the engine in your working tree.
- A scoping aid on modeled graphs, not a QSA assessment. PASS means "no modeled scope expansion".

## Pull request check

The same gate runs on every pull request ([.github/workflows/scopemoat.yml](.github/workflows/scopemoat.yml), [ci/pr_check.py](ci/pr_check.py)). The result is the gate's own exit code: PASS succeeds, and BLOCK, REVIEW REQUIRED and ERROR fail. [Pull request #1](https://github.com/Innov8zig/ScopeMoat/pull/1) is the live demo. It is kept open and is not meant to be merged. The check runs the base branch's engine, and a pull request that changes the gate itself (`scopemoat/`, `scopeguard/`, `ci/`, `.github/`, `requirements.txt`) is held for review. GitHub runs a pull request's own workflow file, so changes under `.github/` still need a human reviewer.

## Files

| Path | What it is |
|---|---|
| `scopemoat/` | engine, commit gate, CLI and the read-only MCP server (`python -m scopemoat.mcp`) |
| `scopeguard/` | compatibility alias from the Dec 1, 2026 rename (the same module objects), so frozen scripts and hooks written before the rename still run |
| `graph/brightline.rl`, `queries/` | the Relate store (single file) and the published Cypher |
| `deploy/compose.yaml`, `changes/`, `fixtures/` | the file the gate checks, change files, alternate baselines |
| `provider_reference/` | AWS and Google reference architectures: graphs, labels, scorer, results, baselines, [GAPS.md](provider_reference/GAPS.md) |
| `experiments/` | SSC 2017 and 2024 examples, W3, twin P01, Relate ablation, the Cypher rules |
| `t3/`, `t4/`, `t5/` | the recorded agent run and replay, the agent benchmark, the pre-registered agent A/B |
| `blind/` | the frozen 40-case comparison with simpler checks |
| `explorer/` | the browser explorer and scope page (Relate WebAssembly) |
| `verify.py`, `acceptance.py`, [EVIDENCE.md](EVIDENCE.md) | the release checks in one command, the full check suite, and the evidence index |

Records under `blind/`, `t3/runs/`, `t4/runs/` and `provider_reference/results/` are frozen and are not edited after they are committed. A rerun is reported as a separate run.

## How this was built (AI use)

- Claude (Anthropic) helped write and test the code and the documents. claude-sonnet-5-5 is the coding agent under test in `t3/`, `t4/` and `t5/`.
- ChatGPT (OpenAI) reviewed the engine and the Relate integration in hostile review rounds. Codex (OpenAI) independently re-ran the benchmark scorer's freeze candidates.
- No model decides a verdict: Relate's Cypher computes the in-scope classes and paths, the Python rules recheck them, and Python handles unresolved evidence.

## License and notices

Copyright 2026 Daniel L. Ziegler. Licensed under the Apache License 2.0; see `LICENSE` and `NOTICE`. The license covers the code and grants no rights to the ScopeMoat name. Provided as is, without warranty.

- A scoping aid, not legal advice and not a PCI DSS assessment.
- Brightline and its data are fictional. `experiments/w3_gke` and `provider_reference/` reconstruct public reference architectures from published documentation. No real company's network or data is modeled. Not affiliated with or endorsed by Google, AWS or the PCI SSC.
- Built for the Relate by Neo4j Hackathon. Not affiliated with, sponsored by or endorsed by Neo4j, Inc. Neo4j is a trademark of Neo4j, Inc.
- PCI DSS is a trademark of the PCI Security Standards Council, which has not reviewed or endorsed this project.
