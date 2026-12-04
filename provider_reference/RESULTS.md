# Provider reference results: ScopeMoat on AWS and Google Cloud reference architectures

**Against 25 modelable scope labels published by AWS and Google Cloud (26 scored; A1-02 not modelable), ScopeMoat
matched 15. In 3 places it was stricter than the provider; in 0 places it was looser; 7 returned another result.**

All 7 other results are UNRESOLVED: ScopeMoat withheld OUT: in scope only if missing evidence is treated as open
(fails closed).

This is a scope model run on published provider reference architectures. It is not a QSA assessment. The
publishers did not review these results.

## Run record

| Item | Value |
|---|---|
| Frozen inputs | tag `provider-ref-frozen-2026-12-04` = 3960950f161a5587266b62f618986431e7de9d4d. Labels, addendum and graphs were unchanged; the frozen-path diff was empty |
| Scorer | tag `provider-ref-scorer-2026-12-04` -> commit bbe7585c4e4933ca0bd3c1713ceb9804d3d6614d. Committed and pushed before the run. The remote `^{}` line was checked |
| How it was scored | `SCORING.md` |
| Rule to SSC map | `RULE_TO_SSC.md` |
| Run | `provider_reference/run.py`, run once, exit 0 |
| Preflight | All 10 graph sha256 equal to the freeze tag; `toy_engine_check: ok` |
| Raw output | `results/raw/`, written before scoring |
| Scored output | `results/scored.json`, `results/tables.md` |
| Python vs Relate provider | Agree on every system in all 10 graphs |
| Cold recount | Subagent per `SCORING.md` §8, given only `results/raw/*.json`, `labels.json`, `labels_addendum.json` and `graphs/G2.json`. It counted equal 15, further 3, less far 0, other 7: identical to the scorer. **Not disputed.** |

### Environment

From `results/raw/ENVIRONMENT.txt`:

| Item | Value |
|---|---|
| Interpreter | `C:\Users\danzi\Tools\ScopeGuard\.venv\Scripts\python.exe` |
| Python | 3.14.6 (Anaconda build, MSC v.1942, 64-bit) |
| relate package | 1.4.0 |
| `relate --version` | "Relate v1.4.0" |
| pip freeze | `PyYAML==6.0.3`, `relate-db==1.4.0` |

The engine sha256 values in the raw records are of the Windows working copy (CRLF line endings); the git blobs at the
tag are byte-identical in content with LF endings.

Checked after the run. Each working copy, with CRLF converted to LF, equals its blob. Blob sha256 at
`provider-ref-scorer-2026-12-04`:

| File | Blob sha256 |
|---|---|
| engine.py | `5bcef4968e3842bbe28142efafd7490f372b720c14b222a2bb0d487ea74e35fc` |
| rules_v5.py | `e02fb5cfdadefbadef47e5e760e4956ca6b2653d31a80d8f95ff3cc392a0b682` (the commit gate prints `e02fb5cfdade`) |
| reach.py | `cb95dfa4d2341817fa6c452e1aa9769877336027956a20cf06ee17a911d714bd` |
| store.py | `0de789670e2eedf16f06e5bba6d872fb7d5d7269e7138336c545064fcdd86f1a` |

## Per-label results (PRIMARY graphs)

The engine column is the Python classification. The Relate provider gave the same value in every row. The full basis
text for each row is in `results/tables.md`.

