# T3 harness (parts independent of scope verdicts)

Built Nov 29, 2026. The repair loop runs against the v5 prototype until v5 is ported into the engine.

- `client.py`: Anthropic Messages API, standard library only. Key from the ANTHROPIC_API_KEY environment variable only; never printed, logged or written. `dry_run=True` makes no call and records no spend.
- `budget.py`: hard spend guard. Refuses a call before it is made if its worst case could cross a cap: $1.00 per run, $5.00 per Pacific day, $20.00 lifetime (all under the workspace's $25 cap; caps can be lowered, never raised). Worst case assumes one token per 2 characters of prompt plus the full max_tokens of output. Actual usage goes to `t3/.ledger.json` (gitignored).
- `prices.json`: verified from https://platform.claude.com/docs/en/about-claude/pricing on Nov 29, 2026 (Sonnet 5.5 $2 / $10, Opus 5.5 $4 / $20 per million tokens). A model without a verified price is refused.
- `feature.py`: feature-preservation test using the gate's strict compose reader. A repair that removes the service, detaches it from what the feature needs, or produces a compose the gate cannot read fails the feature. Score is 1 only when the feature is kept and the scope checker says PASS; a lost feature scores 0 whatever the verdict.
- `test_t3.py`: offline tests (no network, no key, no spend): `.\.venv\Scripts\python.exe -m t3.test_t3`

- `repair.py`: the repair loop. A model gets the task, compose.yaml at HEAD, the blocked change with the gate's full output, and evidence queried from the Relate store (PAN handlers; links and flows of the systems involved). It returns a complete compose.yaml; the gate judges it with `scopeguard.gate.judge`, the same function the pre-commit hook uses, and `feature.py` checks the feature survived. Up to 3 attempts; score 1 only for PASS with the feature kept. The model never sees ScopeGuard's code, rules or the expected answer. `--engine v5` installs `blind/v5/proto_v5.py` over the engine (labelled in the trace); `--dry-run` replays the scenario's canned replies. A watchdog stops the run after `--hard-timeout` seconds (default 300). Trace: `t3/runs/<UTC time>_<scenario>/trace.json` and `trace.md` (no key; the key is never read into the prompt or trace).
- `scenarios/bi_order_status.json`: bi-dashboards needs order status. The task documents the BI app's contract: it reads ORDER_STATUS_SOURCE, the name of a service that answers order-status queries (orders-api, live from orders-db; or data-warehouse, replicated from orders-db over warehouse-net), and must share a network with it. A teammate's change sets the source to orders-api and puts bi-dashboards on orders-db-net (v5 gate: BLOCK, bi-dashboards enters scope through orders-api). The task tells the model about the warehouse replication; claims must say so.
- `feature.py` contract: a seeded order (1001, "shipped" in orders-db) is read through the source the BI service names, over the compose topology. Every image must be unchanged from HEAD, and every setting the simulation does not model (entrypoint, command, other environment variables...) must be unchanged too, since it could stop the service. The unchanged baseline, a wrong source, an unreachable source, an invented image, `entrypoint: 'false'` and an extra BI environment change all score 0 (R7-R14). This is a simulated wiring check, not a container run: claim runtime delivery only from a running demo that returns the seeded status and fails when the BI service is disabled.
- `hook_replay.py`: replays a trace through the real installed pre-commit hook (each row keeps the hook's own output; a commit with no ScopeGuard verdict is flagged as an environment error and fails the replay) (`git commit` in a temporary repo), with the committed engine and with the v5 prototype (`SCOPEGUARD_ENGINE_PATCH`), and writes hook_replay.json next to the trace. Today the committed engine lets the blocked change through (acceptance J4, a known gap fixed by v5 once ported); v5 refuses it and commits the repair.
- Secrets: every model reply and error is scrubbed (the key value and anything shaped like an Anthropic key) before it is saved or quoted (R6). A candidate whose parsed YAML holds such a value, for example written with a YAML escape that raw-text scrubbing cannot see, is rejected before judging: the reply is withheld from the trace and the retry builds on the last clean candidate (R6b). Encodings the YAML parser does not decode (base64 and the like) are not detected.

Real run (spends money, at most $1.00 under the run cap):

    .\.venv\Scripts\python.exe -m t3.repair --scenario t3\scenarios\bi_order_status.json --engine v5

Offline tests R1-R12 cover the loop: replay repairs with score 1; feature loss scores 0; a reply with no yaml is handled; a fake key never reaches a trace or a later prompt (dry run and mocked live API); the loop's verdicts equal the real gate's; baseline, wrong source, unreachable source and invented image score 0; the blocked change delivers the feature but scores 0 on BLOCK; the real installed hook with v5 refuses the blocked change and commits the repair.

## Reproduce the demo (judges)

From a clone with the venv set up (no API key needed; nothing is spent):

    .\.venv\Scripts\python.exe -m t3.hook_replay t3\runs\20261130T025027Z_bi_order_status\trace.json

It makes a temporary git repo, installs the real ScopeGuard pre-commit hook, and commits the teammate's change and the model's recorded repair twice: with the committed engine, and with the v5 prototype enabled explicitly through SCOPEGUARD_ENGINE_PATCH. Each row prints the commit result, the hook's verdict and the engine line; hook_replay.json (rewritten next to the trace) keeps the full hook output.
