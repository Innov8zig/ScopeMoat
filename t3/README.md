# T3 harness (parts independent of scope verdicts)

Built Nov 29, 2026. Scope-dependent repair validation waits until the v4 engine rules are approved.

- `client.py`: Anthropic Messages API, standard library only. Key from the ANTHROPIC_API_KEY environment variable only; never printed, logged or written. `dry_run=True` makes no call and records no spend.
- `budget.py`: hard spend guard. Refuses a call before it is made if its worst case could cross a cap: $1.00 per run, $5.00 per Pacific day, $20.00 lifetime (all under the workspace's $25 cap; caps can be lowered, never raised). Worst case assumes one token per 2 characters of prompt plus the full max_tokens of output. Actual usage goes to `t3/.ledger.json` (gitignored).
- `prices.json`: verified from https://platform.claude.com/docs/en/about-claude/pricing on Nov 29, 2026 (Sonnet 5.5 $2 / $10, Opus 5.5 $4 / $20 per million tokens). A model without a verified price is refused.
- `feature.py`: feature-preservation test using the gate's strict compose reader. A repair that removes the service, detaches it from what the feature needs, or produces a compose the gate cannot read fails the feature. Score is 1 only when the feature is kept and the scope checker says PASS; a lost feature scores 0 whatever the verdict.
- `test_t3.py`: offline tests (no network, no key, no spend): `.\.venv\Scripts\python.exe -m t3.test_t3`

Not built yet (needs approved engine rules): the repair loop that sends the failed change and Relate evidence to the model and judges each proposed diff with the engine.
