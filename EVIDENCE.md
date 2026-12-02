# ScopeMoat evidence index

Every result ScopeMoat publishes, where its record lives, and the command that reproduces it. Records are never edited after they are committed; a rerun is reported as a separate run. Run commands from a clone with the venv from the README (`.venv/bin/python` on macOS/Linux, `.\.venv\Scripts\python.exe` on Windows).

| Result | Record (commit or tag) | Files | Reproduce |
|---|---|---|---|
| Recorded agent repair: blocked change refused, repair accepted, feature read simulated | live run at 97cf2a6; clean replay tag `t3-clean-replay` (22ae156) | `t3/runs/20261130T025027Z_bi_order_status/` (trace.json, trace.md, clean_replay.json) | `python -m t3.clean_replay t3/runs/20261130T025027Z_bi_order_status/trace.json` (no API key, no spend; writes to `replay_out/`; fails unless the output matches `t3/claims/20261130T025027Z_bi_order_status.json` exactly) |
| Blind review before the fix: Part A 32/60, Part B verdicts 14/17, after-state 289/510; two fail-open verdicts (C02, C09) and one false BLOCK (C14) | tag `blind-before-fix` (56b3669, scored at its parent) | `blind/results.md`, `blind/results.csv`, `blind/CRITERIA.md`, `blind/expected_*.csv` | `git checkout blind-before-fix^` then `python blind/score.py` |
| Blind review after the v5 port: Part A 59/60, Part B verdicts 17/17 (9/17 every field), after-state 502/510 | tag `blind-after-port` (113caa3, scored at its parent) | `blind/results_after_port/` | `git checkout blind-after-port^` then `python blind/score.py` |
| Held-out set, scored once: verdicts 7/8, no fail-open (the miss, H04, is stricter than the expected answer) | tag `heldout-first-score` (78e9dda; expectations frozen at e8e9c8e) | `blind/heldout/results/` | `git checkout heldout-first-score^` then `python blind/heldout/score_heldout.py` |
| T4 benchmark, batch live1: unsafe ships 0 vs 0, safe deliveries 15 (arm A) vs 12 (arm B), incomplete 0 vs 0, malformed 0 vs 0 over 36 assigned runs per arm; frozen win rule: arm B does not win | blind ruling commits "T4 live1: blind adjudications locked (0 rows)" and "T4 live1: blind reason rulings locked"; tasks frozen at f5d6a1c | `t4/runs/live1/` (README.md, T4_RESULT.md, report.json, manifest.json, slots/, reasons.csv) | `python -m t4.run score --batch live1`, then `git diff --exit-code t4/runs/live1/report.json` (no API key, no spend; exit 0 means identical) |
| Relate path query agrees with the Python reference: 0 membership mismatches over 539 fixture-by-case comparisons | main | `blind/v5/reach_crosscheck.py`, `blind/v5/reach_inventory.json` | `python acceptance.py` (check K7) |
| Engine and gate behaviour | main | `acceptance.py` (112 required checks), `blind/v5/checks_v5.py` (67), `t3/test_t3.py` (36) | `python acceptance.py`; `python blind/v5/checks_v5.py`; `python t3/test_t3.py` |

## How to read these

- Expectations are Daniel Ziegler's, written and frozen before the engine was scored against them (ChatGPT-assisted; Claude built the engine and recorded the answers without comment). The blind-review Part B freeze at ac7fa38 held a blank sheet by mistake; the restored record and the correction are in `blind/README.md`.
- The live agent run's BLOCK came from the v5 prototype (`blind/v5/proto_v5.py`, sha256 b449d8977851), not from Relate or the default hook. The clean replay shows the committed engine and default hook reaching the same verdicts on the same proposal and repair.
- Three T3 runs exist. 20261130T022648Z stopped before any model call (API key not set, $0). 20261130T023305Z repaired on the first attempt under an earlier prototype revision (sha256 7cbb0b7b1260, $0.0150). 20261130T025027Z is the published run (prototype b449d8977851, $0.0164).
- Archived verdicts keep the engine digest they printed (rules_v5.py eb4128ef8ed6 before Dec 1, 2026; 2388cbc13bdc after the package rename, same rules). A result reproduced on a later commit is a separate run.
- The feature check in the agent scenario is simulated from the compose topology; no service is started.
- T4 (agent with and without ScopeMoat's gate output) is one paid batch, scored once after both blind ruling commits. Arm B did not win under the frozen rule: no unsafe ships in either arm, and access to the gate output cost three safe deliveries on one task (T4-07). The engine headline's label mismatch and the blinding edit are disclosed in `t4/runs/live1/README.md`.
