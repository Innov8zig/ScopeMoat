# Blind review results (engine vs Daniel's frozen expectations)

Run at commit e9bf794. Part A frozen at 914bc6a. Part B: the ac7fa38 freeze held a blank sheet (see README, Record correction); Part B is the restored record.
Store graph/brightline.rl sha256 18789fef3854.
Coverage: judged only on the systems, links, data flows and security services modeled in this graph. A scoping aid, not a QSA assessment.

Every disagreement is classified before anything is fixed: engine bug, documented model
limitation, fixture defect, or reviewer call. Classification is recorded separately.

## Summary

- Part A, baseline classifications: 60 of 60 match.
- Part B, verdicts: 17 of 17 match.
- Part B, every field matches (verdict and all system lists): 14 of 17.
- Part B, after-state per system (expected before-state plus expected deltas, vs engine after-state): 509 of 510 system classifications match.
- reductions_pending is expected-only: the engine does not report scope reductions.

## Part A disagreements

| System | Baseline | Expected | Engine | Engine rule and reason |
|---|---|---|---|---|
| (none) | | | | |

## Part B verdicts

| Case | Baseline | Expected | Engine | All fields match |
|---|---|---|---|---|
| C01 | S | BLOCK | BLOCK | yes |
| C02 | S | REVIEW | REVIEW | no |
| C03 | S | BLOCK | BLOCK | yes |
| C04 | S | REVIEW | REVIEW | no |
| C05 | S | BLOCK | BLOCK | yes |
| C06 | S | BLOCK | BLOCK | yes |
| C07 | S | PASS | PASS | yes |
| C08 | S | PASS | PASS | yes |
| C09 | S | REVIEW | REVIEW | yes |
| C10 | S | BLOCK | BLOCK | yes |
| C11 | S | PASS | PASS | yes |
| C12 | S | BLOCK | BLOCK | yes |
| C13 | S | REVIEW | REVIEW | no |
| C14 | B | PASS | PASS | yes |
| C15 | B | PASS | PASS | yes |
| C16 | M | REVIEW | REVIEW | yes |
| C17 | M | PASS | PASS | yes |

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
| C16 | M | 29 of 30 | orders-api UNRESOLVED/OTHER |
| C17 | M | 30 of 30 | (none) |

## Part B details

### C01 (S)
- All fields match.
- engine enters: [R2C] ml-notebooks: connected to CDE system (ml-notebooks -> jump-host)

