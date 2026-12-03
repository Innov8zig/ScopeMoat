# Transit search: pinned benchmark and the search-size guard

## Why this exists

The transit rule (R4/R4R) is answered by one Cypher query in Relate (`scopemoat/reach.py`, `PATH_QUERY`). Relate 1.4.0 answers it by enumerating every candidate trail and then keeping the best one per system. On a flat zone whose systems record that they forward traffic, the number of trails grows exponentially. An independent review (Dec 2, 2026) found this, and we reproduced it.

We tried Cypher's shortest-path forms first. In relate-db 1.4.0, `ANY SHORTEST`, `ALL SHORTEST`, `SHORTEST 1` and `shortestPath` all slow down the same way on this fixture: about 0.2 s at 6 forwarding systems, 3 to 6 s at 7, and over 30 s at 8. So rewriting the query to SHORTEST does not fix it on this Relate version, and the query is unchanged.

Instead, before the query runs, ScopeMoat counts the trails it would explore, using the same hop rules: first hop of eligible segmentation into a non-CDE system, later hops eligible and forwarded, no relationship repeated. The count stops at 50,000 (`SEARCH_CAP`). Above the cap the query is not run, and the verdict is REVIEW REQUIRED (fail closed).

## Pinned fixture, machine and method

- Fixture: `python perf/forwarding_clique.py N [OUTDIR]`. It builds one CDE system s0, s1 with a restricted link to s0, a flat, fully connected zone s2..sN, and every link recording that both ends forward traffic. An outside system x joins s3. Expected result: x enters scope through the restricted hop, on the path x -> s3 -> s2 -> s1 -> s0 (BLOCK), when the search is small enough to run.
- Method: `python perf/bench.py [N ...]`. Each run is a fresh `python -m scopemoat check` process started from a fresh wrapper process. The benchmark reports wall clock plus peak memory (ru_maxrss of that run), as the median of 3 runs and the largest peak. Each run is capped at 120 s and, on Linux, 5 GB.
- Machine: Linux cloud VM, 2 vCPU Intel Xeon 2.10 GHz, 7 GB RAM, Python 3.13.18, relate-db 1.4.0.

## Results on that machine (Dec 2, 2026)

| Forwarding systems | Before the guard | With the guard |
|---|---|---|
| 5 | BLOCK, about 0.6 s, 92 MB (about 14,600 trails) | BLOCK, 0.57 s, 93 MB; same path x -> s3 -> s2 -> s1 -> s0 |
| 6 | BLOCK after 23 s, 2.7 GB (about 631,000 trails) | REVIEW REQUIRED, 0.12 s, 37 MB; query not run |
| 7 | killed: out of memory | REVIEW REQUIRED, 0.13 s, 37 MB; query not run |
| 20 | not attempted | REVIEW REQUIRED, 0.18 s, 39 MB; query not run |

These are observed results for this fixture on this machine. The guard measures the search itself, not the graph size: a long chain or a ring of many systems explores few trails and still runs. Shipped data and every test fixture explore fewer than 100 trails. The K7 cross-check (539 fixture-by-case comparisons plus 180 random graphs) shows 0 membership mismatches with the guard in place.

## What the guard covers, and what it does not

- Covers: any evaluation whose transit search would exceed 50,000 candidate trails. It returns REVIEW REQUIRED quickly instead of exhausting memory, and the hook refuses the commit.
- Does not: answer those cases. A human reviews them. Making the answer itself fast needs a different query strategy (for example, a hop-by-hop frontier search). That is deferred and not part of this submission.
- Acceptance: P1 (5 systems: same BLOCK and path), P2 (6 and 20 systems: REVIEW REQUIRED from the guard in under 5 s), P3 (the count matches an independent enumeration and stops at the cap).