| Label | System | Publisher | Engine | Outcome | Rule | Engine basis |
|---|---|---|---|---|---|---|
| A1-01 | PCI-Workload-Prod-Account | CDE | CDE | match | R1 | stores or processes card data |
| A1-02 | Management-Account | OTHER | OUT | **not modelable** (excluded) | none | in neither best- nor worst-case scope: no rule fired (GAPS.md A1-NE1: no admin-plane edge) |
| A1-03 | Security-Tooling-Prod-Account | OTHER | OTHER | match | R3 | provides security services to CDE system (Security-Tooling-Prod-Account -> PCI-Workload-Prod-Account) |
| A1-04 | Log-Archive-Prod-Account | OTHER | UNRESOLVED | other | none (worst case: R2) | ScopeMoat withheld OUT: in scope only if missing evidence is treated as open (fails closed). Worst case: Log-Archive-Prod-Account -> PCI-Workload-Prod-Account |
| A1-05 | Shared-Services-Prod-Account | OTHER | OTHER | match | R2C | connected to CDE system (Shared-Services-Prod-Account -> PCI-Workload-Prod-Account) |
| A1-06 | Network-Prod-Account | OTHER | OTHER | match | R2C | connected to CDE system (Network-Prod-Account -> PCI-Workload-Prod-Account) |
| A1-07 | Non-PCI-Workload-Prod-Account | OUT | OUT | match | none | no rule fired |
| A1-08 | PCI-Workload-Test-Account | OUT | OUT | match | none | no rule fired |
| A1-09 | Non-PCI-Workload-Test-Account | OUT | OUT | match | none | no rule fired |
| A1-10 | Security-Tooling-Test-Account | OUT | OUT | match | none | no rule fired |
| A1-11 | Shared-Services-Test-Account | OUT | OUT | match | none | no rule fired |
| A1-12 | Network-Test-Account | OUT | OUT | match | none | no rule fired |
| A1-13 | Other-Accounts | OUT | OUT | match | none | no rule fired |
| A2-01 | cde-account | CDE | CDE | match | R1 | stores or processes card data |
| A2-02 | connected-account | OTHER | UNRESOLVED | other | none (worst case: R2) | ScopeMoat withheld OUT: in scope only if missing evidence is treated as open (fails closed). Worst case: connected-account -> cde-account |
| A2-03 | out-of-scope-account | OUT | UNRESOLVED | other | none (worst case: R2C) | ScopeMoat withheld OUT: in scope only if missing evidence is treated as open (fails closed). Worst case: out-of-scope-account -> connected-account |
| A3-01 | api-gateway | OTHER | UNRESOLVED | other | none (worst case: R2) | ScopeMoat withheld OUT: in scope only if missing evidence is treated as open (fails closed). Worst case: api-gateway -> cde-vpc-resources |
| A3-05 | non-cde-resource-via-api-gateway | OUT | UNRESOLVED | other | none (worst case: R2C) | ScopeMoat withheld OUT: in scope only if missing evidence is treated as open (fails closed). Worst case: non-cde-resource-via-api-gateway -> api-gateway |
| G1-01 | checkout-app | CDE | CDE | match | R1 | stores or processes card data |
| G1-02 | tokenization-service | CDE | CDE | match | R1 | stores or processes card data |
| G1-03 | main-web-app | OUT | OTHER | **stricter** | R2C | connected to CDE system (main-web-app -> user) |
| G1-04 | cart-db | OUT | OTHER | **stricter** | R2C | connected to CDE system (cart-db -> checkout-app) |
| G1-05 | session-store | OUT | OUT | match | none | no rule fired |
| G1-06 | main-app-db | OUT | OTHER | **stricter** | R2C | connected to CDE system (main-app-db -> checkout-app) |
| G2-01 | transaction-processing-project | OTHER | UNRESOLVED | other | members: worst case R2 / R2C / R4 | ScopeMoat withheld OUT: in scope only if missing evidence is treated as open (fails closed). Members: pubsub (worst R2), dataflow (R2C), fulfillment-service (R2C), inventory-db (R4), transaction-db (R4), looker (R4); all UNRESOLVED |
| G2-02 | webapp-project | OUT | UNRESOLVED | other | members: worst case R4 | ScopeMoat withheld OUT: in scope only if missing evidence is treated as open (fails closed). Members: ecommerce-webapp (worst R4), ecommerce-db (R4); both UNRESOLVED |

Totals over the 25 labels (A1-02 excluded):

| Outcome | Count |
|---|---|
| match | 15 |
| stricter | 3 |
| looser | 0 |
| other result | 7 (all UNRESOLVED) |

## Stricter results

All three are in Google Figure 3 (G1). The rule is R2C.

**What R2C implements:** C2a, connected-to. A system with connectivity to or from any CDE system, including
restricted connectivity, is in scope; port limits do not remove it (SSG v1.1 Section 3, pp. 7, 11). In the 2024 MNA:
the Section 3 serverless example (p. 6) and 9.2.1 (pp. 30-31).

R2C fires on a possible link in **either** direction (`rules_v5.scope_of`: `possible(s, c) or possible(c, s)`). The
direct rules do not model which side initiates (`engine.py` docstring, "Link direction is not modeled").

