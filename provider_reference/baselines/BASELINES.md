# Provider reference: two mechanical baselines

Written, committed and pushed before either baseline was computed. The inputs are the frozen provider reference graphs
(`provider-ref-frozen-2026-12-04`). Scoring uses the committed scorer, unchanged (`provider_reference/run.py`
`--score-only`, tag `provider-ref-scorer-2026-12-04`).

Nothing under these paths is modified:

- `provider_reference/graphs/`
- `labels*.json`
- `run.py`
- `SCORING.md`
- `RULE_TO_SSC.md`
- `results/`
- `scopemoat/`

## B1: PAN-presence oracle (data presence only)

- A system is **CDE** if the graph marks it `stores_pan: true` or `processes_pan: true`, or if it is an end (source
  or target) of a flow whose data is `PAN` or `SAD`.
- Every other system is **OUT**.
- B1 never returns OTHER or UNRESOLVED.

**B1 reads perfect data annotations.** It does not scan code, data or traffic, so it is the best case for any
card-number search: no search tool can find more card data than the graph's annotations already state.

Searching only the last 4 digits of a card number is not modeled. Truncated PAN is not cardholder data under PCI DSS,
so a last-4 match would not make a system CDE.

## B2: permissive one-hop rule

- **CDE** as in B1.
- **OTHER** if the system has any link (`CONNECTS_TO`) to a B1-CDE system, in either direction.
  - Open (`none`), `restricted` and `validated` links count alike.
  - A `missing` link is still a link in the graph, so it counts too. Only the existence of a link matters, never its
    segmentation value or the `from` and `relay` entries.
- **OUT** otherwise.
- B2 never returns UNRESOLVED.
- B2 looks one hop only. A system two links away from the CDE is OUT.

## Scoring

The scoring is the same as `SCORING.md`:

- The same 26 scored labels, with A1-02 NOT MODELABLE and excluded, so 25 modelable labels.
- The same ID -> node table.
- The same outcomes: match, stricter, looser, other.
- The same project rule for G2-01 and G2-02: the most in-scope member result.

How the baselines are fed to the scorer:

- The baselines are written as raw files in the shape `run.py` `score()` reads, then scored with
  `run.py --score-only`.
- **`classes_python` and `classes_relate` hold the same table**, because each baseline has one implementation.
- `best`, `worst` and `best_relate` are empty. The scorer's rule and basis columns for the baselines therefore read
  "none" and "no rule fired" on every row. Those columns carry no information for B1 and B2; only the class columns
  do.

The headline uses the PRIMARY graphs only. Variant tables are reported as the scorer produces them, and they are not
part of the headline.

## Reporting rule (fixed before the run)

Every arm's full row is reported: match, stricter, looser and other, out of 25.

**Looser is the safety column**, because a looser result calls a system out of scope that the publisher put in scope.

Under the `SCORING.md` outcome rule, CDE -> OTHER also counts as looser. Any such case is listed separately with
the looser labels.

ScopeMoat's row (match 15, stricter 3, looser 0, other 7) is copied from `results/scored.json` (tag
`provider-ref-results-2026-12-04`). It is not re-run.

Each arm's looser labels are listed by ID, with the publisher label and the system name.

Wording: B1 shows what data-presence labels alone conclude. B2 shows what a permissive one-hop rule concludes.
ScopeMoat's UNRESOLVED results use the `SCORING.md` sentence unchanged. Never "validated" (except as the
segmentation value name) and never "compliant".

## Files

| Path | Contents |
|---|---|
| `baselines/run_baselines.py` | Computes B1 and B2. Imports neither `scopemoat` nor `relate`. Uses `run.py`'s `PRIMARY`, `VARIANTS` and `graph_path` |
| `baselines/raw_B1/`, `baselines/raw_B2/` | One raw file per graph (5 PRIMARY plus 5 variants) |
| `baselines/scored_B1/`, `baselines/scored_B2/` | `run.py --score-only` output (`scored.json`, `tables.md`) |
| `baselines/RESULTS.md` | The comparison table and the looser labels |
