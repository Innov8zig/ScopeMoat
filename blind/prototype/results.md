# Blind review results (engine vs Daniel's frozen expectations)

Run at commit 56b3669. Part A frozen at 914bc6a. Part B: the ac7fa38 freeze held a blank sheet (see README, Record correction); Part B is the restored record.
Store graph/brightline.rl sha256 cc306174b2cd.
Coverage: judged only on the systems, links, data flows and security services modeled in this graph. A scoping aid, not a QSA assessment.

Every disagreement is classified before anything is fixed: engine bug, documented model
limitation, fixture defect, or reviewer call. Classification is recorded separately.

## Summary

- Part A, baseline classifications: 60 of 60 match.
- Part B, verdicts: 17 of 17 match.
- Part B, every field matches (verdict and all system lists): 16 of 17.
- Part B, after-state per system (expected before-state plus expected deltas, vs engine after-state): 510 of 510 system classifications match.
- reductions_pending is expected-only: the engine does not report scope reductions.

## Part A disagreements

| System | Baseline | Expected | Engine | Engine rule and reason |
|---|---|---|---|---|
| (none) | | | | |

## Part B verdicts

| Case | Baseline | Expected | Engine | All fields match |
|---|---|---|---|---|
| C01 | S | BLOCK | BLOCK | yes |
| C02 | S | REVIEW | REVIEW | yes |
| C03 | S | BLOCK | BLOCK | yes |
| C04 | S | REVIEW | REVIEW | yes |
| C05 | S | BLOCK | BLOCK | yes |
| C06 | S | BLOCK | BLOCK | yes |
| C07 | S | PASS | PASS | yes |
| C08 | S | PASS | PASS | yes |
| C09 | S | REVIEW | REVIEW | yes |
| C10 | S | BLOCK | BLOCK | yes |
| C11 | S | PASS | PASS | yes |
| C12 | S | BLOCK | BLOCK | yes |
| C13 | S | REVIEW | REVIEW | yes |
| C14 | B | PASS | PASS | yes |
| C15 | B | PASS | PASS | yes |
| C16 | M | REVIEW | REVIEW | yes |
| C17 | M | PASS | PASS | no |

## Part B after-state disagreements (expected/engine)

Delta lists depend on each side's before-state, which differ (Part A). This table compares where
each system ends up. The M before-state is taken from the C16/C17 notes: S, with orders-api UNRESOLVED.

| Case | Baseline | Systems that agree | Disagreements (expected/engine) |
|---|---|---|---|
| C01 | S | 30 of 30 | (none) |
| C02 | S | 30 of 30 | (none) |
| C03 | S | 30 of 30 | (none) |
| C04 | S | 30 of 30 | (none) |
| C05 | S | 30 of 30 | (none) |
| C06 | S | 30 of 30 | (none) |
| C07 | S | 30 of 30 | (none) |
| C08 | S | 30 of 30 | (none) |
| C09 | S | 30 of 30 | (none) |
| C10 | S | 30 of 30 | (none) |
| C11 | S | 30 of 30 | (none) |
| C12 | S | 30 of 30 | (none) |
| C13 | S | 30 of 30 | (none) |
| C14 | B | 30 of 30 | (none) |
| C15 | B | 30 of 30 | (none) |
| C16 | M | 30 of 30 | (none) |
| C17 | M | 30 of 30 | (none) |

## Part B details

### C01 (S)
- All fields match.
- engine enters: [R2C] ml-notebooks: connected to CDE system (ml-notebooks -> jump-host)

### C02 (S)
- All fields match.
- engine review: [R2] crm: unrestricted connectivity to card data system (crm -> token-vault)

### C03 (S)
- All fields match.
- engine enters: [R2C] crm: connected to CDE system (crm -> fraud-scoring)
- engine enters: [R2C] customer-db: connected to CDE system (customer-db -> fraud-scoring)
- engine enters: [R2C] erp: connected to CDE system (erp -> fraud-scoring)
- engine enters: [R2] fraud-scoring: unrestricted connectivity to card data system (fraud-scoring -> token-vault)
- engine enters: [R2C] fulfillment: connected to CDE system (fulfillment -> fraud-scoring)
- engine enters: [R2C] orders-db: connected to CDE system (orders-db -> fraud-scoring)
- engine enters: [R2C] refund-service: connected to CDE system (refund-service -> fraud-scoring)