### G1-03 main-web-app (publisher OUT, engine OTHER)

- **Basis:** R2C through `user`, not through checkout-app.
- **Why `user` is CDE:** `user` is CDE under R1 because it is an end of the PAN flows user <-> checkout-app. R1
  marks both ends of a PAN flow. It does this even though `user` has `stores_pan/processes_pan: false`
  (GAPS.md G-SEED, G-DATA; review item G1-R6).
- **The link:** `user -> main-web-app` is `restricted`, and R2C counts it.
- **GAPS items that bear on it:**
  - **G-VAL**: the reverse direction main-web-app -> user is recorded `validated` from a "blocked by segmentation"
    statement. R2C uses the user-initiated direction, so G-VAL does not change this result. The
    `G1_gval_restricted` variant leaves G1-03 at OTHER.
  - G-DIR does not apply: both directions are stated in G1.
- **How the mismatch comes about:** the engine treats the cardholder endpoint as a CDE system, so the public web app
  the cardholder also uses becomes "connected-to". The publisher's Figure 3 does not.

### G1-04 cart-db (publisher OUT, engine OTHER)

- **Basis:** R2C through checkout-app (CDE, R1).
- **The link:** `checkout-app -> cart-db` is `restricted`; checkout-app reads a cart ID. `cart-db -> checkout-app`
  is `validated`.
- **GAPS items that bear on it:**
  - **G-RW**: the source's "R" (read-only, from the caller's side) cannot be expressed. The link is a connection
    checkout-app may initiate.
  - **G-VAL**: the blocked reverse direction is recorded as a tested block, which the source does not state.
- **How the mismatch comes about:** an outbound connection initiated by the CDE puts the target in scope under R2C.
  The C2a card says such a connection "is assessed, but it does not by itself establish reciprocal access".

### G1-06 main-app-db (publisher OUT, engine OTHER)

- **Basis:** R2C through checkout-app (CDE, R1).
- **The link:** `checkout-app -> main-app-db` is `restricted`; it is a write-only database service account.
  `main-app-db -> checkout-app` is `validated`.
- **GAPS items that bear on it:** **G-RW** (the "W" permission cannot be expressed) and **G-VAL**, the same as
  G1-04.

None of the three depends on the C6b default for restricted hops: R2C is a direct rule.

## Looser results

None.

## Other results (UNRESOLVED, not matched)

Each of these is UNRESOLVED: ScopeMoat withheld OUT: in scope only if missing evidence is treated as open (fails
closed).

What UNRESOLVED means against the SSC is in `RULE_TO_SSC.md`: C0 and C3e (missing evidence cannot support OUT), and
C7b. Every one comes from links recorded `missing` because the source states the connection but not its control
(GAPS.md **G-SEG**).

| Label | Why the class depends on missing evidence | GAPS items |
|---|---|---|
| A1-04 | PCI <-> Log-Archive is `missing` both ways | G-SEG, G-DIR |
| A2-02 | The peerings are `missing` | G-SEG |
| A2-03 | Its peering with connected-account is `missing`, and connected-account is CDE in the worst case (R2). The recorded non-transitive relay does not stop R2C, a direct rule | G-SEG |
| A3-01 | Both links are `missing` | G-SEG, A3-NE1, A3-R5 |
| A3-05 | Both links are `missing`; the termination plus new connection is not expressible | G-SEG, A3-NE1, A3-R5 |
| G2-01 | All ten G2 links are `missing`; the CHD check before publishing is not expressible | G-SEG, G-DIR, G2-NE1 |
| G2-02 | Same as G2-01 | G-SEG, G-DIR, G2-NE1 |

## Sensitivity variants

These were reported against PRIMARY and are not part of the headline. Each table lists only the systems whose engine
label differs from PRIMARY. The definitions are in `VARIANTS.md`.

### A3_r5_gw_noncde

`VARIANTS.md` A3-R5: `restricted` on api-gateway <-> non-cde-resource-via-api-gateway.

No system's engine label differs from PRIMARY.

### A3_r5_cde_gw

`VARIANTS.md` A3-R5: `restricted` on cde-vpc-resources <-> api-gateway.

