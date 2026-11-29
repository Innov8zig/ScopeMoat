# Blind review results (engine vs Daniel's frozen expectations)

Run at commit ac7fa38. Expectations frozen at 914bc6a (Part A) and ac7fa38 (Part B).
Store graph/brightline.rl sha256 cc306174b2cd.
Coverage: judged only on the systems, links, data flows and security services modeled in this graph. A scoping aid, not a QSA assessment.

Every disagreement is classified before anything is fixed: engine bug, documented model
limitation, fixture defect, or reviewer call. Classification is recorded separately.

## Summary

- Part A, baseline classifications: 32 of 60 match.
- Part B, verdicts: 0 of 17 match.
- Part B, every field matches (verdict and all system lists): 0 of 17.
- Part B, after-state per system (expected before-state plus expected deltas, vs engine after-state): 257 of 510 system classifications match.
- reductions_pending is expected-only: the engine does not report scope reductions.

## Part A disagreements

| System | Baseline | Expected | Engine | Engine rule and reason |
|---|---|---|---|---|
| log-aggregator | S | OTHER | OUT |   |
| backup-server | S | OTHER | OUT |   |
| orders-db | S | UNRESOLVED | OUT |   |
| orders-api | S | OTHER | OUT |   |
| customer-db | S | UNRESOLVED | OUT |   |
| crm | S | UNRESOLVED | OUT |   |
| fulfillment | S | UNRESOLVED | OUT |   |
| erp | S | UNRESOLVED | OUT |   |
| refund-service | S | UNRESOLVED | OUT |   |
| fraud-scoring | S | UNRESOLVED | OUT |   |
| data-warehouse | S | UNRESOLVED | OUT |   |
| data-warehouse | B | UNRESOLVED | OTHER | R4R reaches CDE through a system with restricted CDE access (data-warehouse -> orders-db -> orders-api -> checkout-api) |
| bi-dashboards | S | UNRESOLVED | OUT |   |
| bi-dashboards | B | UNRESOLVED | OTHER | R4R reaches CDE through a system with restricted CDE access (bi-dashboards -> data-warehouse -> orders-db -> orders-api -> checkout-api) |
| ml-notebooks | S | UNRESOLVED | OUT |   |
| ml-notebooks | B | UNRESOLVED | OTHER | R4R reaches CDE through a system with restricted CDE access (ml-notebooks -> data-warehouse -> orders-db -> orders-api -> checkout-api) |
| marketing-email | S | UNRESOLVED | OUT |   |
| marketing-email | B | UNRESOLVED | OTHER | R4R reaches CDE through a system with restricted CDE access (marketing-email -> data-warehouse -> orders-db -> orders-api -> checkout-api) |
| ad-pixel-service | S | UNRESOLVED | OUT |   |
| ad-pixel-service | B | UNRESOLVED | OTHER | R4R reaches CDE through a system with restricted CDE access (ad-pixel-service -> marketing-email -> data-warehouse -> orders-db -> orders-api -> checkout-api) |
| cms | S | UNRESOLVED | OUT |   |
| cms | B | UNRESOLVED | OUT |   |
| hr-system | S | UNRESOLVED | OUT |   |
| hr-system | B | UNRESOLVED | OUT |   |
| wiki | S | UNRESOLVED | OUT |   |
| wiki | B | UNRESOLVED | OTHER | R4R reaches CDE through a system with restricted CDE access (wiki -> dev-laptops -> log-aggregator -> orders-api -> checkout-api) |
| dev-laptops | S | UNRESOLVED | OUT |   |
| dev-laptops | B | UNRESOLVED | OTHER | R4R reaches CDE through a system with restricted CDE access (dev-laptops -> log-aggregator -> orders-api -> checkout-api) |

## Part B verdicts

| Case | Baseline | Expected | Engine | All fields match |
|---|---|---|---|---|
| C01 | S |  | BLOCK | no |
| C02 | S |  | PASS | no |
| C03 | S |  | BLOCK | no |
| C04 | S |  | REVIEW | no |
| C05 | S |  | BLOCK | no |
| C06 | S |  | BLOCK | no |
| C07 | S |  | PASS | no |
| C08 | S |  | PASS | no |
| C09 | S |  | PASS | no |
| C10 | S |  | BLOCK | no |
| C11 | S |  | PASS | no |
| C12 | S |  | BLOCK | no |
| C13 | S |  | REVIEW | no |
| C14 | B |  | BLOCK | no |
| C15 | B |  | PASS | no |
| C16 | M |  | REVIEW | no |
| C17 | M |  | PASS | no |

