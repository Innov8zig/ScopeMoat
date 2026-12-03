# ScopeMoat

ScopeMoat keeps AI coding agents from silently expanding your PCI DSS scope.

```mermaid
---
title: "deploy/compose.yaml: staged change vs HEAD"
---
flowchart LR
  n_bi_dashboards["bi-dashboards<br/>enters scope"]
  n_orders_api["orders-api"]
  n_checkout_api["checkout-api<br/>CDE"]
  n_bi_dashboards -->|"NEW, open: bi-dashboards joins orders-db-net"| n_orders_api
  n_orders_api -->|"restricted"| n_checkout_api
  style n_bi_dashboards fill:#fff3c4
  style n_checkout_api fill:#ffd7d7,stroke:#d62728
  linkStyle 0 stroke:#d62728,stroke-width:3px
```

A proposed network attachment opens a modeled path from BI to the checkout API. Relate finds the new transit path over the hops ScopeMoat's rules mark as able to carry traffic onward, Python applies the scoping policy and names the attachment, and ScopeMoat's local pre-commit hook rejects the commit. The same hook accepts the recorded warehouse repair.

## Try it: the whole story in three commands

```
git clone https://github.com/Innov8zig/ScopeMoat && cd ScopeMoat
python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m t3.clean_replay t3/runs/20261130T025027Z_bi_order_status/trace.json
```

Windows (PowerShell): `py -3 -m venv .venv`, then `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` and `.\.venv\Scripts\python.exe -m t3.clean_replay t3\runs\20261130T025027Z_bi_order_status\trace.json`. Use the venv's interpreter on Windows; a bare `python` may open the Microsoft Store alias. Tested with Python 3.13 on Linux and 3.14 on Windows 11; no git identity, API key or network needed.

The replay runs a recorded AI agent session through ScopeMoat's real pre-commit hook in a clean checkout:

1. The hook refuses the proposed change (BLOCK, `git commit exit 1`) and prints `Relate path: bi-dashboards -> orders-api -> checkout-api` with `Opened by: bi-dashboards joins orders-db-net`.
2. The agent's recorded repair (read order status from the warehouse replica, leave the orders network) goes through the same hook and commits (PASS).
3. Nine `[PASS]` lines check the exact path, the opening edit and the repair; tracked files are unchanged.

To see the relationships behind that verdict, run `.venv/bin/python -m scopemoat check graph/brightline.rl changes/bi_to_orders.json --explain`. It prints the Cypher query, its parameters and Relate's rows: 7 systems reach the cardholder data environment through other systems before the change, 8 after, and the new row is `bi-dashboards -> orders-api -> checkout-api`.

No install at all: https://innov8zig.github.io/ScopeMoat/explorer/ runs the same query in Relate's WebAssembly build in your browser (details below). Every published claim at once: `.venv/bin/python verify.py`.

### Check candidate repairs with Relate

`.venv/bin/python -m scopemoat suggest graph/brightline.rl --consumer bi-dashboards --candidates orders-api,data-warehouse,token-vault` checks each candidate source you name as "the consumer gets an open link to it" (an existing open link is reused and adds nothing), with the same engine and Relate query as `check`, and never writes the store. It prints `orders-api: BLOCK` with `Relate path: bi-dashboards -> orders-api -> checkout-api`, `data-warehouse: PASS` (existing link), `token-vault: BLOCK` with the engine's rule and reason (`rule R2: unrestricted connectivity to card data system (bi-dashboards -> token-vault)`, plus the R2C findings), then `Adds no modeled scope: data-warehouse`. When no new Relate path drives a verdict, suggest prints the rule and reason instead. suggest does not know which candidate actually serves the data; the operator confirms the candidate can answer the query. Exit codes: 0 when some candidate adds no modeled scope, 1 when none does, 3 on a usage or other error. If the store changes during the run, suggest prints only the ERROR.

## What Relate does, and what the rules do

PCI DSS applies to systems that store, process or transmit card data, and to the systems connected to them, so scope is a reachability question: what can reach card data, and through which systems. Scope grows through small changes nobody reviews for it, and AI coding agents now make those changes in seconds.

