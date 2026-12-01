# T4 harness (runs the frozen benchmark in blind/t4/, pinned to f5d6a1c)

Lives outside blind/t4/ and never writes there. Protocol, prompts and parsing: blind/t4/PROMPTS.md. Scoring: blind/t4/score_t4.py and SCORING.md.

## Offline dry run (no network, no key, no spend, no engine)

    .\.venv\Scripts\python.exe -m t4.dryrun

72 canned runs through the real harness with a scripted model and a stub gate, in a temporary folder that is deleted afterwards. Checks D1 to D9: pin to f5d6a1c; arm A never calls the gate; identical system and turn-1 prompts across arms apart from the gate block; no frozen answers in any outbound prompt; same retry and malformed rules in both arms; one aggregate() call whose two summaries go straight to win(); a bad roster stops scoring; pause and resume; the pin check rejects modified, staged or untracked files.

## Offline client test (no network, no key, no spend)

    .\.venv\Scripts\python.exe -m t4.test_client

Drives the production client in run.py (build_live, the same function the live run uses) with the API transport mocked: the exact outbound request including temperature 1.0; a normal reply; a timeout retried with the identical request; HTTP 529 retried and ending incomplete; HTTP 400 not retried, run incomplete, batch stopped; the $5 cap with retries included; the API key never written.

## Spend accounting
- Every attempt, retries included, passes t3.budget preflight before a request is sent.
- A slot starts only if 4 turns x 3 attempts at the per-attempt worst case fit the run, day and lifetime caps.
- 200 reply: actual usage booked. No usable response (timeout, reset, unreadable body): the provider may have accepted and billed the request, so the attempt's worst case is booked as unconfirmed spend in the same ledger and counts against every cap. HTTP error response: a $0 entry naming the status.
- HTTP 408, 429, 5xx and 529 are retried (up to 2 retries per turn). Other HTTP errors (400, 401, 403, 404, 413, ...) are not retried: the run is recorded incomplete and the batch stops so a configuration error cannot spread to other slots.

## Live run (spends money; Daniel only)

    .\.venv\Scripts\python.exe -m t4.run run    --batch live1 --hard-timeout 3600
    .\.venv\Scripts\python.exe -m t4.run audit  --batch live1
    .\.venv\Scripts\python.exe -m t4.run packet --batch live1
    (Daniel fills adjudicate.csv blind, reruns packet, then fills reasons.csv blind; commit both to lock them)
    .\.venv\Scripts\python.exe -m t4.run score  --batch live1

- run: refuses to start unless the pin check passes. Model claude-sonnet-5-5, temperature 1.0, max_tokens 3000, the committed engine (never the prototype) as arm B's gate, Relate evidence computed once per task and shared by both arms. Slots run in an interleaved order (arms alternate) and are resumable: a finished slot is never rerun; a slot interrupted mid-run is recorded incomplete. A slot starts only if its worst case (4 calls) fits the t3/budget.py caps ($1 per run, $5 per Pacific day, $20 lifetime); otherwise the batch pauses before that slot. The internal watchdog (--hard-timeout) is the hard timeout; no slot starts with less than 10 minutes left.
- audit: engine verdicts on every final candidate of both arms, computed after the runs, into engine.json. Arm A's runs never call the gate. Do not open engine.json before the blind review is done.
- packet: adjudicate.csv (unlisted candidates: task and compose only) and, once every final candidate has ground truth, reasons.csv (task, decision and reason only). Anonymous ids, shuffled; the id map is in packet_key.json. Never overwrites a filled ruling.
- score: one score_t4.aggregate() call over the 72 slots; its two arm summaries go straight to score_t4.win(). Refuses (and writes no report) on a bad roster, unresolved ground truth or a missing ruling. Writes report.json.