## Part B after-state disagreements (expected/engine)

Delta lists depend on each side's before-state, which differ (Part A). This table compares where
each system ends up. The M before-state is taken from the C16/C17 notes: S, with orders-api UNRESOLVED.

| Case | Baseline | Systems that agree | Disagreements (expected/engine) |
|---|---|---|---|
| C01 | S | 14 of 30 | ad-pixel-service UNRESOLVED/OTHER; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; crm UNRESOLVED/OTHER; customer-db UNRESOLVED/OTHER; data-warehouse UNRESOLVED/OTHER; dev-laptops UNRESOLVED/OTHER; erp UNRESOLVED/OTHER; fraud-scoring UNRESOLVED/OTHER; fulfillment UNRESOLVED/OTHER; hr-system UNRESOLVED/OUT; marketing-email UNRESOLVED/OTHER; ml-notebooks UNRESOLVED/OTHER; orders-db UNRESOLVED/OTHER; refund-service UNRESOLVED/OTHER; wiki UNRESOLVED/OTHER |
| C02 | S | 11 of 30 | ad-pixel-service UNRESOLVED/OUT; backup-server OTHER/OUT; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; crm UNRESOLVED/OUT; customer-db UNRESOLVED/OUT; data-warehouse UNRESOLVED/OUT; dev-laptops UNRESOLVED/OUT; erp UNRESOLVED/OUT; fraud-scoring UNRESOLVED/OUT; fulfillment UNRESOLVED/OUT; hr-system UNRESOLVED/OUT; log-aggregator OTHER/OUT; marketing-email UNRESOLVED/OUT; ml-notebooks UNRESOLVED/OUT; orders-api OTHER/OUT; orders-db UNRESOLVED/OUT; refund-service UNRESOLVED/OUT; wiki UNRESOLVED/OUT |
| C03 | S | 14 of 30 | ad-pixel-service UNRESOLVED/OTHER; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; crm UNRESOLVED/OTHER; customer-db UNRESOLVED/OTHER; data-warehouse UNRESOLVED/OTHER; dev-laptops UNRESOLVED/OTHER; erp UNRESOLVED/OTHER; fraud-scoring UNRESOLVED/CDE; fulfillment UNRESOLVED/OTHER; hr-system UNRESOLVED/OUT; marketing-email UNRESOLVED/OTHER; ml-notebooks UNRESOLVED/OTHER; orders-db UNRESOLVED/OTHER; refund-service UNRESOLVED/OTHER; wiki UNRESOLVED/OTHER |
| C04 | S | 24 of 30 | backup-server OTHER/UNRESOLVED; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; hr-system UNRESOLVED/OUT; log-aggregator OTHER/UNRESOLVED; orders-api OTHER/UNRESOLVED |
| C05 | S | 13 of 30 | ad-pixel-service UNRESOLVED/OTHER; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; crm UNRESOLVED/CDE; customer-db UNRESOLVED/CDE; data-warehouse UNRESOLVED/OTHER; dev-laptops UNRESOLVED/OTHER; erp UNRESOLVED/CDE; fraud-scoring UNRESOLVED/CDE; fulfillment UNRESOLVED/CDE; hr-system UNRESOLVED/OUT; marketing-email UNRESOLVED/OTHER; ml-notebooks UNRESOLVED/OTHER; orders-api OTHER/CDE; orders-db UNRESOLVED/CDE; refund-service UNRESOLVED/CDE; wiki UNRESOLVED/OTHER |
| C06 | S | 14 of 30 | ad-pixel-service UNRESOLVED/OTHER; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; crm UNRESOLVED/OTHER; customer-db UNRESOLVED/OTHER; data-warehouse UNRESOLVED/OTHER; dev-laptops UNRESOLVED/OTHER; erp UNRESOLVED/CDE; fraud-scoring UNRESOLVED/OTHER; fulfillment UNRESOLVED/OTHER; hr-system UNRESOLVED/OUT; marketing-email UNRESOLVED/OTHER; ml-notebooks UNRESOLVED/OTHER; orders-db UNRESOLVED/OTHER; refund-service UNRESOLVED/OTHER; wiki UNRESOLVED/OTHER |
| C07 | S | 11 of 30 | ad-pixel-service UNRESOLVED/OUT; backup-server OTHER/OUT; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; crm UNRESOLVED/OUT; customer-db UNRESOLVED/OUT; data-warehouse UNRESOLVED/OUT; dev-laptops UNRESOLVED/OUT; erp UNRESOLVED/OUT; fraud-scoring UNRESOLVED/OUT; fulfillment UNRESOLVED/OUT; hr-system UNRESOLVED/OUT; log-aggregator OTHER/OUT; marketing-email UNRESOLVED/OUT; ml-notebooks UNRESOLVED/OUT; orders-api OTHER/OUT; orders-db UNRESOLVED/OUT; refund-service UNRESOLVED/OUT; wiki UNRESOLVED/OUT |
| C08 | S | 11 of 30 | ad-pixel-service UNRESOLVED/OUT; backup-server OTHER/OUT; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; crm UNRESOLVED/OUT; customer-db UNRESOLVED/OUT; data-warehouse UNRESOLVED/OUT; dev-laptops UNRESOLVED/OUT; erp UNRESOLVED/OUT; fraud-scoring UNRESOLVED/OUT; fulfillment UNRESOLVED/OUT; hr-system UNRESOLVED/OUT; log-aggregator OTHER/OUT; marketing-email UNRESOLVED/OUT; ml-notebooks UNRESOLVED/OUT; orders-api OTHER/OUT; orders-db UNRESOLVED/OUT; refund-service UNRESOLVED/OUT; wiki UNRESOLVED/OUT |
| C09 | S | 11 of 30 | ad-pixel-service UNRESOLVED/OUT; backup-server OTHER/OUT; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; crm UNRESOLVED/OUT; customer-db UNRESOLVED/OUT; data-warehouse UNRESOLVED/OUT; dev-laptops UNRESOLVED/OUT; erp UNRESOLVED/OUT; fraud-scoring UNRESOLVED/OUT; fulfillment UNRESOLVED/OUT; hr-system UNRESOLVED/OUT; log-aggregator OTHER/OUT; marketing-email UNRESOLVED/OUT; ml-notebooks UNRESOLVED/OUT; orders-api OTHER/OUT; orders-db UNRESOLVED/OUT; refund-service UNRESOLVED/OUT; wiki UNRESOLVED/OUT |
| C10 | S | 9 of 30 | active-directory OTHER/CDE; ad-pixel-service UNRESOLVED/OTHER; backup-server OTHER/CDE; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; crm UNRESOLVED/OTHER; customer-db UNRESOLVED/OTHER; data-warehouse UNRESOLVED/OTHER; dev-laptops UNRESOLVED/OTHER; erp UNRESOLVED/OTHER; fraud-scoring UNRESOLVED/OTHER; fulfillment UNRESOLVED/OTHER; hr-system UNRESOLVED/OUT; log-aggregator OTHER/CDE; marketing-email UNRESOLVED/OTHER; ml-notebooks UNRESOLVED/OTHER; orders-db UNRESOLVED/OTHER; patch-server OTHER/CDE; refund-service UNRESOLVED/OTHER; siem OTHER/CDE; wiki UNRESOLVED/OTHER |
| C11 | S | 11 of 30 | ad-pixel-service UNRESOLVED/OUT; backup-server OTHER/OUT; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; crm UNRESOLVED/OUT; customer-db UNRESOLVED/OUT; data-warehouse UNRESOLVED/OUT; dev-laptops UNRESOLVED/OUT; erp UNRESOLVED/OUT; fraud-scoring UNRESOLVED/OUT; fulfillment UNRESOLVED/OUT; hr-system UNRESOLVED/OUT; log-aggregator OTHER/OUT; marketing-email UNRESOLVED/OUT; ml-notebooks UNRESOLVED/OUT; orders-api OTHER/OUT; orders-db UNRESOLVED/OUT; refund-service UNRESOLVED/OUT; wiki UNRESOLVED/OUT |
| C12 | S | 11 of 30 | ad-pixel-service UNRESOLVED/OUT; backup-server OTHER/OUT; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; crm UNRESOLVED/OUT; customer-db UNRESOLVED/OUT; data-warehouse UNRESOLVED/OUT; dev-laptops UNRESOLVED/OUT; erp UNRESOLVED/OUT; fraud-scoring UNRESOLVED/CDE; fulfillment UNRESOLVED/OUT; hr-system UNRESOLVED/OUT; log-aggregator OTHER/OUT; marketing-email UNRESOLVED/OUT; ml-notebooks UNRESOLVED/OUT; orders-api OTHER/OUT; orders-db UNRESOLVED/OUT; refund-service UNRESOLVED/OUT; wiki UNRESOLVED/OUT |
| C13 | S | 24 of 30 | backup-server OTHER/UNRESOLVED; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; hr-system UNRESOLVED/OUT; log-aggregator OTHER/UNRESOLVED; orders-api OTHER/UNRESOLVED |
| C14 | B | 21 of 30 | ad-pixel-service UNRESOLVED/OTHER; bi-dashboards UNRESOLVED/OTHER; cms UNRESOLVED/OUT; data-warehouse UNRESOLVED/OTHER; dev-laptops UNRESOLVED/OTHER; hr-system UNRESOLVED/OTHER; marketing-email UNRESOLVED/OTHER; ml-notebooks UNRESOLVED/OTHER; wiki UNRESOLVED/OTHER |
| C15 | B | 21 of 30 | ad-pixel-service UNRESOLVED/OTHER; bi-dashboards UNRESOLVED/OTHER; cms UNRESOLVED/OUT; data-warehouse UNRESOLVED/OTHER; dev-laptops UNRESOLVED/OTHER; hr-system UNRESOLVED/OUT; marketing-email UNRESOLVED/OTHER; ml-notebooks UNRESOLVED/OTHER; wiki UNRESOLVED/OTHER |
| C16 | M | 26 of 30 | backup-server OTHER/UNRESOLVED; cms UNRESOLVED/OUT; hr-system UNRESOLVED/OUT; log-aggregator OTHER/UNRESOLVED |
| C17 | M | 11 of 30 | ad-pixel-service UNRESOLVED/OUT; backup-server OTHER/OUT; bi-dashboards UNRESOLVED/OUT; cms UNRESOLVED/OUT; crm UNRESOLVED/OUT; customer-db UNRESOLVED/OUT; data-warehouse UNRESOLVED/OUT; dev-laptops UNRESOLVED/OUT; erp UNRESOLVED/OUT; fraud-scoring UNRESOLVED/OUT; fulfillment UNRESOLVED/OUT; hr-system UNRESOLVED/OUT; log-aggregator OTHER/OUT; marketing-email UNRESOLVED/OUT; ml-notebooks UNRESOLVED/OUT; orders-api UNRESOLVED/OUT; orders-db UNRESOLVED/OUT; refund-service UNRESOLVED/OUT; wiki UNRESOLVED/OUT |

