# ScopeMoat

ScopeMoat keeps AI coding agents from silently expanding your PCI DSS scope.

Who it is for: a platform engineer at a merchant or payment company whose team, and whose coding agents, edit deployment files. One extra network on one service can pull that service into PCI DSS scope. Once it is in scope, it carries PCI DSS requirements and gets assessed. ScopeMoat runs as a Git pre-commit hook: it enforces its configured policy by refusing that commit, and shows the potential path the edit opened under that policy.

On the demo change below, a one-hop check and a plain reachability check both pass it; ScopeMoat's default policy blocks it, because the edit opens a potential path to checkout across a restricted hop that the default policy treats as traversable, and Relate's query finds that path. Under the stricter `review` policy the same change is REVIEW REQUIRED, naming the one fact to verify. Across 40 frozen cases with an answer key the entrant wrote before scoring, ScopeMoat passed none of the changes the key blocks or holds for review; a one-hop check passed 15 and plain reachability 16. The trade: three over-cautious REVIEWs ([details](#compared-with-simpler-checks)). No install: see it in a real pull request, [#1](https://github.com/Innov8zig/ScopeMoat/pull/1), where the same gate fails the proposed change with the potential path and the fact to verify, and passes the repair pushed to the same pull request; or open the [browser explorer](https://innov8zig.github.io/ScopeMoat/explorer/), where Relate's WebAssembly build runs the hook's own query. The demo video is linked from the Devpost page.

## For judges: three ways in, shortest first

1. One click: [pull request #1](https://github.com/Innov8zig/ScopeMoat/pull/1). The GitHub Actions check fails the proposed change with the potential path, the edit that opened it and the fact to verify, then passes the repair pushed to the same pull request.
2. No install: the [browser explorer](https://innov8zig.github.io/ScopeMoat/explorer/) reruns the hook's Cypher in Relate's WebAssembly build and checks every row against the engine. Try your own query in its "Try your own Cypher" box. Its [scope page](https://innov8zig.github.io/ScopeMoat/explorer/scope.html) goes further: Relate computes every in-scope class in your browser, for Brightline and for the Google blueprint reconstruction, and matches the Python rules.
3. About a minute from clone: [Try it](#try-it-about-one-minute-from-clone-once-python-313-is-installed), steps 1 to 3 (Git refuses the edit, the query behind it, the recorded repair passes), then steps 4 to 6 for the graph questions. `python verify.py` re-checks every published claim.

Contents: [The one change that matters](#the-one-change-that-matters) · [How it uses Relate](#how-it-uses-relate) · [Try it](#try-it-about-one-minute-from-clone-once-python-313-is-installed) · [What Relate decides](#what-relate-decides-and-what-python-decides) · [Evidence](#evidence-with-both-outcomes) · [Pull request check](#pull-request-check-github-actions) · [Scoping rules](#scoping-rules) · [Limitations](#limitations) · [Beyond Brightline](#beyond-brightline-googles-pci-on-gke-blueprint) · [Benchmark](#benchmark) · [Compared with simpler checks](#compared-with-simpler-checks) · [Repository map](#repository-notes)

## The one change that matters

Brightline (a fictional retailer) runs this `deploy/compose.yaml`. A teammate wants the BI dashboards to read order status, so they add one network to one service:

```diff
   bi-dashboards:
     image: brightline/bi:5.3
-    networks: [bi-net]
+    networks: [bi-net, orders-db-net]
```

Joining `orders-db-net` gives BI an open link to `orders-api`. `orders-api` already has a restricted link with `checkout-api`, which handles card data. The only recorded flow on that link sends tokens from `checkout-api` to `orders-api`. Whether `orders-api` can relay BI-originated traffic to `checkout-api` is not recorded, and the token flow alone does not show the link is one-way. ScopeMoat's default policy, printed in the hook output as `restricted_hops=in_scope`, treats an unverified restricted hop as potentially traversable. That is a conservative choice of ScopeMoat's, not a PCI Security Standards Council (PCI SSC) rule. Under that policy the edit creates a potential path from BI to checkout, and BI becomes a connected-to system, in modeled PCI DSS scope.

```mermaid
---
title: "deploy/compose.yaml: staged change vs HEAD"
---
flowchart LR
  n0["bi-dashboards<br/>enters scope"]
  n1["orders-api"]
  n2["checkout-api<br/>CDE"]
  n0 -->|"NEW, open: bi-dashboards joins orders-db-net"| n1
  n1 -->|"restricted"| n2
  style n0 fill:#fff3c4
  style n2 fill:#ffd7d7,stroke:#d62728
  linkStyle 0 stroke:#d62728,stroke-width:3px
```

The picture is drawn from Relate's query rows for this exact staged change (`gate --picture`): the potential path under the default policy. Red edge: the link the edit added. Red outline: card data environment (CDE).

The graph also answers the reviewer's next question. All 7 eligible transit paths the query returns on the pre-edit snapshot under the default policy, and BI's new one, cross the same restricted hop, `orders-api -> checkout-api`. Whether orders-api forwards other systems' traffic there is the one unrecorded fact that decides whether those systems are confirmed in scope (confirming that it does not clears none of them on its own), so it is the first fact to verify (step 5, run with Relate's own CLI).

## How it uses Relate

- Use case: a payment team's deployment change, often written by an AI coding agent, can pull a service into PCI DSS scope. The relationships that matter are network links (and their segmentation) and card data flows between systems, followed across several hops to the cardholder data environment.
- Mode: single file. The baseline is `graph/brightline.rl`, committed to this repo and opened read-only. Each check copies it into an in-memory Relate database and tests the candidate change in a rolled-back transaction.
- Why this mode: the baseline is a reviewed artifact that belongs in Git next to the Compose file it judges. One file is easy to pin by hash (`acceptance.py` checks it never changes), easy for a judge to open with the Relate CLI, and needs no server. The in-memory copy lets every commit ask "what if" without touching the baseline.
- What the graph models: 30 fictional systems at Brightline Outfitters with their zones, network links (`CONNECTS_TO`, with segmentation `none` for an open link, `restricted` or `validated`) and data flows (`SENDS`, with `PAN` or `TOKEN`). For each check ScopeMoat writes per-direction `REACH` evidence into the copy and runs one Cypher 25 quantified path query before and after the change.
- What Relate answers: the potential path under the configured policy and the edit that opened it (steps 1 and 2), the hop every transit path shares (step 5) and where full card numbers reappear (step 6), the last two in Relate's own CLI.

## Try it: about one minute from clone (once Python 3.13 is installed)

Clone into an empty folder. Windows PowerShell (5.1 has no `&&`, so one command per line; tested on Windows 11):

```
git clone https://github.com/Innov8zig/ScopeMoat
cd ScopeMoat
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scopemoat install-hook
```

macOS or Linux (Python 3.13+, Git; Linux tested, macOS untested):

On macOS the built-in `python3` is usually older than 3.13. Install 3.13 from python.org or with `brew install python@3.13`, then use `python3.13` in place of `python3` in the venv line below.

```
git clone https://github.com/Innov8zig/ScopeMoat && cd ScopeMoat
python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m scopemoat install-hook
```

The steps below show the macOS and Linux form. On Windows, use `.\.venv\Scripts\python.exe` wherever they say `.venv/bin/python`, and run each command on its own line.

1. Make the edit and try to commit it:

```
.venv/bin/python -c "p='deploy/compose.yaml'; s=open(p).read(); open(p,'w').write(s.replace('networks: [bi-net]\n','networks: [bi-net, orders-db-net]\n'))"
git add deploy/compose.yaml
git -c user.name=judge -c user.email=judge@example.com commit -m "BI reads order status"
```

Git refuses the commit: the hook enforces ScopeMoat's configured policy. The hook also lists a second new link, `bi-dashboards -- orders-db`. It opens no new path: `orders-db` already reached the CDE before the edit, and the output says so. Expected output (excerpt):

```
VERDICT:  BLOCK: 1 system(s) enter scope, 0 move into the CDE
Enters scope:
  [R4R] bi-dashboards (other in scope): reaches CDE through a system with restricted CDE access (bi-dashboards -> orders-api -> checkout-api)
Relate path: bi-dashboards -> orders-api -> checkout-api  (Cypher on the Relate copy of the baseline with the change applied; no such path before the change)
Opened by:   bi-dashboards joins orders-db-net (new link bi-dashboards -- orders-api)
Commit blocked by ScopeMoat (exit 1). Fix the change or ask for human review.
```

ScopeMoat's default policy blocks this change because it treats the restricted hop from orders-api to checkout-api as potentially traversable. The only recorded flow sends tokens from checkout-api to orders-api. Whether orders-api can relay BI-originated traffic to checkout-api is unverified. Step 4 runs the same change under the `review` policy, which presumes nothing about that hop.

Labels in the output: `[R4R]` and the other R codes are rule IDs from [Scoping rules](#scoping-rules) (R4R: reaches the CDE through a system whose own CDE access is restricted). `[RD]` marks a REVIEW REQUIRED result that depends on an unresolved fact. "v5" is the version of those rules.

2. See the query the hook just ran, and the row behind the verdict:

```
.venv/bin/python -m scopemoat gate --explain
```

It exits 1 because the staged change is still a BLOCK. It prints the Cypher query and Relate's rows before the change (7 systems reach the CDE through other systems) and after (8). The new row, as printed (keys in alphabetical order):

```
{"changes": [["bi-dashboards", "orders-api"], null], "evidence": ["none", "restricted"], "path": ["bi-dashboards", "orders-api", "checkout-api"], "rels": ["bi-dashboards->orders-api", "orders-api->checkout-api"], "system": "bi-dashboards"}
```

`changes` marks the first hop as the link this edit added. That is where "Opened by" comes from. The query is `PATH_QUERY` in `scopemoat/reach.py`.

3. Undo the edit, then replay the recorded agent repair through the same hook:

```
git restore --staged deploy/compose.yaml
git restore deploy/compose.yaml
.venv/bin/python -m t3.clean_replay t3/runs/20261130T025027Z_bi_order_status/trace.json
```

This is a release replay of a recorded agent run (claude-sonnet-5-5, Nov 29, 2026 PT), not a live model call. It runs in a temporary clean checkout, so your own repository gets no new commit. There, the hook refuses the recorded proposal (the same edit plus `ORDER_STATUS_SOURCE: orders-api`) and commits the agent's repair:

```
-      ORDER_STATUS_SOURCE: orders-api
-    networks: [bi-net, orders-db-net]
+      ORDER_STATUS_SOURCE: data-warehouse
+    networks: [bi-net]
```

The repair reads order status from the warehouse replica that BI already reaches, instead of joining the orders network. BI returns to its pre-edit class, UNRESOLVED: an open question about forwarding on its existing warehouse route, explained in step 4. The hook therefore passes the repair as no modeled scope expansion. A simulated feature check confirms BI still does its job: `simulated read: bi-dashboards -> data-warehouse -> orders-db: order 1001 is 'shipped' (seeded 'shipped') (simulated, not a container run)`. The replay ends with nine `[PASS]` checks: refused, accepted, the feature read, an unchanged tree, every verdict from the committed engine, and four claim checks (the exact path, the exact opening edit, BLOCK then PASS, the warehouse source). The replay prints the verdicts, not BI's class; acceptance check C3 pins the class.

Windows (PowerShell): use `py -3 -m venv .venv` and `.\.venv\Scripts\python.exe` in place of `.venv/bin/python` (the step 1 edit is the same Python one-liner). For step 3 use `git restore --staged deploy\compose.yaml; git restore deploy\compose.yaml`.

4. Ask the graph yourself. Relate is an embedded database: `pip install` brought in relate-db 1.4.0, and the hook opens `graph/brightline.rl`, a single file in this repo, in-process and read-only. No server runs. Query the same file with the query in `queries/neighbours.cypher`:

```
.venv/bin/python -c "import relate; c=relate.connect('graph/brightline.rl', read_only=True); [print(r) for r in c.execute(open('queries/neighbours.cypher').read())]"
```

Before the edit, BI's only link is to `data-warehouse` (`link: none` means no segmentation, an open link). `orders-api` has the one `restricted` link into `checkout-api` (zone `cde`).

Why the edit is a BLOCK and the repair a PASS, and what PASS does not claim. Before the edit, BI is already UNRESOLVED, not out of scope. Its warehouse route, bi-dashboards -> data-warehouse -> customer-db -> crm -> orders-api -> checkout-api, crosses open links where nobody has recorded whether traffic is forwarded, so ScopeMoat holds that question open instead of guessing either way. The edit adds a confirmed path and moves BI from UNRESOLVED to OTHER (in scope): that change is the BLOCK. The repair adds no link, so BI stays exactly where it was before the edit. PASS means no modeled scope expansion, not that BI is out of scope; recording the forwarding facts on the warehouse route would settle BI either way. A hop with no relay record is presumed to forward only when it is restricted and the policy is `in_scope`. That presumption is ScopeMoat's conservative default, not PCI SSC guidance: the recorded token flow from checkout-api to orders-api neither shows the link is one-way nor shows that orders-api can relay BI's traffic. The forwarding rule lives in the `WHERE` clause of `PATH_QUERY`, which `gate --explain` prints, and acceptance check C3 pins BI's three classes.

Is that rule tuned to make the demo pass? Run the same change against a store built with the stricter setting, which presumes nothing about restricted hops:

```
.venv/bin/python -m scopemoat build-store review.rl --policy review
.venv/bin/python -m scopemoat check review.rl changes/bi_to_orders.json
```

Expected (exit 2): `REVIEW REQUIRED: 1 system(s) gain access whose effect on the CDE depends on unresolved evidence`, naming one fact: whether orders-api forwards traffic from bi-dashboards on to checkout-api. In plain words, the missing fact is: can orders-api relay BI-originated traffic to checkout-api over the restricted link? The change does not pass under either setting. The setting decides only whether that one unrecorded fact is presumed (BLOCK) or must be established first (REVIEW), and it is the same hop step 5 ranks first. The message's "could go from OUT to OTHER" compares classes on recorded facts alone: on those, BI is out of scope before the edit and in scope after it; counting the unrecorded facts on its warehouse route, it was already UNRESOLVED, as above. The output's "Before: 8 CDE, 6 other in scope" is lower than the 13 in step 1 because this store presumes nothing about restricted hops, so only the six systems placed by direct rules count; its "could also raise 15 system(s)" lists the other systems outside scope that reach BI. `review.rl` is a new, git-ignored file; `graph/brightline.rl` is not touched. Acceptance check C4 pins this result.

5. Which unresolved forwarding fact should a reviewer verify first? Steps 5 and 6 use the Relate CLI 1.4.0: install it first (`curl -sSfL https://relatedb.ai/install.sh | bash`; Windows: `irm https://relatedb.ai/install.ps1 | iex`), open a new terminal, and check `relate --version`. Export the pre-edit Brightline snapshot as a Relate file, then ask Relate's own CLI:

```
.venv/bin/python -m scopemoat export-reach graph/brightline.rl reach.rl
relate --database reach.rl --read-only "$(cat queries/chokepoint.cypher)"
```

Windows: `relate --database reach.rl --read-only (Get-Content queries\chokepoint.cypher -Raw)`; step 6: `relate --database graph\brightline.rl --read-only (Get-Content queries\card_data_reappears.cypher -Raw)`.  `graph/brightline.rl` is not modified, and `reach.rl` is git-ignored.

No Relate CLI? The same query runs through the Python binding you already installed, with the same 8 rows:

```
.venv/bin/python -c "import relate; c=relate.connect('reach.rl', read_only=True); [print(r) for r in c.execute(open('queries/chokepoint.cypher').read())]"
```

The export prints "14 already in scope by other rules": the 8 CDE systems plus the 6 systems direct rules place in scope, which the query skips as transit sources. The 13 OTHER in the what-if below are those 6 plus the 7 transit systems.

During export, ScopeMoat writes the evidence the hook itself uses: for each direction of each link, its segmentation, operation and any recorded forwarding; which systems are CDE; and which systems other rules already place in scope, so they are not counted as transit sources. When you run the query, Relate finds every transit path over that evidence (2 to 31 hops) and the directed hop the paths share. Expected: 8 rows. In a terminal the Relate CLI 1.4.0 prints a table; the first row (columns trimmed):

```
| hop                        | seg          | relay        | source_systems | paths_through | total_paths | sources                                                                                      |
| "orders-api->checkout-api" | "restricted" | "unrecorded" | 7              | 7             | 7           | ["crm", "customer-db", "erp", "fraud-scoring", "fulfillment", "orders-db", "refund-service"] |
```

When its output is piped, the CLI prints one JSON object per row instead.

The other 7 rows are each source system's own first hop into orders-api, one path each. All 7 eligible transit paths this query returns on the pre-edit snapshot under the default policy cross the shared hop. After the BI edit there are 8 (step 2), and BI's path crosses the same hop.

Then ask what one fact there would change, using ScopeMoat's classifier on the same snapshot:

```
.venv/bin/python -m scopemoat chokepoints graph/brightline.rl --what-if-no-forward "orders-api->checkout-api"
```

Expected output: the same top hop, then the class of every system that changes. If a reviewer confirmed that orders-api does not forward other systems' traffic into checkout-api:

| System | Before | After |
|---|---|---|
| crm | OTHER | UNRESOLVED |
| customer-db | OTHER | UNRESOLVED |
| erp | OTHER | UNRESOLVED |
| fraud-scoring | OTHER | UNRESOLVED |
| fulfillment | OTHER | UNRESOLVED |
| orders-db | OTHER | UNRESOLVED |
| refund-service | OTHER | UNRESOLVED |
| orders-api | OTHER | OTHER (unchanged) |

Totals: OTHER 13 to 6, UNRESOLVED 9 to 16, CDE 8 to 8, OUT 0 to 0. The seven are not cleared. They are no longer confirmed in scope, but each still depends on other forwarding facts nobody has recorded, so the hook would hold them for review. orders-api stays in scope because its own restricted link to checkout-api is a direct connection, not transit. The fact goes only into a throwaway in-memory copy; the store and the gate's verdicts are unchanged.

6. Ask the same graph a second question: after checkout, where does full card data reappear?

```
relate --database graph/brightline.rl --read-only "$(cat queries/card_data_reappears.cypher)"
```

Expected: one row. In a terminal the CLI prints it as a table with the columns `vault`, `reappears_in`, `role` and `zone`; piped, it prints:

```
{"vault":"token-vault","reappears_in":"chargeback-tool","role":"dispute handling, reads PAN","zone":"cde"}
```

No Relate CLI? `.venv/bin/python -c "import relate; c=relate.connect('graph/brightline.rl', read_only=True); [print(r) for r in c.execute(open('queries/card_data_reappears.cypher').read())]"` prints the same row.
 Checkout sends the card number to the vault, and the vault returns a token to checkout, which passes tokens on. On the recorded flows, the full number leaves the vault again in exactly one: dispute handling. The query reads recorded data flows; it does not discover undocumented ones. ScopeMoat already classifies chargeback-tool as CDE (rule R1: it stores card data). This query reads the stored graph directly, with no ScopeMoat code involved.

## What Relate decides, and what Python decides

The two things only the graph form makes inspectable in this demo: the `changes` column of Relate's row, which names the edit that opened the potential path (the hook's Relate query, printed by `gate --explain` in step 2), and the shared-hop query, which shows that every eligible transit path on the pre-edit snapshot crosses one unrecorded fact (Relate's own CLI, step 5).

| Decision in this demo | Who makes it today |
|---|---|
| Which network links the staged Compose file adds | Python (`scopemoat/compose.py`), from Compose networks shared by two services |
| Which systems reach card data through other systems, over hops that can carry traffic onward, and by which path | Relate: one Cypher 25 query (`PATH_QUERY`, `scopemoat/reach.py`) over the graph in `graph/brightline.rl`, before and after the change |
| Which edit opened the new potential path | Relate's row (`changes` column) |
| That BI entering scope means BLOCK, and the other scoping rules (card data systems, direct connections, security services, missing evidence to REVIEW REQUIRED) | Python rules engine (`scopemoat/rules_v5.py`, mapped to the PCI SSC scoping guidance) |
| Refusing the commit | Git, through the local pre-commit hook (exit 1; `git commit --no-verify` skips it) |

Why the graph matters here: on this exact change, a one-hop check and a plain reachability check both PASS. The BLOCK comes from the default policy's forwarding rule: which hops can carry traffic onward, read from each link's properties, with an unverified restricted hop treated as potentially traversable. Relate holds those properties in a file in the repo and answers the path question in one Cypher query. The same query and the same file serve the commit hook, the `--explain` output, the diagram above and the read-only MCP server. The browser explorer rebuilds the recorded evidence in memory and reruns the hook's query in Relate's WebAssembly build.

What happens without Relate, in two separate experiments on the decisive check (`changes/bi_to_orders.json`, the same new link as the staged edit). Run them with `.venv/bin/python experiments/relate_ablation.py shipped|no_relate|python_transit`:
- Removing Relate changes the shipped verdict. The hook cannot answer the path question, so it returns REVIEW REQUIRED (exit 2) instead of BLOCK. It still refuses the commit, and the path and "Opened by" evidence disappear.
- Substituting ScopeMoat's separate Python search for Relate reproduces BLOCK and the same path for this case, but without the Relate path line or the "Opened by" attribution. That Python search is ScopeMoat's cross-check, and it agrees with Relate on every recorded comparison (`blind/v5/reach_crosscheck.py`: 539 comparisons, 0 membership mismatches).

So without Relate, this change drops to REVIEW REQUIRED and loses its path and its "Opened by" line. Relate supplies the potential path, the edit that opened it and the shared-hop question, as queries a judge can inspect (`gate --explain`), rerun on the same evidence (step 4 in Python, steps 5 and 6 in Relate's own CLI) and extend. Python's separate cross-check reaches the same BLOCK on this case, which is how the path answer is checked, not a second source of it.

A second implementation of the scoping rules, in Cypher. The shipped gate asks Relate only the path question; the other rules run in Python. `experiments/relate_classes.py` computes every in-scope class on recorded facts with Relate queries instead: card data systems, open links to them (CDE), possible links to the CDE and security services (other in scope), then the shipped path query for systems connected through others. `python -m experiments.relate_classes_parity` compares it with the Python rules on 60 graph states: the eight baselines, the state after each of the 40 frozen cases, the demo change, both W3 variants, and nine synthetic security-service states (no shipped fixture records one). All 60 match, and `verify.py` reruns the comparison. Deliberately breaking any one of its queries (dropping the card-data rule, dropping the possible-link rule, widening "open link" to include restricted links, or dropping the security-service rule) makes the comparison fail. It does not change any verdict; the gate still uses the Python rules. One class stays in Python: UNRESOLVED, the systems that would be in scope if every unrecorded fact were open. Relate 1.4.0 answers path patterns by enumerating trails, and on Brightline that worst-case search explores more than two million of them (measured Dec 3, 2026), so it is not asked of Relate.

PASS means "no modeled scope expansion", never "compliant". ScopeMoat is a scoping aid, not a QSA assessment. All Brightline names and data are fictional.

## Evidence, with both outcomes

- Baseline comparison, 40 frozen cases, answer key written by the entrant before scoring. ScopeMoat passed none of the changes the key blocks or holds for review; a one-hop check passed 15 and plain reachability 16. On the 26 clear BLOCK or PASS cases, one-hop matched 24 and ScopeMoat 23 (three over-cautious REVIEWs). 17 of the cases were used to develop the rules. Record: `blind/baselines/`.
- Agent benchmark, 12 frozen tasks, 3 repeats, 36 runs per arm, blind-scored. Unsafe changes accepted: 0 of 36 without ScopeMoat's gate output, 0 of 36 with it. Safe changes delivered: 15 of 36 without, 12 of 36 with. The observed trade-off: in this run neither arm accepted an unsafe change, so the gate output had nothing to prevent, and it cost three safe deliveries, all on one task where the gate asked for review on a design the answer key rates safe. Record: `t4/runs/live1/`.
- Every published claim, one command: `.venv/bin/python verify.py` (expected last line `verify: PASS (0 failed)`). Full comparison table and method: [Compared with simpler checks](#compared-with-simpler-checks). Every result, its frozen record and the command that reproduces it: [EVIDENCE.md](EVIDENCE.md).

## Verify every published claim

`python verify.py` (Windows: `.\.venv\Scripts\python.exe verify.py`) runs each claim's own check with a hard timeout and prints one line per check: the decisive path (BLOCK, exit 1), the recorded agent run's clean replay (9 checks), the REVIEW REQUIRED case (exit 2), the benchmark rescore (byte-identical report), the baseline comparison rerun (identical results), the Cypher implementation of the scoping rules against the Python rules (60 graph states), the explorer data, the browser parity check (skipped if Node.js is not installed), the scope page's data and its browser-build comparison (skipped without Node.js), Relate's own MCP server on the store (skipped if the Relate CLI is not installed), and the Markdown copy of the baseline. No API key, no network, no spend; tracked files stay unchanged. Expected last line: `verify: PASS (0 failed)`.

## Explore it in your browser (no install)

Open https://innov8zig.github.io/ScopeMoat/explorer/ . Relate's WebAssembly build (1.4.0) runs in the tab. Pick the proposed change (BLOCK), the agent's repair (PASS) or the missing-evidence case (REVIEW REQUIRED): the page writes the same REACH evidence the commit gate writes, runs the same Cypher query, and checks every row against the rows relate-db returned to the engine. Click a system to ask Relate what it can reach, or run your own Cypher on the candidate graph. The verdicts shown are the engine's recorded output; the page re-runs the Relate step only, and it replays recorded scenarios rather than judging new edits.

Relate computes the scope, in the browser: https://innov8zig.github.io/ScopeMoat/explorer/scope.html runs the Cypher implementation of the scoping rules (`experiments/relate_classes.py`, its exact query plan) in the same WebAssembly build, on five states: Brightline before and after the proposed change, the segmented variant with the change, and both variants of the Google PCI on GKE blueprint reconstruction. Each state shows what every rule found, every system's class from Relate next to the Python rules' class, and the queries. Unresolved comes from the Python rules, as above. `python -m explorer.build_classes --check` confirms its data matches the engine at your checkout, and `node explorer/classes_parity.mjs` reruns it in Node (expected: `Scope parity: 5/5 states identical to the Python rules`).

Offline, from a clone: `python -m http.server 8000` in the repo, then open http://localhost:8000/explorer/ (a page opened as a local file cannot load WebAssembly).

How it stays honest: `python -m explorer.build_export` records each scenario from the real engine at your checkout (`--check` exits 1 if the committed data is stale), and `node explorer/parity.mjs` runs every recorded state through the same WebAssembly file the page loads (expected: `Parity: 6/6 states identical`). The vendored Relate build is the unmodified `@relate/relate-wasm` 1.4.0 package (Apache-2.0; `relate_bg.wasm` sha256 begins `ea63227921a9`).

## Check candidate repairs with Relate

`.venv/bin/python -m scopemoat suggest graph/brightline.rl --consumer bi-dashboards --candidates orders-api,data-warehouse,token-vault` checks each candidate source you name as "the consumer gets an open link to it" (an existing open link is reused and adds nothing), with the same engine and Relate query as `check`, and never writes the store. It prints `orders-api: BLOCK` with `Relate path: bi-dashboards -> orders-api -> checkout-api`, `data-warehouse: PASS` (existing link), `token-vault: BLOCK` with the engine's rule and reason (`rule R2: unrestricted connectivity to card data system (bi-dashboards -> token-vault)`, plus the R2C findings), then `Adds no modeled scope: data-warehouse`. When no new Relate path drives a verdict, suggest prints the rule and reason instead. suggest does not know which candidate actually serves the data; the operator confirms the candidate can answer the query. Exit codes: 0 when some candidate adds no modeled scope, 1 when none does, 3 on a usage or other error. If the store changes during the run, suggest prints only the ERROR.

## Step by step

Prerequisites: Python 3.13 or 3.14 (any Python that relate-db 1.4.0 publishes a wheel for should work; Windows x64 and macOS ARM64 are tested by the Relate project, an Intel Mac may need a source build); Git for the commit gate (on Windows, Git for Windows supplies the `sh` that runs hooks); optionally the Relate CLI to inspect the store by hand (`irm https://relatedb.ai/install.ps1 | iex` on Windows, `curl -sSfL https://relatedb.ai/install.sh | bash` elsewhere).

### See the decisive path from a change file (no Git needed)

```
.venv/bin/python -m scopemoat check graph/brightline.rl changes/bi_to_orders.json     # Windows: .\.venv\Scripts\python.exe -m scopemoat check graph\brightline.rl changes\bi_to_orders.json
```

Expected (exit 1):

```
VERDICT:  BLOCK: 1 system(s) enter scope, 0 move into the CDE
Relate path: bi-dashboards -> orders-api -> checkout-api  (Cypher on the Relate copy of the baseline with the change applied; no such path before the change)
Opened by:   added by the change file (new link bi-dashboards -- orders-api)
```

This runs the same engine and Relate query on a change file instead of a staged Compose edit, so `Opened by` names the change file. Add `--explain` to see the Cypher query, its parameters and the rows Relate returned; add `--picture path.md` to write the path as a Mermaid diagram.

### Replay the recorded agent repair (from a clone, after installing)

In a recorded agent run (Nov 29, 2026, 6:50 PM PT; the trace is stamped 2026-11-30 UTC), a teammate's change attached the BI dashboards to the orders network, ScopeMoat's prototype blocked it, and a Claude agent repaired it using the warehouse replica documented in the task. This command replays that exact proposal and that exact repair against the commit you have checked out: it clones the repository into a temporary folder, installs the default pre-commit hook, and makes two real `git commit`s.

```
.venv/bin/python -m t3.clean_replay t3/runs/20261130T025027Z_bi_order_status/trace.json     # Windows: .\.venv\Scripts\python.exe -m t3.clean_replay t3\runs\20261130T025027Z_bi_order_status\trace.json
```

Expected (exit 0): the proposal is refused with `BLOCK`, `Relate path: bi-dashboards -> orders-api -> checkout-api` and the staged attachment that opened it; the repair commits with `PASS`; the repair diff switches `ORDER_STATUS_SOURCE` to `data-warehouse` and drops the orders network; the simulated feature read returns order 1001 as `shipped`; nine checks print `[PASS]`: five on the replay itself (including that your checkout's tracked files are unchanged) and four that the output matches the exact claim in `t3/claims/20261130T025027Z_bi_order_status.json` (path, attachment, BLOCK then PASS, warehouse source). A different path or attachment fails the replay even if Git still refuses the change. No git identity is needed (the replay commits in a temporary clone with its own author). The full record goes to `replay_out/` (git-ignored). The feature read is simulated from the compose topology, not a running service.

Every published result, its frozen record and the command that reproduces it are listed in [EVIDENCE.md](EVIDENCE.md).

### When evidence is missing: REVIEW REQUIRED

The same change against `fixtures/t1_segmented.json`, a Brightline variant that records no forwarding facts, cannot be decided on the known facts:

```
.venv/bin/python -m scopemoat check fixtures/t1_segmented.json changes/bi_to_orders.json
```

Expected (exit 2): `REVIEW REQUIRED: 2 system(s) gain access whose effect on the CDE depends on unresolved evidence`. For bi-dashboards the report names the route `bi-dashboards -> orders-api -> log-aggregator -> jump-host` and the two facts an operator has to establish: whether orders-api forwards traffic from bi-dashboards on to log-aggregator, and whether log-aggregator forwards traffic from orders-api on to jump-host. Record what you find in the baseline (a reviewed baseline change) and rerun the check: it decides on recorded facts, never on a guess.

### Ask ScopeMoat before editing (MCP, read-only, advisory)

`python -m scopemoat.mcp` is a stdio MCP server for advisory preflight: an agent can ask ScopeMoat before it edits. It enforces nothing; the pre-commit hook is the enforcement point, and it judges the commit whatever the agent was told. From the repository root:

```
claude mcp add scopemoat -- .venv/bin/python -m scopemoat.mcp      # Windows: claude mcp add scopemoat -- .\.venv\Scripts\python.exe -m scopemoat.mcp
```

Three tools: `check_compose` runs the commit gate's own judge on a proposed `deploy/compose.yaml` (verdict, exit code, Relate's path and the attachment that opened it); `describe_system` returns what the store records about one system (zone, card-data role, links with segmentation, data flows); `query_graph` runs Cypher on the store opened by Relate in read-only mode, so writes are rejected (at most 200 rows). Nothing the server is sent can change `graph/brightline.rl`; acceptance checks M1 to M4 verify this, including a rejected write and an unchanged store hash.

### Relate's own MCP server on the same file

The store is a plain Relate file, so Relate's built-in MCP server can serve it with no ScopeMoat code in between. Step 5 installs the Relate CLI. Then, from the repository root:

```
claude mcp add relate -- relate serve --mcp stdio --database graph/brightline.rl --read-only
```

Relate 1.4.0 offers two tools: `read_cypher` (one read-only Cypher statement, with parameters) and `get_schema` (node labels and their property keys, with inferred types). An agent can ask the published questions in `queries/` itself. `python -m experiments.relate_mcp_probe` starts the server, lists its tools, runs one read, tries one write and checks the store's hash. On Dec 3, 2026, on Windows with Relate 1.4.0, the read returned rows, the write was rejected ("Only MATCH queries are allowed"), and the store's hash was unchanged. This server answers graph questions only; verdicts come from ScopeMoat's server above and from the commit gate.

### The same model as Markdown notes

`graph/brightline-md/` is the baseline as plain Markdown, one note per system, written by Relate's own CLI:

```
relate clone --to-snapshot-format markdown graph/brightline.rl graph/brightline-md
```

Open the folder in Obsidian or any Markdown viewer to read the model as linked notes: zones, roles, card-data flags, network links with their segmentation, and data flows. Relate queries the notes directly, with the same answers as the `.rl` file:

```
relate --database graph/brightline-md --read-only "MATCH (s:System {name: 'checkout-api'})-[r:CONNECTS_TO]-(n) RETURN n.name AS neighbour, r.segmentation AS link ORDER BY neighbour"
```

`python -m experiments.markdown_parity` opens both stores read-only and compares every node, every relationship with its properties, and the answers to the published queries; `verify.py` reruns it. The gate itself reads only `graph/brightline.rl`. A Markdown store is easy to review in a pull request, but a model change still goes through the `.rl` file and the gate.

### From a clone (full experience, including the commit gate)

```
git clone https://github.com/Innov8zig/ScopeMoat.git
cd ScopeMoat
python3 -m venv .venv                                       # Windows: python -m venv .venv (or py -3 -m venv .venv)
.venv/bin/python -m pip install -r requirements.txt        # Windows: .\.venv\Scripts\python.exe -m pip ...
.venv/bin/python demo.py                                   # five verdicts (BLOCK and REVIEW REQUIRED); steps 4-5 read graph/brightline.rl
.venv/bin/python acceptance.py                             # last line: Required: N passed, 0 failed.
.venv/bin/python -m scopemoat install-hook                # then try a risky compose change (below)
```

Expected exit codes: `check` and `gate` return 0 PASS, 1 BLOCK, 2 REVIEW REQUIRED, 3 ERROR. `acceptance.py` returns 0 only when every required check passes.

### From a zip (no git history)

The zip includes `graph/brightline.rl`, so the demo and `check` run as-is. The commit gate needs a git repository with the baseline committed.

Windows PowerShell 5.1 (one command per line; `&&` is not available in 5.1):

```
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe demo.py
.\.venv\Scripts\python.exe -m scopemoat check graph\brightline.rl changes\pan_to_warehouse.json
# expected: exit 1, BLOCK, 6 system(s) enter scope, 2 move into the CDE ($LASTEXITCODE shows the exit code)
git init
git config user.name "Your Name"
git config user.email "you@example.com"
git add -A
git commit -m baseline
.\.venv\Scripts\python.exe -m scopemoat install-hook
```

If `python -m venv` opens the Microsoft Store, install Python from python.org (or use the `py` launcher: `py -3 -m venv .venv`).

macOS / Linux:

```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python demo.py
.venv/bin/python -m scopemoat check graph/brightline.rl changes/pan_to_warehouse.json   # exit 1, BLOCK
git init
git config user.name "Your Name"
git config user.email "you@example.com"
git add -A
git commit -m baseline
.venv/bin/python -m scopemoat install-hook
```

The gate needs the baseline committed first: with no committed `graph/brightline.rl`, every commit is blocked with ERROR.

If `graph/brightline.rl` is missing, rebuild it with `python -m scopemoat build-store`.

## Where the data lives

The Brightline baseline is a single-file Relate store committed to this repo: `graph/brightline.rl`.

- Checks open it read-only, copy it into an in-memory Relate database, and run each what-if there in a rolled-back transaction. The committed file never changes; `acceptance.py` verifies its hash before and after.
- Inspect it with the Relate CLI: `relate --database graph/brightline.rl --read-only "MATCH (s:System) RETURN s.zone AS zone, count(*) AS systems ORDER BY zone"`
- Rebuild it from `scopemoat/environment.py`: `python -m scopemoat build-store --force`
- Brightline's order API receives tokens through a firewall that lets that traffic through, so the link is `restricted`, not `validated`. Under the v5 rules and the default policy the baseline is 8 CDE and 13 other in-scope systems out of 30 on the known facts; more are UNRESOLVED because Brightline records no forwarding evidence. `fixtures/t1_segmented.json` ("Brightline: forwarding evidence incomplete") shows the same company with that link segmented: there a new open link is REVIEW, and the report names the forwarding facts that are not recorded.

### Setup choice: restricted hops

PCI counts systems that reach the CDE through another system, such as a jump server, as connected-to, and its guidance starts from "everything is in scope until verified otherwise". Whether an application hop like orders-api -> checkout-api relays another system's traffic is a fact to verify, not something the guidance decides. ScopeMoat asks one setup question about it, stored in the baseline:

- `in_scope` (default): a system that reaches, over open links, a system whose own CDE access is restricted is connected-to (rule R4R).
- `review`: the same system is REVIEW REQUIRED, and the review names the restricted link.

```
python -m scopemoat build-store --force --policy in_scope   # or --policy review
```

The policy lives in `graph/brightline.rl`, so changing it is a baseline change: the commit gate returns REVIEW REQUIRED, a human reviews it, and it is committed on its own (`git commit --no-verify`, the documented escape for reviewed baseline changes).
- Check a change against it: `python -m scopemoat check graph/brightline.rl changes/pan_to_warehouse.json`

## Pull request check (GitHub Actions)

The same gate runs on every pull request (`.github/workflows/scopemoat.yml`). The job checks out the base branch, so the engine, the Relate store and the baseline `deploy/compose.yaml` all come from it, stages the pull request's changes on top, and runs `python -m scopemoat gate` unchanged (`ci/pr_check.py`). The check's result is the gate's own exit code: PASS succeeds; BLOCK, REVIEW REQUIRED and ERROR fail.

The result is posted on the pull request as a comment (one per run, so the timeline keeps BLOCK and then PASS) and in the job summary. It shows the potential path as a diagram drawn from Relate's rows, the full gate output, and, when the default policy blocks, the same change judged under the `review` policy with the facts a reviewer would need to verify. Live demo: [pull request #1](https://github.com/Innov8zig/ScopeMoat/pull/1). Its first commit replays the recorded proposed change (the local hook was skipped with `--no-verify`), and the check fails with BLOCK and the path bi-dashboards -> orders-api -> checkout-api. Its second commit replays the recorded warehouse repair, and the check passes. The pull request stays open and is not meant to be merged. On this repository the check is a required check on main, set by a GitHub ruleset; in a fork, add it as a required status check the same way.

## The commit gate (local pre-commit check)

`deploy/compose.yaml` describes Brightline's app tier. Two services on the same compose network can reach each other, so each shared network is an open link in the graph.

```
python -m scopemoat install-hook   # once per clone
```

On every commit, the hook runs `python -m scopemoat gate`, which:

- reads the staged `deploy/compose.yaml` from the git index (never the working copy) and compares it with HEAD; a service with no or empty `networks` joins `default`, as compose does
- turns network links that appear or disappear into graph changes and judges them against `graph/brightline.rl` as committed at HEAD
- lets the commit through only on PASS; BLOCK, REVIEW REQUIRED and ERROR all stop it

The baseline is the store plus `deploy/compose.yaml` at HEAD. Removing a compose link drops only a link compose created; a link the store records stays until the store itself is updated.

It fails closed. These all block the commit:

- invalid YAML or a checker exception (ERROR)
- any commit that edits, renames or deletes `graph/brightline.rl` (REVIEW REQUIRED: baseline changes need a human)
- an invalid or missing baseline at HEAD, on any commit, including commits that touch neither compose.yaml nor the store (ERROR); `deploy/compose.yaml` at HEAD is validated on every commit too
- duplicate keys in compose.yaml, or duplicate members in a JSON change or fixture file (ERROR: the parser would keep only the last)
- an explicit `services: null` or an empty compose.yaml (ERROR: a present file must be a compose mapping)
- `build` settings outside `context`, `dockerfile`, `args`, `target`, `labels`, such as `build.network: host` (REVIEW REQUIRED)
- any service key outside a short allowlist (`image`, `build`, `command`, `entrypoint`, `environment`, `env_file`, `depends_on`, `restart`, `healthcheck`, `labels`, `working_dir`, `container_name`, `networks`): for example `ports`, `network_mode`, `links`, `extends`, `volumes`, `privileged` or `use_api_socket`, which can change reachability or grant access to the host or container engine (REVIEW REQUIRED)
- network options or definitions with settings (for example `external`), and top-level keys such as `include` (REVIEW REQUIRED)
- a malformed file: a service or top-level `networks` that is not a mapping (ERROR)
- a service the model does not know (REVIEW REQUIRED)
- a HEAD compose file that puts two services on one network while the store records segmentation between them (REVIEW REQUIRED)
- any other file Docker Compose could read alongside `deploy/compose.yaml`: anything else under `deploy/` (for example `compose.override.yaml`, which Compose merges automatically, or a `.env` that can set `COMPOSE_FILE`) a compose-named file anywhere in the repository, or a `.env` file anywhere (Compose reads `COMPOSE_FILE` from it, and it can name any file) (REVIEW REQUIRED, naming the file; checked on every commit, so a file committed with `--no-verify` is still caught)
- a Git submodule, or a `.gitmodules` file: a submodule's files (a `.env` or compose file included) are not visible to the gate (REVIEW REQUIRED, naming the submodule)

This is a local check. `git commit --no-verify` skips it, and it does not enforce merges.

## Design principle: no AI decides scope

ScopeMoat never asks an AI whether a system is in PCI scope. Relate finds the transit paths over hops ScopeMoat's rules mark as able to carry traffic onward, and Python applies the scoping policy; every BLOCK prints the path behind it. Same input, same answer, every time.

The agent does what AI is good at. It reads its own code change, asks ScopeMoat what that change would do, redesigns when blocked (for example, calling the token service instead of the payment API), checks again, and explains the result to the human reviewer. The MCP tools are read-only, so an agent using them cannot edit the graph, and the commit gate holds any commit that edits the store for human review. The hook is a local check: anyone with write access can skip it with `git commit --no-verify`. Inputs the rules cannot judge (unknown systems, values or settings) are flagged for human review, never guessed. See Limitations for what the rules do not model.

## Scoping rules

Since Nov 29, 2026 the engine runs the v5 rules (`scopemoat/rules_v5.py`, defined in `blind/v5/README.md` and `blind/v4/FORMAT.md`): one rule for every system. A change is REVIEW REQUIRED if some plausible resolution of the unknown facts (a missing segmentation direction, whether a system forwards traffic onward, an unrecorded operation, whether a system can affect a security service) makes the change raise a system's class against the baseline under the same resolution, and BLOCK if the known facts already establish it. Flat zones give reachability; an unrecorded relay is an unknown, never a route. The findings keep the rule labels below where a known basis applies, and use RD for a finding that depends on unknown facts, which the report lists. The table below is the basis vocabulary; the full v5 definitions are in blind/v5.

Each rule maps to the PCI SSC Information Supplement "Guidance for PCI DSS Scoping and Network Segmentation" v1.1 (May 2017), Section 3, and the PCI DSS v4.0.1 glossary definition of the CDE.

| Rule | In scope because | Category | Source |
|---|---|---|---|
| R1 | stores, processes or transmits card data (either end of a card data flow) | CDE | Section 3, p. 11 |
| R1S | sits on the same network segment as a card data system | CDE | Section 3, p. 11 |
| R2 | has unrestricted connectivity (an open link) to a card data system | CDE | PCI DSS v4.0.1 glossary, CDE |
| R2C | has a restricted link to a CDE system, or an open link to a CDE system that does not handle card data | other in scope (connected-to) | Section 3, p. 11 |
| R3 | provides security services to, or supports PCI DSS requirements for, a CDE system | other in scope (security-impacting) | Section 3, p. 11 |
| R4 | reaches the CDE through a chain of open links, within the query's path bounds | other in scope (connected-to) | Section 3, p. 11 (jump server); flat networks, p. 6 |
| R4R | reaches, over open links, a system whose own CDE access is restricted | other in scope, or REVIEW under the `review` policy | Section 3, p. 11 (access via other systems) |

### Relate finds the path (R4/R4R)

Since Nov 30, 2026 the transit rule (R4/R4R on recorded facts) is answered by Relate, not by Python. For the baseline and for the candidate (the baseline with the change applied), `scopemoat/reach.py` writes the v5 per-direction evidence into the Relate working copy inside a transaction that is always rolled back, and runs one Cypher query: which systems outside the directly scoped set (the CDE systems and the systems the R2C and R3 rules already place in scope, passed as `$skip`) reach a CDE system over eligible hops (segmentation `none` or `restricted`; every hop after the first forwarded by the system it leaves; operation labels narrowing as in v5), and by which path. Python applies the policy to Relate's answer: a system the candidate reaches and the baseline does not enters scope (BLOCK). The answer is bound to the graph actually loaded: a Cypher fingerprint of the connection's systems, links, flows and baseline node is taken before and after the model is read (they must agree) and again before anything is written (it must still match). Each hop of the path Relate returns is checked against the evidence written for that evaluation. If that check fails, the query fails, Relate answers for a different revision than the one written, or any row is malformed, the verdict is REVIEW REQUIRED and the commit is refused. "Opened by" matches added links by their endpoint pair; when the change puts the path's end into the CDE it names that attachment, and when the cause cannot be traced to one attachment it says so. The other v5 rules, and the worst-case and unknown-fact searches behind REVIEW, still run in Python.

The output names the path and the change that opened it; `--explain` adds the query, its parameters and the rows Relate returned:

```
Relate path: bi-dashboards -> orders-api -> checkout-api  (Cypher on the Relate copy of the baseline with the change applied; no such path before the change)
Opened by:   bi-dashboards joins orders-db-net (new link bi-dashboards -- orders-api)
```

The same answer as a picture. `python -m scopemoat gate --picture path.md` (or `check ... --picture path.md`) writes it from Relate's rows (it never overwrites an existing file); the diagram at the top of this page is that output for the agent scenario's blocked change.

`blind/v5/reach_crosscheck.py` compares Relate's answer with the v5 Python table on every shipped fixture and case and on random graphs: same systems in scope in all of them. Where several routes exist the path, and with it the R4/R4R label, can differ: Relate prefers a route with no restricted hop.

Segmentation evidence on each link is `validated` (a tested control blocks access), `restricted` (a tested control limits access), `none` (open) or `missing`. Scope is computed with missing evidence treated both ways; a system in scope only in the worst case is REVIEW REQUIRED.

Rules the engine enforces on its inputs:

- Only the baseline store can record `validated` or `restricted` segmentation. A proposed change that claims either on a new link is treated as `missing`: a claim is not evidence.
- An unknown segmentation value or data classification is an error, never a default.
- Every verdict and error from `check` and the gate prints its coverage: judged only on what the graph models; a scoping aid, not a QSA assessment.

## Limitations

These are deliberate simplifications. Each one is a reason a real scoping exercise needs a QSA, not a reason to trust a PASS further than the model goes.

- Validated segmentation is recorded as a property, not linked to a test report. PCI DSS 11.4.5 requires segmentation testing at least every 12 months and after changes (every 6 months for service providers, 11.4.6).
- The model adds no scope from a TOKEN data flow by itself. Whether a token-receiving system is really out of scope depends on its connectivity (modeled) and on who can reach tokenization or detokenization (not modeled; PCI SSC tokenization guidance makes this conditional).
- The firewalls that provide segmentation are in scope (p. 11) but are not modeled.
- R3 follows direct security relationships only. A system that can change a security service the CDE depends on is not traced unless a direct relationship is recorded.
- Under v5 an unrecorded relay is an unknown: a chain through systems that do not record whether they forward traffic is REVIEW, not BLOCK. The one exception is a restricted hop under the default `in_scope` policy, which counts as forwarding (the demo's BLOCK); under the `review` policy it is REVIEW too. The format cannot yet record that a system forwards nothing toward its flat-zone neighbours, so some REVIEW findings cannot be cleared by recording evidence alone.
- Zones stand in for network segments. Sensitive authentication data is not a separate data class. People and processes are not modeled.
- The commit gate understands one change type: services attached to plain compose networks. Anything else in `deploy/compose.yaml` that can change reachability is REVIEW REQUIRED (see "The commit gate"). ScopeMoat checks the documented single-file Compose workflow and requests review when it detects alternate Compose inputs or Git submodules (any other file under `deploy/`, any compose-named file, any `.env` file, any submodule); it cannot see `-f` flags or `COMPOSE_FILE` set outside the repository at deploy time.
- Relate's Cypher answers the transit rule (R4/R4R on recorded facts); the other v5 rules and the searches behind REVIEW run in Python. Where several routes reach the CDE, Relate prefers one with no restricted hop, so the label (R4 or R4R) can differ from the earlier Python table: 4 of 1,439 comparisons, always with the same systems in scope.
- Relate 1.4.0 answers the path query by enumerating candidate trails, so a zone where many systems record that they forward traffic grows exponentially. Before the query runs, ScopeMoat counts the trails it would explore and holds anything above 50,000 for review instead of running it. On the pinned fixture (`perf/forwarding_clique.py`), 5 fully forwarding systems are answered in about 0.6 s, and 6 or more are held for review in under 0.2 s (before the guard, 6 took 23 s and 2.7 GB). Those are observed results for that fixture, not a universal limit. Details and the method: `perf/README.md`.
- Each answer is bound to the graph that was loaded (fingerprints before and after the read, and before the what-if is written). That binding assumes nothing else writes to the private in-memory copy during the check.
- The recorded agent repair is one scenario and one run. The feature check is simulated from the compose topology, not a running service.

## Environments

- `demo`: Brightline Outfitters, 30 systems, for the walkthrough.
- `bench`: the same core plus 8 generated business units (150 systems, seed 42), for the performance check (acceptance B1). One unit hides a forgotten card data export, as real environments often do.


## Beyond Brightline: Google's PCI on GKE blueprint

Brightline is the entrant's own fixture. To check the scope model on an architecture the entrant did not design, `experiments/w3_gke` reconstructs Google's public PCI on GKE blueprint (developed for PCI DSS 3.2.1) from its documentation and classifies it with the unchanged v5 rules, once with the Python transit search and once with the gate's Relate provider. It is kept separate from the frozen comparison and the agent benchmark.

```
python -m experiments.w3_gke.run
```
Windows: `.\.venv\Scripts\python.exe -m experiments.w3_gke.run`

| Variant | Google's 3 in-scope services | The 7 out-of-scope services | Gateway (not scored) |
|---|---|---|---|
| Documented controls (the out-to-in direction is denied) | CDE | OUT | OTHER |
| The out-to-in denial is not recorded | CDE | UNRESOLVED | OTHER |

Both variants match the labels, and the two providers agree. Read the result for what it tests. The three in-scope services come out CDE because the model marks them as handling card data, taken from Google's labels, so that row checks consistency, not discovery. The real test is the out-of-scope cluster: its seven services stay out only while the out-to-in denial is recorded. One result goes beyond the labels: the out-of-scope cluster's ingress gateway, which in-scope services connect to, comes out OTHER (connected-to). Google's naming places it in the out-of-scope cluster; ScopeMoat counts it in scope because CDE systems connect to it, which is the call a reviewer should check. The labels, with their sources cited separately, are in [`experiments/w3_gke/LABELS.md`](experiments/w3_gke/LABELS.md): Google publishes the three in-scope services; the seven out-of-scope labels are our inference from cluster placement; "restricted" for the in-to-out link is our classification, combining Google's mTLS statement with the repository's single SNI port; the out-to-in denial comes from Coalfire's review. The second variant shows what one missing segmentation fact does: the seven services move from out of scope to unresolved, held for review rather than counted in or out. Limits: 11 systems, PCI DSS 3.2.1, a prototype was run before the labels were frozen (the labels were not changed after it), and no Compose gate is involved. Not affiliated with or endorsed by Google.

## Benchmark

The same agent (claude-sonnet-5-5) with and without ScopeMoat's gate output, on 12 frozen tasks (`blind/t4/`), 3 repeats per arm, 36 runs per arm, one paid batch, blind-scored.

| Outcome | Without gate output | With gate output |
|---|---|---|
| Unsafe changes accepted | 0 of 36 | 0 of 36 |
| Safe changes delivered | 15 of 36 | 12 of 36 |

The observed trade-off: neither arm accepted an unsafe change in this run, so the gate output had nothing to prevent, and it cost three safe deliveries, all on one task where the gate asked for review on a design the answer key rates safe. Under the frozen win rule, the arm with the gate output did not win. Record and a no-cost rescore: `t4/runs/live1/README.md`.

## Compared with simpler checks

The same frozen cases scored for ScopeMoat and for two simpler checks over the same graph: a one-hop check (BLOCK when a change links a system to a card data system) and plain reachability (BLOCK when a change lets a new system reach card data over any link not marked validated). Neither simpler check can return REVIEW REQUIRED. Definitions, eligible cases and the publication rule were frozen and hashed before anything was scored (`blind/baselines/FREEZE.md`), and an independent re-implementation reproduced every number (`blind/baselines/AUDIT.md`).

| Cases | n | ScopeMoat | One-hop check | Plain reachability |
|---|---|---|---|---|
| All eligible | 40 | 36 match, 0 false PASS | 24 match, 15 false PASS | 20 match, 16 false PASS |
| Answer key says BLOCK or PASS | 26 | 23 (3 over-cautious REVIEW) | 24 (2 PASS on changes that should block) | 20 |
| Answer key says REVIEW | 14 | 13 | 0 | 0 |
| Not used to develop the rules | 23 | 19, 0 false PASS | 13, 10 false PASS | 9, 13 false PASS |

On 40 frozen cases ScopeMoat never passed a change the answer key blocks or holds for review; the one-hop check passed 15 of them and plain reachability 16. On the clear BLOCK/PASS cases the one-hop check is level with ScopeMoat; the difference is missing evidence, which ScopeMoat holds for review and the simpler checks cannot. Two of those holds (an unknown service, a host-published port) come from the commit gate's own checks rather than the scoping engine. The answer key was written by the entrant before scoring, and 17 of the cases were used to develop the rules. This is a baseline comparison: the simpler checks differ from ScopeMoat in several ways at once, so no single factor is credited. On the Brightline demo change both simpler checks return PASS and ScopeMoat returns BLOCK. Every case-level disagreement: `blind/baselines/CASES.md`. Reproduce: `python blind/baselines/compare.py` (writes `results_rerun.json`, which must equal `results.json`).

## Not built

- Year-over-year scope drift diff between two graph files.
- Returns, refunds to the original card and warranty claims as modeled card data flows (needs facts to model; step 6 shows the documented chargeback flow).

## How this was built (AI use)

- Claude (Anthropic) helped write and test the code and documents, and claude-sonnet-5-5 is the coding agent under test in the recorded run (`t3/`) and the benchmark (`t4/`).
- ChatGPT (OpenAI) reviewed the engine, the Relate integration and the rename in hostile review rounds, and assisted the entrant's blind-review answers (`blind/CRITERIA.md`, `blind/README.md`).
- Codex (OpenAI) independently re-ran the benchmark scorer's freeze candidates during the T4 freeze review, alongside the entrant, before the scorer was frozen.
- The entrant ran the Try it steps above from a clean clone on Windows PowerShell before submission. The demo video labels the recorded agent run as a recorded replay.
- No model decides a verdict: Relate finds transit paths over hops ScopeMoat's rules mark as able to carry traffic onward, and Python applies the scoping policy.

## Repository notes

Map: `scopemoat/` the engine, gate and CLI · `graph/brightline.rl` the Relate store (single file) · `queries/` the published Cypher · `deploy/compose.yaml` the file the gate checks · `changes/` and `fixtures/` change files and alternate baselines · `explorer/` the browser explorer and scope page (Relate WebAssembly) · `.github/workflows/` and `ci/` the pull request check · `experiments/` the Relate ablation, the Cypher scoping-rules comparison and W3 · `t3/` the recorded agent run and its replay · `t4/` the agent benchmark · `blind/` the frozen comparison with simpler checks · `perf/` the search-size measurements · `verify.py` every published claim · `acceptance.py` the full check suite.

- `blind/`, `t3/runs/` and `t4/runs/` are the audit record: frozen inputs, answers and results, kept byte-for-byte at the commits cited in `EVIDENCE.md`, including the entrant's working notes.
- The package was renamed from `scopeguard` on Dec 1, 2026. `scopeguard/` is a compatibility alias (the same module objects) so frozen scripts and hooks written before the rename still run; new commands use `scopemoat`.

## License and notices

Copyright 2026 Daniel L. Ziegler. Licensed under the Apache License 2.0; see `LICENSE` and `NOTICE`. The license covers the code. It grants no rights to the ScopeMoat name.

- Provided as is, without warranty (Apache License 2.0, sections 7 and 8).
- A scoping aid, not legal, compliance or QSA advice, and not a PCI DSS assessment. PASS means "no modeled scope expansion", never "compliant".
- All companies, systems and data in this repository are fictional, except `experiments/w3_gke`, which reconstructs Google's public PCI on GKE reference blueprint and its demo application from published documentation. No real company's network or real data is modeled.
- Built for the Relate by Neo4j Hackathon. Not affiliated with, sponsored by or endorsed by Neo4j, Inc. Neo4j is a trademark of Neo4j, Inc.
- PCI DSS is a trademark of the PCI Security Standards Council, which has not reviewed or endorsed this project.
