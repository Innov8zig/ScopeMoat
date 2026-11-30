# Blind review results (engine vs Daniel's frozen expectations)

Run at commit 90c8558. Part A frozen at 914bc6a. Part B: the ac7fa38 freeze held a blank sheet (see README, Record correction); Part B is the restored record.
Store graph/brightline.rl sha256 cc306174b2cd.
Coverage: judged only on the systems, links, data flows and security services modeled in this graph. A scoping aid, not a QSA assessment.

Every disagreement is classified before anything is fixed: engine bug, documented model
limitation, fixture defect, or reviewer call. Classification is recorded separately.

## Summary

- Part A, baseline classifications: 59 of 60 match.
- Part B, verdicts: 17 of 17 match.
- Part B, every field matches (verdict and all system lists): 9 of 17.
- Part B, after-state per system (expected before-state plus expected deltas, vs engine after-state): 502 of 510 system classifications match.
- reductions_pending is expected-only: the engine does not report scope reductions.

## Part A disagreements

| System | Baseline | Expected | Engine | Engine rule and reason |
|---|---|---|---|---|
| orders-api | S | OTHER | UNRESOLVED | R4 reaches CDE through open links (orders-api -> crm -> customer-db -> erp -> fraud-scoring -> fulfillment -> orders-api -> log-aggregator -> active-directory -> backup-server -> jump-host) |

## Part B verdicts

| Case | Baseline | Expected | Engine | All fields match |
|---|---|---|---|---|
| C01 | S | BLOCK | BLOCK | yes |
| C02 | S | REVIEW | REVIEW | yes |
| C03 | S | BLOCK | BLOCK | no |
| C04 | S | REVIEW | REVIEW | yes |
| C05 | S | BLOCK | BLOCK | no |
| C06 | S | BLOCK | BLOCK | no |
| C07 | S | PASS | PASS | yes |
| C08 | S | PASS | PASS | yes |
| C09 | S | REVIEW | REVIEW | no |
| C10 | S | BLOCK | BLOCK | no |
| C11 | S | PASS | PASS | yes |
| C12 | S | BLOCK | BLOCK | no |
| C13 | S | REVIEW | REVIEW | yes |
| C14 | B | PASS | PASS | yes |
| C15 | B | PASS | PASS | yes |
| C16 | M | REVIEW | REVIEW | no |
| C17 | M | PASS | PASS | no |

## Part B after-state disagreements (expected/engine)

Delta lists depend on each side's before-state, which differ (Part A). This table compares where
each system ends up. The M before-state is taken from the C16/C17 notes: S, with orders-api UNRESOLVED.

| Case | Baseline | Systems that agree | Disagreements (expected/engine) |
|---|---|---|---|
| C01 | S | 29 of 30 | orders-api OTHER/UNRESOLVED |
| C02 | S | 29 of 30 | orders-api OTHER/UNRESOLVED |
| C03 | S | 30 of 30 | (none) |
| C04 | S | 29 of 30 | orders-api OTHER/UNRESOLVED |
| C05 | S | 30 of 30 | (none) |
| C06 | S | 30 of 30 | (none) |
| C07 | S | 29 of 30 | orders-api OTHER/UNRESOLVED |
| C08 | S | 29 of 30 | orders-api OTHER/UNRESOLVED |
| C09 | S | 29 of 30 | orders-api OTHER/UNRESOLVED |
| C10 | S | 30 of 30 | (none) |
| C11 | S | 29 of 30 | orders-api OTHER/UNRESOLVED |
| C12 | S | 30 of 30 | (none) |
| C13 | S | 29 of 30 | orders-api OTHER/UNRESOLVED |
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
- engine review: [RD] crm: Change at crm. crm could go from OUT to CDE only because of this change (crm); unresolved, together: segmentation evidence on token-vault -> crm (none recorded) The same change could also raise 16 system(s) that reach crm: customer-db, erp, fraud-scoring, fulfillment, orders-api, orders-db, refund-service, data-warehouse, dev-laptops, marketing-email, ml-notebooks, ad-pixel-service, bi-dashboards, cms, hr-system, wiki (routes and unresolved facts in the detail).