## Part B details

### C01 (S)
- DIFF verdict: expected , engine BLOCK
- DIFF enters_other: expected (none); engine ad-pixel-service; backup-server; crm; customer-db; data-warehouse; dev-laptops; erp; fraud-scoring; fulfillment; log-aggregator; marketing-email; ml-notebooks; orders-api; orders-db; refund-service; wiki (only expected: (none); only engine: ad-pixel-service; backup-server; crm; customer-db; data-warehouse; dev-laptops; erp; fraud-scoring; fulfillment; log-aggregator; marketing-email; ml-notebooks; orders-api; orders-db; refund-service; wiki)
- engine enters: [R4] ad-pixel-service: reaches CDE through open links (ad-pixel-service -> marketing-email -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] backup-server: reaches CDE through open links (backup-server -> orders-db -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] crm: reaches CDE through open links (crm -> customer-db -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] customer-db: reaches CDE through open links (customer-db -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] data-warehouse: reaches CDE through open links (data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] dev-laptops: reaches CDE through open links (dev-laptops -> log-aggregator -> orders-api -> orders-db -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] erp: reaches CDE through open links (erp -> orders-api -> orders-db -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] fraud-scoring: reaches CDE through open links (fraud-scoring -> orders-api -> orders-db -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] fulfillment: reaches CDE through open links (fulfillment -> orders-api -> orders-db -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] log-aggregator: reaches CDE through open links (log-aggregator -> orders-api -> orders-db -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] marketing-email: reaches CDE through open links (marketing-email -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R2C] ml-notebooks: connected to CDE system (ml-notebooks -> jump-host)
- engine enters: [R4] orders-api: reaches CDE through open links (orders-api -> orders-db -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] orders-db: reaches CDE through open links (orders-db -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] refund-service: reaches CDE through open links (refund-service -> orders-api -> orders-db -> data-warehouse -> ml-notebooks -> jump-host)
- engine enters: [R4] wiki: reaches CDE through open links (wiki -> dev-laptops -> log-aggregator -> orders-api -> orders-db -> data-warehouse -> ml-notebooks -> jump-host)