- Relate holds the merchant's systems, network links, data flows and segmentation evidence as one graph file in this repo (`graph/brightline.rl`, relate-db 1.4.0).
- On each commit the gate writes the change into an in-memory copy of that graph and runs one Cypher query (a quantified path pattern) before and after. Relate returns which systems reach the cardholder data environment through other systems over the hops ScopeMoat's rules mark as able to carry traffic onward (from each link's segmentation and the forwarding policy), and by which path. Python applies the scoping policy to that answer. The path is the evidence printed with every BLOCK it causes.
- A deterministic Python rules engine (v5, mapped to the PCI SSC scoping and segmentation guidance) applies the other rules: card data systems, direct connections, security services, and the searches that turn missing evidence into REVIEW REQUIRED. No AI decides whether a system is in scope. Same input, same answer, every run.
- Verdicts: BLOCK when the known facts show scope growing, REVIEW REQUIRED when evidence is missing, PASS otherwise. PASS means "no modeled scope expansion", never "compliant".

For engineering teams whose AI agents edit infrastructure at merchants and payment companies, compliance leads who need to see what a change does to scope before an assessment, and QSAs who want each result traced to a relationship and a rule. All company names and data are fictional.

## Explore it in your browser (no install)

Open https://innov8zig.github.io/ScopeMoat/explorer/ . Relate's WebAssembly build (1.4.0) runs in the tab. Pick the proposed change (BLOCK), the agent's repair (PASS) or the missing-evidence case (REVIEW REQUIRED): the page writes the same REACH evidence the commit gate writes, runs the same Cypher query, and checks every row against the rows relate-db returned to the engine. Click a system to ask Relate what it can reach, or run your own Cypher on the candidate graph. The verdicts shown are the engine's recorded output; the page re-runs the Relate step only, and it replays recorded scenarios rather than judging new edits.

Offline, from a clone: `python -m http.server 8000` in the repo, then open http://localhost:8000/explorer/ (a page opened as a local file cannot load WebAssembly).

How it stays honest: `python -m explorer.build_export` records each scenario from the real engine at your checkout (`--check` exits 1 if the committed data is stale), and `node explorer/parity.mjs` runs every recorded state through the same WebAssembly file the page loads (expected: `Parity: 6/6 states identical`). The vendored Relate build is the unmodified `@relate/relate-wasm` 1.4.0 package (Apache-2.0; `relate_bg.wasm` sha256 begins `ea63227921a9`).

## Verify every published claim

`python verify.py` (Windows: `.\.venv\Scripts\python.exe verify.py`) runs each claim's own check with a hard timeout and prints one line per check: the decisive path (BLOCK, exit 1), the recorded agent run's clean replay (9 checks), the REVIEW REQUIRED case (exit 2), the benchmark rescore (byte-identical report), the explorer data, and the browser parity check (skipped if Node.js is not installed). No API key, no network, no spend; tracked files stay unchanged. Expected last line: `verify: PASS (0 failed)`.

## Step by step

Prerequisites: Python 3.13 or 3.14 (any Python that relate-db 1.4.0 publishes a wheel for should work; Windows x64 and macOS ARM64 are tested by the Relate project, an Intel Mac may need a source build); Git for the commit gate (on Windows, Git for Windows supplies the `sh` that runs hooks); optionally the Relate CLI to inspect the store by hand (`irm https://relatedb.ai/install.ps1 | iex` on Windows, `curl -sSfL https://relatedb.ai/install.sh | bash` elsewhere).

### See the decisive path (one command after cloning and installing)

```
.venv/bin/python -m scopemoat check graph/brightline.rl changes/bi_to_orders.json     # Windows: .\.venv\Scripts\python.exe -m scopemoat check graph\brightline.rl changes\bi_to_orders.json
```

Expected (exit 1):

```
VERDICT:  BLOCK: 1 system(s) enter scope, 0 move into the CDE
Relate path: bi-dashboards -> orders-api -> checkout-api  (Cypher on the Relate copy of the baseline with the change applied; no such path before the change)
Opened by:   added by the change file (new link bi-dashboards -- orders-api)
```

Add `--explain` to see the Cypher query, its parameters and the rows Relate returned; add `--picture path.md` to write the path as a Mermaid diagram.

### Replay the recorded agent repair (from a clone, after installing)

In a recorded live run (Nov 30, 2026), a teammate's change attached the BI dashboards to the orders network, ScopeMoat's prototype blocked it, and a Claude agent repaired it using the warehouse replica documented in the task. This command replays that exact proposal and that exact repair against the commit you have checked out: it clones the repository into a temporary folder, installs the default pre-commit hook, and makes two real `git commit`s.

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

PCI counts systems that reach the CDE through another system, such as a jump server, as connected-to, and its guidance starts from "everything is in scope until verified otherwise". ScopeMoat asks one setup question about it, stored in the baseline:

- `in_scope` (default): a system that reaches, over open links, a system whose own CDE access is restricted is connected-to (rule R4R).
- `review`: the same system is REVIEW REQUIRED, and the review names the restricted link.