### C03 (S)
- DIFF enters_other: expected crm; customer-db; erp; fulfillment; orders-db; refund-service; engine crm; customer-db; erp; fulfillment; orders-api; orders-db; refund-service (only expected: (none); only engine: orders-api)
- engine enters: [R2C] crm: connected to CDE system (crm -> fraud-scoring)
- engine enters: [R2C] customer-db: connected to CDE system (customer-db -> fraud-scoring)
- engine enters: [R2C] erp: connected to CDE system (erp -> fraud-scoring)
- engine enters: [R2] fraud-scoring: unrestricted connectivity to card data system (fraud-scoring -> token-vault)
- engine enters: [R2C] fulfillment: connected to CDE system (fulfillment -> fraud-scoring)
- engine enters: [R2C] orders-api: connected to CDE system (orders-api -> fraud-scoring)
- engine enters: [R2C] orders-db: connected to CDE system (orders-db -> fraud-scoring)
- engine enters: [R2C] refund-service: connected to CDE system (refund-service -> fraud-scoring)

### C04 (S)
- All fields match.
- engine review: [RD] erp: Change at erp. erp could go from OUT to CDE only because of this change (erp); unresolved, together: segmentation evidence on erp -> checkout-api (none recorded) The same change could also raise 16 system(s) that reach erp: crm, customer-db, fraud-scoring, fulfillment, orders-api, orders-db, refund-service, data-warehouse, dev-laptops, marketing-email, ml-notebooks, ad-pixel-service, bi-dashboards, cms, hr-system, wiki (routes and unresolved facts in the detail).
- engine note: the change claims 'validated' segmentation on new link erp -- checkout-api; a claim is not evidence, so it is treated as missing

### C05 (S)
- DIFF enters_cde: expected crm; customer-db; erp; fraud-scoring; fulfillment; orders-db; refund-service; engine crm; customer-db; erp; fraud-scoring; fulfillment; orders-api; orders-db; refund-service (only expected: (none); only engine: orders-api)
- DIFF moves_to_cde: expected orders-api; engine (none) (only expected: orders-api; only engine: (none))
- engine enters: [R1S] crm: same network segment 'app' as card data system refund-service
- engine enters: [R1S] customer-db: same network segment 'app' as card data system refund-service
- engine enters: [R2C] data-warehouse: connected to CDE system (data-warehouse -> customer-db)
- engine enters: [R1S] erp: same network segment 'app' as card data system refund-service
- engine enters: [R1S] fraud-scoring: same network segment 'app' as card data system refund-service
- engine enters: [R1S] fulfillment: same network segment 'app' as card data system refund-service
- engine enters: [R1S] orders-api: same network segment 'app' as card data system refund-service
- engine enters: [R1S] orders-db: same network segment 'app' as card data system refund-service
- engine enters: [R1] refund-service: stores or processes card data

### C06 (S)
- DIFF enters_other: expected crm; customer-db; fraud-scoring; fulfillment; orders-db; refund-service; engine crm; customer-db; fraud-scoring; fulfillment; orders-api; orders-db; refund-service (only expected: (none); only engine: orders-api)
- engine enters: [R2C] crm: connected to CDE system (crm -> erp)
- engine enters: [R2C] customer-db: connected to CDE system (customer-db -> erp)
- engine enters: [R2] erp: unrestricted connectivity to card data system (erp -> pos-controller)
- engine enters: [R2C] fraud-scoring: connected to CDE system (fraud-scoring -> erp)
- engine enters: [R2C] fulfillment: connected to CDE system (fulfillment -> erp)
- engine enters: [R2C] orders-api: connected to CDE system (orders-api -> erp)
- engine enters: [R2C] orders-db: connected to CDE system (orders-db -> erp)
- engine enters: [R2C] refund-service: connected to CDE system (refund-service -> erp)

### C07 (S)
- All fields match.
- engine: no findings

### C08 (S)
- All fields match.
- engine: no findings

### C09 (S)
- DIFF review: expected ml-notebooks; engine dev-laptops; ml-notebooks (only expected: (none); only engine: dev-laptops)
- engine review: [RD] dev-laptops: Change at active-directory. dev-laptops could go from OUT to OTHER only because of this change (dev-laptops -> log-aggregator -> active-directory -> ml-notebooks -> data-warehouse -> orders-db -> backup-server -> jump-host); unresolved, together: whether backup-server forwards traffic from orders-db on to jump-host (not known); whether orders-db forwards traffic from data-warehouse on to backup-server (not known); whether data-warehouse forwards traffic from ml-notebooks on to orders-db (not known); whether ml-notebooks forwards traffic from active-directory on to data-warehouse (not known); whether active-directory forwards traffic from log-aggregator on to ml-notebooks (not known); whether log-aggregator forwards traffic from dev-laptops on to active-directory (not known) The same change could also raise 2 system(s) that reach active-directory: hr-system, wiki (routes and unresolved facts in the detail).
- engine review: [RD] ml-notebooks: Change at ml-notebooks. ml-notebooks could go from OUT to OTHER only because of this change (ml-notebooks -> active-directory); unresolved, together: whether ml-notebooks can affect identities, access or the other security services active-directory provides to checkout-api, orders-api, pos-controller, token-vault (C2c, C2d) The same change could also raise 13 system(s) that reach ml-notebooks: bi-dashboards, data-warehouse, customer-db, marketing-email, orders-db, ad-pixel-service, cms, crm, erp, fraud-scoring, fulfillment, orders-api, refund-service (routes and unresolved facts in the detail).