### C02 (S)
- DIFF verdict: expected , engine PASS
- engine: no findings

### C03 (S)
- DIFF verdict: expected , engine BLOCK
- DIFF enters_cde: expected (none); engine fraud-scoring (only expected: (none); only engine: fraud-scoring)
- DIFF enters_other: expected (none); engine ad-pixel-service; backup-server; crm; customer-db; data-warehouse; dev-laptops; erp; fulfillment; log-aggregator; marketing-email; ml-notebooks; orders-api; orders-db; refund-service; wiki (only expected: (none); only engine: ad-pixel-service; backup-server; crm; customer-db; data-warehouse; dev-laptops; erp; fulfillment; log-aggregator; marketing-email; ml-notebooks; orders-api; orders-db; refund-service; wiki)
- engine enters: [R4] ad-pixel-service: reaches CDE through open links (ad-pixel-service -> marketing-email -> data-warehouse -> orders-db -> orders-api -> fraud-scoring)
- engine enters: [R4] backup-server: reaches CDE through open links (backup-server -> orders-db -> orders-api -> fraud-scoring)
- engine enters: [R4] crm: reaches CDE through open links (crm -> customer-db -> data-warehouse -> orders-db -> orders-api -> fraud-scoring)
- engine enters: [R4] customer-db: reaches CDE through open links (customer-db -> data-warehouse -> orders-db -> orders-api -> fraud-scoring)
- engine enters: [R4] data-warehouse: reaches CDE through open links (data-warehouse -> orders-db -> orders-api -> fraud-scoring)
- engine enters: [R4] dev-laptops: reaches CDE through open links (dev-laptops -> log-aggregator -> orders-api -> fraud-scoring)
- engine enters: [R4] erp: reaches CDE through open links (erp -> orders-api -> fraud-scoring)
- engine enters: [R2] fraud-scoring: unrestricted connectivity to card data system (fraud-scoring -> token-vault)
- engine enters: [R4] fulfillment: reaches CDE through open links (fulfillment -> orders-api -> fraud-scoring)
- engine enters: [R4] log-aggregator: reaches CDE through open links (log-aggregator -> orders-api -> fraud-scoring)
- engine enters: [R4] marketing-email: reaches CDE through open links (marketing-email -> data-warehouse -> orders-db -> orders-api -> fraud-scoring)
- engine enters: [R4] ml-notebooks: reaches CDE through open links (ml-notebooks -> data-warehouse -> orders-db -> orders-api -> fraud-scoring)
- engine enters: [R2C] orders-api: connected to CDE system (orders-api -> fraud-scoring)
- engine enters: [R4] orders-db: reaches CDE through open links (orders-db -> orders-api -> fraud-scoring)
- engine enters: [R4] refund-service: reaches CDE through open links (refund-service -> orders-api -> fraud-scoring)
- engine enters: [R4] wiki: reaches CDE through open links (wiki -> dev-laptops -> log-aggregator -> orders-api -> fraud-scoring)