| System | Label | Publisher | PRIMARY | Variant | Variant rule | Outcome |
|---|---|---|---|---|---|---|
| api-gateway | A3-01 | OTHER | UNRESOLVED | OTHER | R2C | other -> match |

### A3_r5_both

`VARIANTS.md` A3-R5: `restricted` on both A3 links.

| System | Label | Publisher | PRIMARY | Variant | Variant rule | Outcome |
|---|---|---|---|---|---|---|
| api-gateway | A3-01 | OTHER | UNRESOLVED | OTHER | R2C | other -> match |
| non-cde-resource-via-api-gateway | A3-05 | OUT | UNRESOLVED | OTHER | R4R | other -> stricter |

The A3-05 R4R path is non-cde-resource-via-api-gateway -> api-gateway -> cde-vpc-resources. **It depends on the C6b
default**: a `restricted` link forwards when no relay fact is recorded. That is ScopeMoat's policy, not SSC text
(`RULE_TO_SSC.md`). No relay is recorded for api-gateway because termination plus a new connection is not
expressible (A3-NE1).

### A1_gval_restricted

`VARIANTS.md` G-VAL: every `validated` value set to `restricted` on Non-PCI <-> PCI.

| System | Label | Publisher | PRIMARY | Variant | Variant rule | Outcome |
|---|---|---|---|---|---|---|
| Non-PCI-Workload-Prod-Account | A1-07 | OUT | OUT | OTHER | R2C | match -> stricter |

The basis is connected to CDE system (Non-PCI-Workload-Prod-Account -> PCI-Workload-Prod-Account). A restricted link
to the CDE is connected-to under C2a.

### G1_gval_restricted

`VARIANTS.md` G-VAL: every `validated` value on the target side of all 13 G1 links set to `restricted`.

| System | Label | Publisher | PRIMARY | Variant | Variant rule | Outcome |
|---|---|---|---|---|---|---|
| session-store | G1-05 | OUT | OUT | OTHER | R4R | match -> stricter |

The R4R path is session-store -> main-web-app -> cart-db -> checkout-app. **It depends on the C6b default** for
restricted hops.

## Sealed prediction (labels_addendum.json `sealed_prediction_update`: likely stricter)

| Label | Predicted | Result | Held? |
|---|---|---|---|
| A3-05 | stricter | UNRESOLVED (other) | **No**: ScopeMoat withheld OUT but did not place it in scope. It becomes stricter only in the `A3_r5_both` variant, which does not count |
| G1-03 | stricter | OTHER (stricter) | **Yes** |
| G1-04 | stricter | OTHER (stricter) | **Yes** |
| G1-06 | stricter | OTHER (stricter) | **Yes** |

3 of 4 held. All 3 stricter results in PRIMARY were among the predicted labels; there was no unpredicted stricter
result.

### Notes recorded after sealing (not part of the prediction)

- **A3-05:** SSC 2024 (MNA) 9.2.1 Proxy Pattern (pp. 30-31) bears on it. A proxy that terminates connections is in
  scope, and non-CDE systems behind it are out of scope when the traffic carries no account data, which "should be
  verified".
  - ScopeMoat cannot express termination plus a new connection (A3-NE1). With the links `missing` (G-SEG), it
    withholds OUT rather than reaching the publisher's OUT.
  - MNA 9.2.3 API Gateway (p. 32) states no classification.
- **G2-02:** G2-02 was expected to be stricter because of G2-NE1. Content inspection by Sensitive Data Protection is
  not expressible. This expectation was recorded after sealing and is not part of the prediction.
  - Result: UNRESOLVED (other), not stricter. Both webapp-project members reach the CDE only in the worst case, over
    `missing` links (R4).

## Unscored structure nodes (PRIMARY; reported, not scored)

| Case | Node | Engine | Rule |
|---|---|---|---|
| A1 | internet | OTHER | R2C |
| A3 | cde-vpc-resources | CDE | R1 (CDE seed) |
| G1 | user | CDE | R1 (end of PAN flows; see G1-03) |
| G1 | card-processor | CDE | R1 (end of PAN flows) |
| G1 | dns, logging, ntp | OTHER | R2C |
| G2 | cde-project | CDE | R1 (CDE seed) |
| G2 | cloud-dlp | UNRESOLVED | none (worst case: R4) |
