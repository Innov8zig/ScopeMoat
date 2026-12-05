# ScopeMoat rules -> PCI SSC scoping criteria

Written and committed before any engine run on the provider reference cases. Every stricter or looser result in
`RESULTS.md` is explained through this table.

## Sources

| Short name | Document |
|---|---|
| **SSG** | PCI SSC, Information Supplement: Guidance for PCI DSS Scoping and Network Segmentation, v1.1 (May 2017) |
| **MNA** | PCI SSC, Information Supplement: PCI DSS Scoping and Segmentation Guidance for Modern Network Architectures (September 2024) |
| **C-codes** | The approved criteria card `blind/CRITERIA.md`, each traced there to SSG/MNA/PCI DSS |

Where the references come from:

- SSG section and page references are taken from `blind/CRITERIA.md` and the `scopemoat/engine.py` docstring. They
  were not re-read for this file.
- Where those sources record only a page, only a page is given.
- MNA section and page references are taken from `origin/ssc-reference-examples:experiments/ssc_2024/labels.json`.
  Daniel checked the pages there against the official copy.

## Rules that produce a scope result

Rules are taken from `scopemoat/rules_v5.py` `scope_of` (category: `engine.CDE_RULES` = R1, R1S, R2 give CDE; every
other rule gives OTHER).

| Rule | Result | Fires when (rules_v5) | PCI SSC criterion it implements | SSG v1.1 | MNA 2024 |
|---|---|---|---|---|---|
| R1 | CDE | System flagged stores_pan/processes_pan, or either end of a PAN/SAD flow | C1a: stores, processes or transmits account data | Section 3, p. 11 (CDE systems category); PCI DSS v4.0.1 Sections 2, 4, App. G | 9.2.4, p. 33 (storage holding account data is in scope) |
| R1S | CDE | Same zone as an R1 system, with an open direction between them | C1c: same network segment as a system handling account data | Section 3, p. 11 | n/a |
| R2 | CDE | Open (`none`) link in either direction to an R1 system, different zone | C1b: unrestricted connectivity to a system handling account data | Section 3, pp. 11-12 (C7c); PCI DSS v4.0.1 App. G (CDE) | p. 4 |
| R2C | OTHER | Open or restricted link in either direction to any CDE system (R1, R1S, R2) | C2a: connected-to, including restricted connectivity; port limits do not remove scope | pp. 7, 11 (Section 3) | Section 3 serverless example, p. 6 ("connected to and in-scope"); 9.2.1 Proxy Pattern, pp. 30-31 (proxy in scope) |
| R3 | OTHER | Recorded SECURES edge to a CDE system | C2c: provides security services to the CDE (identity, logging/monitoring, patching) or supports PCI DSS requirements for it | Section 3, p. 11; Section 4.1, pp. 15-18 (shared directory services example) | 7.1 DevOps/CI/CD, p. 24 (in scope by role) |
| R3U | OTHER (best case, only with a resolved impact fact) / worst case otherwise | Possible link to a SECURES provider of the CDE; impact on that provider unresolved | C2d: can affect the security of the CDE (with C2c) | Section 3, p. 11; PCI DSS v4.0.1 Section 4 | n/a |
| R4 | OTHER | Reaches a CDE system over a chain of open links, through relays that forward (no restricted hop on the path) | C2b: usable access path to the CDE through another system | Section 3, p. 11 (access through another system); p. 6 (flat networks); C3b, p. 13 (out of scope only if it cannot reach the CDE directly or through an in-scope system) | n/a |
| R4R | OTHER | As R4, but the route crosses a `restricted` hop. A restricted link forwards by default under `restricted_hops: in_scope` | C2b, jump-server case | Section 3, p. 11; Example 2, jump box and admin workstation, pp. 18-23 (Section 4.2) | 9.2.1, pp. 30-31 (a proxy that terminates connections; non-CDE systems out of scope only when verified) |
| RD | REVIEW finding, not a class | `evaluate()` only, for a proposed change whose effect depends on unresolved evidence | C7b, C7d | Section 3, p. 11; Section 3.1, p. 13 | p. 28 (revalidation after segmentation change) |

**R4R's default forwarding is ScopeMoat's policy, not SSC text.** The SSG basis for R4R is access through another
system (jump server). The default that a `restricted` link forwards traffic, with no recorded relay fact, is
Brightline decision C6b (`blind/CRITERIA.md`). The engine justifies it with SSG's "everything is in scope until
verified otherwise": p. 3 per CRITERIA.md C0, p. 4 per the `engine.py` docstring. The two page numbers differ and
are recorded as found. A result that depends on C6b must say so.

**RD cannot occur in this run.** RD is produced only when `evaluate()` judges a change. This run classifies baselines
with `rules_v5.classes`, so no label can carry RD.

## Results that no rule produces

| Result | Meaning in rules_v5 | PCI SSC criterion | SSG v1.1 |
|---|---|---|---|
| UNRESOLVED | In scope in the worst case (missing evidence open, unknown relay/impact facts resolved against the entity), not in the best case | C0 (in scope until verified), C3e (missing evidence cannot support OUT), C7b (withhold OUT when onward access is unknown) | p. 3 (C0); p. 7 (C3e); Section 3, p. 11 and Section 3.1, p. 13 (C7b) |
| OUT | In scope in neither case: no rule fires even with missing evidence treated as open | C3a-C3d: no account data, no path to the CDE directly or through an in-scope system, no C1/C2 criterion | pp. 11-13; Section 3.1, pp. 12-13 |

## MNA 2024 sections that bear on these cases

These are listed for explaining mismatches, not as rules.

| Section | Pages | Bears on | Status in `ssc_2024/labels.json` |
|---|---|---|---|
| 9.2.1 Proxy Pattern | 30-31 | A3 (API Gateway terminates and re-originates; A3-NE1). Proxy in scope; non-CDE systems out of scope when the traffic carries no account data, which "should be verified" | |
| 9.2.3 API Gateway | 32 | A3 | No classification stated; conditional on TLS interception. Recorded as not modeled |
| 9.2.4 Intermediate Managed Services | 33 | G2 (Pub/Sub, Dataflow carrying tokens) | Reader-side systems left to judgment |
| 3, serverless example | 6 | Connected-to systems in scope | |