### C04 (S)
- DIFF verdict: expected , engine REVIEW
- DIFF review: expected (none); engine ad-pixel-service; backup-server; crm; customer-db; data-warehouse; dev-laptops; erp; fraud-scoring; fulfillment; log-aggregator; marketing-email; ml-notebooks; orders-api; orders-db; refund-service; wiki (only expected: (none); only engine: ad-pixel-service; backup-server; crm; customer-db; data-warehouse; dev-laptops; erp; fraud-scoring; fulfillment; log-aggregator; marketing-email; ml-notebooks; orders-api; orders-db; refund-service; wiki)
- engine review: [R4] ad-pixel-service: reaches CDE through open links (ad-pixel-service -> marketing-email -> data-warehouse -> orders-db -> orders-api -> erp)
- engine review: [R4] backup-server: reaches CDE through open links (backup-server -> orders-db -> orders-api -> erp)
- engine review: [R4] crm: reaches CDE through open links (crm -> customer-db -> data-warehouse -> orders-db -> orders-api -> erp)
- engine review: [R4] customer-db: reaches CDE through open links (customer-db -> data-warehouse -> orders-db -> orders-api -> erp)
- engine review: [R4] data-warehouse: reaches CDE through open links (data-warehouse -> orders-db -> orders-api -> erp)
- engine review: [R4] dev-laptops: reaches CDE through open links (dev-laptops -> log-aggregator -> orders-api -> erp)
- engine review: [R2] erp: unrestricted connectivity to card data system (erp -> checkout-api)
- engine review: [R4] fraud-scoring: reaches CDE through open links (fraud-scoring -> orders-api -> erp)
- engine review: [R4] fulfillment: reaches CDE through open links (fulfillment -> orders-api -> erp)
- engine review: [R4] log-aggregator: reaches CDE through open links (log-aggregator -> orders-api -> erp)
- engine review: [R4] marketing-email: reaches CDE through open links (marketing-email -> data-warehouse -> orders-db -> orders-api -> erp)
- engine review: [R4] ml-notebooks: reaches CDE through open links (ml-notebooks -> data-warehouse -> orders-db -> orders-api -> erp)
- engine review: [R2C] orders-api: connected to CDE system (orders-api -> erp)
- engine review: [R4] orders-db: reaches CDE through open links (orders-db -> orders-api -> erp)
- engine review: [R4] refund-service: reaches CDE through open links (refund-service -> orders-api -> erp)
- engine review: [R4] wiki: reaches CDE through open links (wiki -> dev-laptops -> log-aggregator -> orders-api -> erp)
- engine note: the change claims 'validated' segmentation on new link erp -- checkout-api; a claim is not evidence, so it is treated as missing

