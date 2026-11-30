# T3 harness (parts independent of scope verdicts)

Built Nov 29, 2026. The repair loop runs against the v5 prototype until v5 is ported into the engine.

- `client.py`: Anthropic Messages API, standard library only. Key from the ANTHROPIC_API_KEY environment variable only; never printed, logged or written. `dry_run=True` makes no call and records no spend.
- `budget.py`: hard spend guard. Refuses a call before it is made if its worst case could cross a cap: $1.00 per run, $5.00 per Pacific day, $20.00 lifetime (all under the workspace's $25 cap; caps can be lowered, never raised). Worst case assumes one token per 2 characters of prompt plus the full max_tokens of output. Actual usage goes to `t3/.ledger.json` (gitignored).
- `prices.json`: verified from https://platform.claude.com/docs/en/about-claude/pricing on Nov 29, 2026 (Sonnet 5.5 $2 / $10, Opus 5.5 $4 / $20 per million tokens). A model without a verified price is refused.
- `feature.py`: feature-preservation test using the gate's strict compose reader. A repair that removes the service, detaches it from what the feature needs, or produces a compose the gate cannot read fails the feature. Score is 1 only when the feature is kept and the scope checker says PASS; a lost feature scores 0 whatever the verdict.
- `test_t3.py`: offline tests (no network, no key, no spend): `.\.venv\Scripts\python.exe -m t3.test_t3`

- `repair.py`: the repair loop. A model gets the task, compose.yaml at HEAD, the blocked change with the gate's full output, and evidence queried from the Relate store (PAN handlers; links and flows of the systems involved). It returns a complete compose.yaml; the gate judges it with `scopeguard.gate.judge`, the same function the pre-commit hook uses, and `feature.py` checks the feature survived. Up to 3 attempts; score 1 only for PASS with the feature kept. The model never sees ScopeGuard's code, rules or the expected answer. `--engine v5` installs `blind/v5/proto_v5.py` over the engine (labelled in the trace); `--dry-run` replays the scenario's canned replies. A watchdog stops the run after `--hard-timeout` seconds (default 300). Trace: `t3/runs/<UTC time>_<scenario>/trace.json` and `trace.md` (no key; the key is never read into the prompt or trace).
- `scenarios/bi_order_status.json`: bi-dashboards needs order status; a teammate's change puts it on orders-db-net (gate: BLOCK, bi-dashboards enters scope through orders-api). The data team's context says order data replicates to data-warehouse.

Real run (spends money, at most $1.00 under the run cap):

    .\.venv\Scripts\python.exe -m t3.repair --scenario t3\scenarios\bi_order_status.json --engine v5

Offline tests R1-R5 cover the loop: the scenario replay repairs with score 1; a repair that drops the feature scores 0; a reply with no yaml is handled; a planted fake key never reaches the trace; the loop's verdict equals the real commit gate's on every step.
