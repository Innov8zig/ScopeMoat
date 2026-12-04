# Provider reference graphs: primary and sensitivity variants

**PRIMARY is the headline.** The five files in `graphs/` (A1, A2, A3, G1, G2) are the primary input graphs. The run
reports its result on these files.

The files in `graphs/variants/` are sensitivity variants. Each one is a full copy of a primary graph with exactly one
encoding change, named in the file's `variant` header. A variant is reported only as a table of which labels change
relative to the primary. A variant is never substituted for the primary, never combined with other variants, and
never chosen after a run because its result scores better.

| Variant file | Primary | One change | Why it exists |
|---|---|---|---|
| `A3_r5_gw_noncde.json` | `A3.json` | `restricted` on api-gateway <-> non-cde-resource-via-api-gateway (primary: `missing`) | A3-R5 |
| `A3_r5_cde_gw.json` | `A3.json` | `restricted` on cde-vpc-resources <-> api-gateway (primary: `missing`) | A3-R5 |
| `A3_r5_both.json` | `A3.json` | `restricted` on both A3 links (primary: `missing` on both) | A3-R5 |
| `A1_gval_restricted.json` | `A1.json` | every `validated` value set to `restricted`: Non-PCI <-> PCI | G-VAL |
| `G1_gval_restricted.json` | `G1.json` | every `validated` value set to `restricted`: the target side of all 13 links | G-VAL |

- **A3-R5.** p. 35 calls API Gateway a segmentation boundary ("You can use API Gateway as the CDE boundary
  interface"; "its ability to act as a segmentation boundary"). It does not say which link carries the control.
- **G-VAL.** The sources state that traffic is blocked; none states that the control was tested. `validated` means
  a tested control (`scopemoat/engine.py` docstring); `restricted` is the closest value that does not claim a test.

## Values swapped in the G-VAL variants (`validated` -> `restricted`)

`A1_gval_restricted.json`, 3 values on one link:

| # | Link (a -- b) | Where |
|---|---|---|
| 1 | Non-PCI-Workload-Prod-Account -- PCI-Workload-Prod-Account | link `segmentation` field |
| 2 | same | `from[Non-PCI-Workload-Prod-Account]` (Non-PCI -> PCI) |
| 3 | same | `from[PCI-Workload-Prod-Account]` (PCI -> Non-PCI) |

`G1_gval_restricted.json`, 13 values, one per link. Each is the `from` value of the target side, the non-initiator.
No link `segmentation` field changes: every G1 link field is already `restricted`.

| # | Link (initiator -- target) | Where |
|---|---|---|
| 1 | user -- main-web-app | `from[main-web-app]` |
| 2 | user -- checkout-app | `from[checkout-app]` |
| 3 | main-web-app -- cart-db | `from[cart-db]` |
| 4 | main-web-app -- session-store | `from[session-store]` |
| 5 | main-web-app -- main-app-db | `from[main-app-db]` |
| 6 | main-web-app -- logging | `from[logging]` |
| 7 | checkout-app -- cart-db | `from[cart-db]` |
| 8 | checkout-app -- main-app-db | `from[main-app-db]` |
| 9 | checkout-app -- logging | `from[logging]` |
| 10 | checkout-app -- dns | `from[dns]` |
| 11 | checkout-app -- ntp | `from[ntp]` |
| 12 | checkout-app -- tokenization-service | `from[tokenization-service]` |
| 13 | checkout-app -- card-processor | `from[card-processor]` |

Neither encoding was picked. Ruling by Daniel on 2026-12-04, recorded in `GAPS.md`.

Report format for the run: one table per variant with the columns system, primary label, variant label. List only the
systems whose label differs.