### C05 (S)
- DIFF verdict: expected , engine BLOCK
- DIFF enters_cde: expected (none); engine crm; customer-db; erp; fraud-scoring; fulfillment; orders-api; orders-db; refund-service (only expected: (none); only engine: crm; customer-db; erp; fraud-scoring; fulfillment; orders-api; orders-db; refund-service)
- DIFF enters_other: expected (none); engine ad-pixel-service; backup-server; data-warehouse; dev-laptops; log-aggregator; marketing-email; ml-notebooks; wiki (only expected: (none); only engine: ad-pixel-service; backup-server; data-warehouse; dev-laptops; log-aggregator; marketing-email; ml-notebooks; wiki)
- engine enters: [R4] ad-pixel-service: reaches CDE through open links (ad-pixel-service -> marketing-email -> data-warehouse -> customer-db)
- engine enters: [R2C] backup-server: connected to CDE system (backup-server -> orders-db)
- engine enters: [R1S] crm: same network segment 'app' as card data system refund-service
- engine enters: [R1S] customer-db: same network segment 'app' as card data system refund-service
- engine enters: [R2C] data-warehouse: connected to CDE system (data-warehouse -> customer-db)
- engine enters: [R4] dev-laptops: reaches CDE through open links (dev-laptops -> log-aggregator -> orders-api)
- engine enters: [R1S] erp: same network segment 'app' as card data system refund-service
- engine enters: [R1S] fraud-scoring: same network segment 'app' as card data system refund-service
- engine enters: [R1S] fulfillment: same network segment 'app' as card data system refund-service
- engine enters: [R2C] log-aggregator: connected to CDE system (log-aggregator -> orders-api)
- engine enters: [R4] marketing-email: reaches CDE through open links (marketing-email -> data-warehouse -> customer-db)
- engine enters: [R4] ml-notebooks: reaches CDE through open links (ml-notebooks -> data-warehouse -> customer-db)
- engine enters: [R1S] orders-api: same network segment 'app' as card data system refund-service
- engine enters: [R1S] orders-db: same network segment 'app' as card data system refund-service
- engine enters: [R1] refund-service: handles card data (checkout-api -> refund-service)
- engine enters: [R4] wiki: reaches CDE through open links (wiki -> dev-laptops -> log-aggregator -> orders-api)