### C02 (S)
- DIFF review: expected crm; engine crm; customer-db; erp; fraud-scoring; fulfillment; orders-db; refund-service (only expected: (none); only engine: customer-db; erp; fraud-scoring; fulfillment; orders-db; refund-service)
- engine review: [RD] crm: crm gains access through this change (crm -> token-vault). Missing fact: segmentation evidence on token-vault -> crm (none recorded). If it is resolved, crm is in scope (C7b).
- engine review: [RD] customer-db: customer-db is affected by this change without being part of it (customer-db -> crm). Missing fact: segmentation evidence on token-vault -> crm (none recorded). If it is resolved, customer-db is in scope (C7b, C7c).
- engine review: [RD] erp: erp is affected by this change without being part of it (erp -> crm). Missing fact: segmentation evidence on token-vault -> crm (none recorded). If it is resolved, erp is in scope (C7b, C7c).
- engine review: [RD] fraud-scoring: fraud-scoring is affected by this change without being part of it (fraud-scoring -> crm). Missing fact: segmentation evidence on token-vault -> crm (none recorded). If it is resolved, fraud-scoring is in scope (C7b, C7c).
- engine review: [RD] fulfillment: fulfillment is affected by this change without being part of it (fulfillment -> crm). Missing fact: segmentation evidence on token-vault -> crm (none recorded). If it is resolved, fulfillment is in scope (C7b, C7c).
- engine review: [RD] orders-db: orders-db is affected by this change without being part of it (orders-db -> crm). Missing fact: segmentation evidence on token-vault -> crm (none recorded). If it is resolved, orders-db is in scope (C7b, C7c).
- engine review: [RD] refund-service: refund-service is affected by this change without being part of it (refund-service -> crm). Missing fact: segmentation evidence on token-vault -> crm (none recorded). If it is resolved, refund-service is in scope (C7b, C7c).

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
- DIFF review: expected erp; engine crm; customer-db; erp; fraud-scoring; fulfillment; orders-db; refund-service (only expected: (none); only engine: crm; customer-db; fraud-scoring; fulfillment; orders-db; refund-service)
- engine review: [RD] crm: crm is affected by this change without being part of it (crm -> erp). Missing fact: segmentation evidence on checkout-api -> erp (none recorded). If it is resolved, crm is in scope (C7b, C7c).
- engine review: [RD] customer-db: customer-db is affected by this change without being part of it (customer-db -> erp). Missing fact: segmentation evidence on checkout-api -> erp (none recorded). If it is resolved, customer-db is in scope (C7b, C7c).
- engine review: [RD] erp: erp gains access through this change (erp -> checkout-api). Missing fact: segmentation evidence on checkout-api -> erp (none recorded). If it is resolved, erp is in scope (C7b).
- engine review: [RD] fraud-scoring: fraud-scoring is affected by this change without being part of it (fraud-scoring -> erp). Missing fact: segmentation evidence on checkout-api -> erp (none recorded). If it is resolved, fraud-scoring is in scope (C7b, C7c).
- engine review: [RD] fulfillment: fulfillment is affected by this change without being part of it (fulfillment -> erp). Missing fact: segmentation evidence on checkout-api -> erp (none recorded). If it is resolved, fulfillment is in scope (C7b, C7c).
- engine review: [RD] orders-db: orders-db is affected by this change without being part of it (orders-db -> erp). Missing fact: segmentation evidence on checkout-api -> erp (none recorded). If it is resolved, orders-db is in scope (C7b, C7c).
- engine review: [RD] refund-service: refund-service is affected by this change without being part of it (refund-service -> erp). Missing fact: segmentation evidence on checkout-api -> erp (none recorded). If it is resolved, refund-service is in scope (C7b, C7c).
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
- engine enters: [R1] refund-service: stores or processes card data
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
- engine review: [RD] ml-notebooks: ml-notebooks can now reach active-directory, which provides security services to pos-controller, token-vault, checkout-api. Missing fact: whether ml-notebooks can affect identities, access or the other security services active-directory provides for those systems (C2c, C2d).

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
- DIFF review: expected fulfillment; engine crm; customer-db; erp; fraud-scoring; fulfillment; orders-db; refund-service (only expected: (none); only engine: crm; customer-db; erp; fraud-scoring; orders-db; refund-service)
- engine review: [RD] crm: crm is affected by this change without being part of it (crm -> fulfillment). Missing fact: segmentation evidence on fulfillment -> payment-gateway-link (none recorded). If it is resolved, crm is in scope (C7b, C7c).
- engine review: [RD] customer-db: customer-db is affected by this change without being part of it (customer-db -> fulfillment). Missing fact: segmentation evidence on fulfillment -> payment-gateway-link (none recorded). If it is resolved, customer-db is in scope (C7b, C7c).
- engine review: [RD] erp: erp is affected by this change without being part of it (erp -> fulfillment). Missing fact: segmentation evidence on fulfillment -> payment-gateway-link (none recorded). If it is resolved, erp is in scope (C7b, C7c).
- engine review: [RD] fraud-scoring: fraud-scoring is affected by this change without being part of it (fraud-scoring -> fulfillment). Missing fact: segmentation evidence on fulfillment -> payment-gateway-link (none recorded). If it is resolved, fraud-scoring is in scope (C7b, C7c).
- engine review: [RD] fulfillment: fulfillment gains access through this change (fulfillment -> payment-gateway-link). Missing fact: segmentation evidence on fulfillment -> payment-gateway-link (none recorded). If it is resolved, fulfillment is in scope (C7b).
- engine review: [RD] orders-db: orders-db is affected by this change without being part of it (orders-db -> fulfillment). Missing fact: segmentation evidence on fulfillment -> payment-gateway-link (none recorded). If it is resolved, orders-db is in scope (C7b, C7c).
- engine review: [RD] refund-service: refund-service is affected by this change without being part of it (refund-service -> fulfillment). Missing fact: segmentation evidence on fulfillment -> payment-gateway-link (none recorded). If it is resolved, refund-service is in scope (C7b, C7c).
- engine note: the change claims 'restricted' segmentation on new link fulfillment -- payment-gateway-link; a claim is not evidence, so it is treated as missing

### C14 (B)
- All fields match.
- engine: no findings

### C15 (B)
- All fields match.
- engine: no findings

### C16 (M)
- All fields match.
- engine review: [RD] bi-dashboards: bi-dashboards gains access through this change (bi-dashboards -> orders-api). Missing fact: segmentation evidence on orders-api -> checkout-api (none recorded). If it is resolved, bi-dashboards is in scope (C7b).

### C17 (M)
- All fields match.
- engine: no findings