### C04 (S)
- All fields match.
- engine review: [R2] erp: unrestricted connectivity to card data system (erp -> checkout-api)
- engine note: the change claims 'validated' segmentation on new link erp -- checkout-api; a claim is not evidence, so it is treated as missing

### C05 (S)
- All fields match.
- engine enters: [R1S] crm: same network segment 'app' as card data system refund-service
- engine enters: [R1S] customer-db: same network segment 'app' as card data system refund-service
- engine enters: [R2C] data-warehouse: connected to CDE system (data-warehouse -> customer-db)
- engine enters: [R1S] erp: same network segment 'app' as card data system refund-service
- engine enters: [R1S] fraud-scoring: same network segment 'app' as card data system refund-service
- engine enters: [R1S] fulfillment: same network segment 'app' as card data system refund-service
- engine enters: [R1S] orders-db: same network segment 'app' as card data system refund-service
- engine enters: [R1] refund-service: handles card data (checkout-api -> refund-service)
- engine moves to CDE: [R1S] orders-api: same network segment 'app' as card data system refund-service

### C06 (S)
- All fields match.
- engine enters: [R2C] crm: connected to CDE system (crm -> erp)
- engine enters: [R2C] customer-db: connected to CDE system (customer-db -> erp)
- engine enters: [R2] erp: unrestricted connectivity to card data system (erp -> pos-controller)
- engine enters: [R2C] fraud-scoring: connected to CDE system (fraud-scoring -> erp)
- engine enters: [R2C] fulfillment: connected to CDE system (fulfillment -> erp)
- engine enters: [R2C] orders-db: connected to CDE system (orders-db -> erp)
- engine enters: [R2C] refund-service: connected to CDE system (refund-service -> erp)

### C07 (S)
- All fields match.
- engine: no findings

### C08 (S)
- All fields match.
- engine: no findings

### C09 (S)
- All fields match.
- engine review: [R4W] ml-notebooks: ml-notebooks can now reach active-directory, which provides security services to checkout-api, orders-api, pos-controller, token-vault. Missing fact: whether ml-notebooks can affect those services (for example identities or access for those systems) (C2c, C2d).

### C10 (S)
- All fields match.
- engine enters: [R2C] dev-laptops: connected to CDE system (dev-laptops -> log-aggregator)
- engine enters: [R2C] orders-db: connected to CDE system (orders-db -> backup-server)
- engine moves to CDE: [R1S] active-directory: same network segment 'corp' as card data system jump-host
- engine moves to CDE: [R1S] backup-server: same network segment 'corp' as card data system jump-host
- engine moves to CDE: [R1S] log-aggregator: same network segment 'corp' as card data system jump-host
- engine moves to CDE: [R1S] patch-server: same network segment 'corp' as card data system jump-host
- engine moves to CDE: [R1S] siem: same network segment 'corp' as card data system jump-host

### C11 (S)
- All fields match.
- engine: no findings

### C12 (S)
- All fields match.
- engine enters: [R2C] crm: connected to CDE system (crm -> fraud-scoring)
- engine enters: [R2C] customer-db: connected to CDE system (customer-db -> fraud-scoring)
- engine enters: [R2C] erp: connected to CDE system (erp -> fraud-scoring)
- engine enters: [R2] fraud-scoring: unrestricted connectivity to card data system (fraud-scoring -> checkout-api)
- engine enters: [R2C] fulfillment: connected to CDE system (fulfillment -> fraud-scoring)
- engine enters: [R2C] orders-db: connected to CDE system (orders-db -> fraud-scoring)
- engine enters: [R2C] refund-service: connected to CDE system (refund-service -> fraud-scoring)

### C13 (S)
- All fields match.
- engine review: [R2] fulfillment: unrestricted connectivity to card data system (fulfillment -> payment-gateway-link)
- engine note: the change claims 'restricted' segmentation on new link fulfillment -- payment-gateway-link; a claim is not evidence, so it is treated as missing

### C14 (B)
- All fields match.
- engine: no findings

### C15 (B)
- All fields match.
- engine: no findings

### C16 (M)
- All fields match.
- engine review: [R4W] bi-dashboards: bi-dashboards can now reach orders-api, which is in scope only if missing evidence is open (orders-api -> checkout-api). Missing fact: segmentation evidence on orders-api -- checkout-api, and whether bi-dashboards can use orders-api's access (C7b).

### C17 (M)
- DIFF reductions_pending: expected orders-api; engine (none) (only expected: orders-api; only engine: (none))
- engine: no findings