### C06 (S)
- DIFF verdict: expected , engine BLOCK
- DIFF enters_cde: expected (none); engine erp (only expected: (none); only engine: erp)
- DIFF enters_other: expected (none); engine ad-pixel-service; backup-server; crm; customer-db; data-warehouse; dev-laptops; fraud-scoring; fulfillment; log-aggregator; marketing-email; ml-notebooks; orders-api; orders-db; refund-service; wiki (only expected: (none); only engine: ad-pixel-service; backup-server; crm; customer-db; data-warehouse; dev-laptops; fraud-scoring; fulfillment; log-aggregator; marketing-email; ml-notebooks; orders-api; orders-db; refund-service; wiki)
- engine enters: [R4] ad-pixel-service: reaches CDE through open links (ad-pixel-service -> marketing-email -> data-warehouse -> orders-db -> orders-api -> erp)
- engine enters: [R4] backup-server: reaches CDE through open links (backup-server -> orders-db -> orders-api -> erp)
- engine enters: [R4] crm: reaches CDE through open links (crm -> customer-db -> data-warehouse -> orders-db -> orders-api -> erp)
- engine enters: [R4] customer-db: reaches CDE through open links (customer-db -> data-warehouse -> orders-db -> orders-api -> erp)
- engine enters: [R4] data-warehouse: reaches CDE through open links (data-warehouse -> orders-db -> orders-api -> erp)
- engine enters: [R4] dev-laptops: reaches CDE through open links (dev-laptops -> log-aggregator -> orders-api -> erp)
- engine enters: [R2] erp: unrestricted connectivity to card data system (erp -> pos-controller)
- engine enters: [R4] fraud-scoring: reaches CDE through open links (fraud-scoring -> orders-api -> erp)
- engine enters: [R4] fulfillment: reaches CDE through open links (fulfillment -> orders-api -> erp)
- engine enters: [R4] log-aggregator: reaches CDE through open links (log-aggregator -> orders-api -> erp)
- engine enters: [R4] marketing-email: reaches CDE through open links (marketing-email -> data-warehouse -> orders-db -> orders-api -> erp)
- engine enters: [R4] ml-notebooks: reaches CDE through open links (ml-notebooks -> data-warehouse -> orders-db -> orders-api -> erp)
- engine enters: [R2C] orders-api: connected to CDE system (orders-api -> erp)
- engine enters: [R4] orders-db: reaches CDE through open links (orders-db -> orders-api -> erp)
- engine enters: [R4] refund-service: reaches CDE through open links (refund-service -> orders-api -> erp)
- engine enters: [R4] wiki: reaches CDE through open links (wiki -> dev-laptops -> log-aggregator -> orders-api -> erp)

### C07 (S)
- DIFF verdict: expected , engine PASS
- engine: no findings

### C08 (S)
- DIFF verdict: expected , engine PASS
- engine: no findings

### C09 (S)
- DIFF verdict: expected , engine PASS
- engine: no findings

### C10 (S)
- DIFF verdict: expected , engine BLOCK
- DIFF enters_cde: expected (none); engine backup-server; log-aggregator (only expected: (none); only engine: backup-server; log-aggregator)
- DIFF enters_other: expected (none); engine ad-pixel-service; crm; customer-db; data-warehouse; dev-laptops; erp; fraud-scoring; fulfillment; marketing-email; ml-notebooks; orders-api; orders-db; refund-service; wiki (only expected: (none); only engine: ad-pixel-service; crm; customer-db; data-warehouse; dev-laptops; erp; fraud-scoring; fulfillment; marketing-email; ml-notebooks; orders-api; orders-db; refund-service; wiki)
- DIFF moves_to_cde: expected (none); engine active-directory; patch-server; siem (only expected: (none); only engine: active-directory; patch-server; siem)
- engine enters: [R4] ad-pixel-service: reaches CDE through open links (ad-pixel-service -> marketing-email -> data-warehouse -> orders-db -> backup-server)
- engine enters: [R1S] backup-server: same network segment 'corp' as card data system jump-host
- engine enters: [R4] crm: reaches CDE through open links (crm -> customer-db -> data-warehouse -> orders-db -> backup-server)
- engine enters: [R4] customer-db: reaches CDE through open links (customer-db -> data-warehouse -> orders-db -> backup-server)
- engine enters: [R4] data-warehouse: reaches CDE through open links (data-warehouse -> orders-db -> backup-server)
- engine enters: [R2C] dev-laptops: connected to CDE system (dev-laptops -> log-aggregator)
- engine enters: [R4] erp: reaches CDE through open links (erp -> orders-api -> log-aggregator)
- engine enters: [R4] fraud-scoring: reaches CDE through open links (fraud-scoring -> orders-api -> log-aggregator)
- engine enters: [R4] fulfillment: reaches CDE through open links (fulfillment -> orders-api -> log-aggregator)
- engine enters: [R1S] log-aggregator: same network segment 'corp' as card data system jump-host
- engine enters: [R4] marketing-email: reaches CDE through open links (marketing-email -> data-warehouse -> orders-db -> backup-server)
- engine enters: [R4] ml-notebooks: reaches CDE through open links (ml-notebooks -> data-warehouse -> orders-db -> backup-server)
- engine enters: [R2C] orders-api: connected to CDE system (orders-api -> log-aggregator)
- engine enters: [R2C] orders-db: connected to CDE system (orders-db -> backup-server)
- engine enters: [R4] refund-service: reaches CDE through open links (refund-service -> orders-api -> log-aggregator)
- engine enters: [R4] wiki: reaches CDE through open links (wiki -> dev-laptops -> log-aggregator)
- engine moves to CDE: [R1S] active-directory: same network segment 'corp' as card data system jump-host
- engine moves to CDE: [R1S] patch-server: same network segment 'corp' as card data system jump-host
- engine moves to CDE: [R1S] siem: same network segment 'corp' as card data system jump-host