```
python -m scopemoat build-store --force --policy in_scope   # or --policy review
```

The policy lives in `graph/brightline.rl`, so changing it is a baseline change: the commit gate returns REVIEW REQUIRED, a human reviews it, and it is committed on its own (`git commit --no-verify`, the documented escape for reviewed baseline changes).
- Check a change against it: `python -m scopemoat check graph/brightline.rl changes/pan_to_warehouse.json`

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
| R4 | reaches the CDE through a chain of open links, of any length | other in scope (connected-to) | Section 3, p. 11 (jump server); flat networks, p. 6 |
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
- Under v5 an unrecorded relay is an unknown: a chain through systems that do not record whether they forward traffic is REVIEW, not BLOCK. The format cannot yet record that a system forwards nothing toward its flat-zone neighbours, so some REVIEW findings cannot be cleared by recording evidence alone.
- Zones stand in for network segments. Sensitive authentication data is not a separate data class. People and processes are not modeled.
- The commit gate understands one change type: services attached to plain compose networks. Anything else in `deploy/compose.yaml` that can change reachability is REVIEW REQUIRED (see "The commit gate"). ScopeMoat checks the documented single-file Compose workflow and requests review when it detects alternate Compose inputs or Git submodules (any other file under `deploy/`, any compose-named file, any `.env` file, any submodule); it cannot see `-f` flags or `COMPOSE_FILE` set outside the repository at deploy time.
- Relate's Cypher answers the transit rule (R4/R4R on recorded facts); the other v5 rules and the searches behind REVIEW run in Python. Where several routes reach the CDE, Relate prefers one with no restricted hop, so the label (R4 or R4R) can differ from the earlier Python table: 4 of 1,439 comparisons, always with the same systems in scope.
- Relate 1.4.0 answers the path query by enumerating candidate trails, so a zone where many systems record that they forward traffic grows exponentially. Before the query runs, ScopeMoat counts the trails it would explore and holds anything above 50,000 for review instead of running it. On the pinned fixture (`perf/forwarding_clique.py`), 5 fully forwarding systems are answered in about 0.6 s, and 6 or more are held for review in under 0.2 s (before the guard, 6 took 23 s and 2.7 GB). Those are observed results for that fixture, not a universal limit. Details and the method: `perf/README.md`.
- Each answer is bound to the graph that was loaded (fingerprints before and after the read, and before the what-if is written). That guarantee assumes nothing else writes to the private in-memory copy during the check.
- The recorded agent repair is one scenario and one run. The feature check is simulated from the compose topology, not a running service.

## Environments

- `demo`: Brightline Outfitters, 30 systems, for the walkthrough.
- `bench`: the same core plus 8 generated business units (150 systems, seed 42), for the performance check (acceptance B1). One unit hides a forgotten card data export, as real environments often do.

## Benchmark

The same agent (claude-sonnet-5-5) with and without ScopeMoat's gate output, on 12 frozen tasks (`blind/t4/`), 3 repeats per arm, one paid batch, blind-scored. Neither arm shipped an unsafe change (0 of 36 each), so the benchmark could not show a safety gain, and access to the gate output cost three safe deliveries on one task, where the gate asked for review on a design the answer key rates safe. Under the frozen win rule, the arm with the gate output did not win. Record and a no-cost rescore: `t4/runs/live1/README.md`.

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

## How this was built (AI use)

- Claude (Anthropic) helped write and test the code and documents, and claude-sonnet-5-5 is the coding agent under test in the recorded run (`t3/`) and the benchmark (`t4/`).
- ChatGPT (OpenAI) reviewed the engine, the Relate integration and the rename in hostile review rounds, and assisted the entrant's blind-review answers (`blind/CRITERIA.md`, `blind/README.md`).
- Codex (OpenAI) independently re-ran the benchmark scorer's freeze candidates during the T4 freeze review, alongside the entrant, before the scorer was frozen.
- No model decides a verdict: Relate finds transit paths over hops ScopeMoat's rules mark as able to carry traffic onward, and Python applies the scoping policy.

## Repository notes

- `blind/`, `t3/runs/` and `t4/runs/` are the audit record: frozen inputs, answers and results, kept byte-for-byte at the commits cited in `EVIDENCE.md`, including the entrant's working notes.
- The package was renamed from `scopeguard` on Dec 1, 2026. `scopeguard/` is a compatibility alias (the same module objects) so frozen scripts and hooks written before the rename still run; new commands use `scopemoat`.

## License

Apache License 2.0; see `LICENSE`. The license covers the code. It grants no rights to the ScopeMoat name.