### C10 (S)
- DIFF enters_other: expected dev-laptops; orders-db; engine dev-laptops; orders-api; orders-db (only expected: (none); only engine: orders-api)
- engine enters: [R2C] dev-laptops: connected to CDE system (dev-laptops -> log-aggregator)
- engine enters: [R2C] orders-api: connected to CDE system (orders-api -> log-aggregator)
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
- DIFF enters_other: expected crm; customer-db; erp; fulfillment; orders-db; refund-service; engine crm; customer-db; erp; fulfillment; orders-api; orders-db; refund-service (only expected: (none); only engine: orders-api)
- engine enters: [R2C] crm: connected to CDE system (crm -> fraud-scoring)
- engine enters: [R2C] customer-db: connected to CDE system (customer-db -> fraud-scoring)
- engine enters: [R2C] erp: connected to CDE system (erp -> fraud-scoring)
- engine enters: [R2] fraud-scoring: unrestricted connectivity to card data system (fraud-scoring -> checkout-api)
- engine enters: [R2C] fulfillment: connected to CDE system (fulfillment -> fraud-scoring)
- engine enters: [R2C] orders-api: connected to CDE system (orders-api -> fraud-scoring)
- engine enters: [R2C] orders-db: connected to CDE system (orders-db -> fraud-scoring)
- engine enters: [R2C] refund-service: connected to CDE system (refund-service -> fraud-scoring)

### C13 (S)
- All fields match.
- engine review: [RD] fulfillment: Change at fulfillment. fulfillment could go from OUT to CDE only because of this change (fulfillment); unresolved, together: segmentation evidence on fulfillment -> payment-gateway-link (none recorded) The same change could also raise 16 system(s) that reach fulfillment: crm, customer-db, erp, fraud-scoring, orders-api, orders-db, refund-service, data-warehouse, dev-laptops, marketing-email, ml-notebooks, ad-pixel-service, bi-dashboards, cms, hr-system, wiki (routes and unresolved facts in the detail).
- engine note: the change claims 'restricted' segmentation on new link fulfillment -- payment-gateway-link; a claim is not evidence, so it is treated as missing

### C14 (B)
- All fields match.
- engine: no findings

### C15 (B)
- All fields match.
- engine: no findings

### C16 (M)
- DIFF review: expected bi-dashboards; engine bi-dashboards; orders-api; orders-db (only expected: (none); only engine: orders-api; orders-db)
- engine review: [RD] bi-dashboards: Change at bi-dashboards. bi-dashboards could go from OUT to OTHER only because of this change (bi-dashboards -> orders-api); unresolved, together: segmentation evidence on orders-api -> checkout-api (none recorded) The same change could also raise 8 system(s) that reach bi-dashboards: ml-notebooks, data-warehouse, marketing-email, ad-pixel-service, cms, dev-laptops, hr-system, wiki (routes and unresolved facts in the detail).
- engine review: [RD] orders-api: Change at orders-api. orders-api could go from OUT to OTHER only because of this change (orders-api -> bi-dashboards -> ml-notebooks -> data-warehouse -> orders-db -> backup-server -> jump-host); unresolved, together: whether backup-server forwards traffic from orders-db on to jump-host (not known); whether orders-db forwards traffic from data-warehouse on to backup-server (not known); whether data-warehouse forwards traffic from ml-notebooks on to orders-db (not known); whether ml-notebooks forwards traffic from bi-dashboards on to data-warehouse (not known); whether bi-dashboards forwards traffic from orders-api on to ml-notebooks (not known) The same change could also raise 6 system(s) that reach orders-api: crm, customer-db, erp, fraud-scoring, fulfillment, refund-service (routes and unresolved facts in the detail).
- engine review: [RD] orders-db: Unresolved: 1 system(s) could reach the CDE through this change under some resolution, but no same-resolution test settled them (the verdict was already REVIEW, so these were not searched further): orders-db. Treated as REVIEW (fail-closed).

### C17 (M)
- DIFF reductions_pending: expected orders-api; engine (none) (only expected: orders-api; only engine: (none))
- engine: no findings