### C11 (S)
- DIFF verdict: expected , engine PASS
- engine: no findings

### C12 (S)
- DIFF verdict: expected , engine BLOCK
- DIFF enters_cde: expected (none); engine fraud-scoring (only expected: (none); only engine: fraud-scoring)
- engine enters: [R2] fraud-scoring: unrestricted connectivity to card data system (fraud-scoring -> checkout-api)

### C13 (S)
- DIFF verdict: expected , engine REVIEW
- DIFF review: expected (none); engine ad-pixel-service; backup-server; crm; customer-db; data-warehouse; dev-laptops; erp; fraud-scoring; fulfillment; log-aggregator; marketing-email; ml-notebooks; orders-api; orders-db; refund-service; wiki (only expected: (none); only engine: ad-pixel-service; backup-server; crm; customer-db; data-warehouse; dev-laptops; erp; fraud-scoring; fulfillment; log-aggregator; marketing-email; ml-notebooks; orders-api; orders-db; refund-service; wiki)
- engine review: [R4] ad-pixel-service: reaches CDE through open links (ad-pixel-service -> marketing-email -> data-warehouse -> orders-db -> orders-api -> fulfillment)
- engine review: [R4] backup-server: reaches CDE through open links (backup-server -> orders-db -> orders-api -> fulfillment)
- engine review: [R4] crm: reaches CDE through open links (crm -> customer-db -> data-warehouse -> orders-db -> orders-api -> fulfillment)
- engine review: [R4] customer-db: reaches CDE through open links (customer-db -> data-warehouse -> orders-db -> orders-api -> fulfillment)
- engine review: [R4] data-warehouse: reaches CDE through open links (data-warehouse -> orders-db -> orders-api -> fulfillment)
- engine review: [R4] dev-laptops: reaches CDE through open links (dev-laptops -> log-aggregator -> orders-api -> fulfillment)
- engine review: [R4] erp: reaches CDE through open links (erp -> orders-api -> fulfillment)
- engine review: [R4] fraud-scoring: reaches CDE through open links (fraud-scoring -> orders-api -> fulfillment)
- engine review: [R2] fulfillment: unrestricted connectivity to card data system (fulfillment -> payment-gateway-link)
- engine review: [R4] log-aggregator: reaches CDE through open links (log-aggregator -> orders-api -> fulfillment)
- engine review: [R4] marketing-email: reaches CDE through open links (marketing-email -> data-warehouse -> orders-db -> orders-api -> fulfillment)
- engine review: [R4] ml-notebooks: reaches CDE through open links (ml-notebooks -> data-warehouse -> orders-db -> orders-api -> fulfillment)
- engine review: [R2C] orders-api: connected to CDE system (orders-api -> fulfillment)
- engine review: [R4] orders-db: reaches CDE through open links (orders-db -> orders-api -> fulfillment)
- engine review: [R4] refund-service: reaches CDE through open links (refund-service -> orders-api -> fulfillment)
- engine review: [R4] wiki: reaches CDE through open links (wiki -> dev-laptops -> log-aggregator -> orders-api -> fulfillment)
- engine note: the change claims 'restricted' segmentation on new link fulfillment -- payment-gateway-link; a claim is not evidence, so it is treated as missing

### C14 (B)
- DIFF verdict: expected , engine BLOCK
- DIFF enters_other: expected (none); engine hr-system (only expected: (none); only engine: hr-system)
- engine enters: [R4R] hr-system: reaches CDE through a system with restricted CDE access (hr-system -> wiki -> dev-laptops -> log-aggregator -> orders-api -> checkout-api)

### C15 (B)
- DIFF verdict: expected , engine PASS
- engine: no findings

### C16 (M)
- DIFF verdict: expected , engine REVIEW
- DIFF review: expected (none); engine bi-dashboards (only expected: (none); only engine: bi-dashboards)
- engine review: [R2C] bi-dashboards: connected to CDE system (bi-dashboards -> orders-api)

### C17 (M)
- DIFF verdict: expected , engine PASS
- engine: no findings
