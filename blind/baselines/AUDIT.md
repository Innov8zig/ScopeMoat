# Independent audit (separate agent, Dec 2 evening)
Verdict: numbers reproduce exactly; publication rule met (ScopeMoat 36, N1 24, N2 20 of 40; margin 12; no ScopeMoat-only false PASS).
- FREEZE.sha256 verifies; all 63 input blob ids match the staged files.
- Independent re-implementation of N1 and N2 from FREEZE.md text: 41/41 agreement (40 cases plus demo).
- Engine re-run on suites 1 and 2: 25/25; suite 3 verdicts all read from t4/runs/live1/engine.json by parsed-compose match.
- run.py goes beyond the text in four places (pair-merged edges, undirected removal, node stubs, default network); none changes a result. FREEZE is silent on whether SENDS counts for N2; run.py excludes it, which favors the baseline (including it drops N2 to 14).
- Main objection: the baselines cannot return REVIEW and 14 of 40 expected verdicts are REVIEW. On the 26 BLOCK/PASS cases N1 gets 24, ScopeMoat 23. Also: answer key written by the entrant; suite 1 used to develop the rules (untuned suites 19 vs 13); n=40 on one fictional topology; T4-11 and T4-12 are guaranteed baseline misses.
- Required wording: do not use "36 vs 24" without the BLOCK/PASS versus REVIEW breakdown.
