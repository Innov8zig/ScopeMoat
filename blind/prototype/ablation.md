# Prototype v3 ablation matrix

Each rule switched off in turn. A rule whose removal breaks no check is untested.

| Rule off | Checks that fail |
|---|---|
| R-A | a1, e2 |
| R-B | d2, d4, d5, d6, e3 |
| R-C | b1, b2, c2, d1, d2, d3, d5, e1 |
| R-D | d1, d2, d3, d5 |
| R-E | e1 |
| F1 | c1, c3, e1 |

Proposed rules, scored:

- Part A: 60/60 classifications match
- Part B: 17/17 verdicts match; 16/17 fully match
- Part B: 510/510 after-state system classifications match

With optional R-F on:

- Part A: 60/60 classifications match
- Part B: 15/17 verdicts match; 14/17 fully match
- Part B: 494/510 after-state system classifications match
- checks broken by R-F: a1, d2, d3, e2
