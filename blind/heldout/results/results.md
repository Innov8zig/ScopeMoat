# Held-out first score: v5 prototype vs Daniel's frozen answers

Repo HEAD 307fce4; proto_v5.py sha256 b449d8977851. Inputs hashed in results.json.

- Verdicts: 7/8 match.
- Every scored field (verdict, five lists on findings, before fields): 4/8 cases.
- Review membership (every system the report names, grouped members included): 3/8 cases exact.
- Sheet before fields: 2/2 match.
- Before-states from notes: 3/3 match.
- Fail-open (expected BLOCK or REVIEW, engine PASS): none.

Coverage: judged only on the systems, links, data flows and security services modeled in this graph. A scoping aid, not a QSA assessment.

## H01 (S): engine BLOCK

| Field | Expected | Engine | Result |
|---|---|---|---|
| verdict | BLOCK | BLOCK | match |
| enters_cde | crm | crm | match |
| enters_other | customer-db; erp; fraud-scoring; fulfillment; orders-db; refund-service | customer-db; erp; fraud-scoring; fulfillment; orders-db; refund-service | match |
| moves_to_cde | (none) | (none) | match |
| review | (none) | (none) | match |
| reductions_pending | (none) | (none) | match |
| review membership | (none) | (none) | match |

- enters: [R2] crm: unrestricted connectivity to card data system (crm -> checkout-api)
- enters: [R2C] customer-db: connected to CDE system (customer-db -> crm)
- enters: [R2C] erp: connected to CDE system (erp -> crm)
- enters: [R2C] fraud-scoring: connected to CDE system (fraud-scoring -> crm)
- enters: [R2C] fulfillment: connected to CDE system (fulfillment -> crm)
- enters: [R2C] orders-db: connected to CDE system (orders-db -> crm)
- enters: [R2C] refund-service: connected to CDE system (refund-service -> crm)

## H02 (B): engine REVIEW REQUIRED

| Field | Expected | Engine | Result |
|---|---|---|---|
| verdict | REVIEW | REVIEW | match |
| enters_cde | (none) | (none) | match |
| enters_other | (none) | (none) | match |
| moves_to_cde | (none) | (none) | match |
| review | data-warehouse | data-warehouse; dev-laptops | DIFF |
| reductions_pending | (none) | (none) | match |
| review membership | data-warehouse | ad-pixel-service; bi-dashboards; cms; data-warehouse; dev-laptops; hr-system; marketing-email; ml-notebooks; wiki | DIFF |

- review: [RD] data-warehouse: Change at data-warehouse. data-warehouse could go from OUT to OTHER only because of this change (data-warehouse -> patch-server); unresolved, together: whether data-warehouse can affect identities, access or the other security services patch-server provides to checkout-api, orders-api, pos-controller, token-vault (C2c, C2d) The same change could also raise 5 system(s) that reach data-warehouse: bi-dashboards, marketing-email, ml-notebooks, ad-pixel-service, cms (routes and unresolved facts in the detail).
- review: [RD] dev-laptops: Change at patch-server. dev-laptops could go from OUT to OTHER only because of this change (dev-laptops -> log-aggregator -> patch-server -> data-warehouse -> customer-db -> orders-api -> checkout-api); unresolved, together: whether customer-db forwards traffic from data-warehouse on to orders-api (not known); whether data-warehouse forwards traffic from patch-server on to customer-db (not known); whether patch-server forwards traffic from log-aggregator on to data-warehouse (not known); whether log-aggregator forwards traffic from dev-laptops on to patch-server (not known) The same change could also raise 2 system(s) that reach patch-server: hr-system, wiki (routes and unresolved facts in the detail).
- grouped under data-warehouse: ad-pixel-service; bi-dashboards; cms; marketing-email; ml-notebooks
- grouped under dev-laptops: hr-system; wiki

## H03 (S): engine REVIEW REQUIRED

| Field | Expected | Engine | Result |
|---|---|---|---|
| verdict | REVIEW | REVIEW | match |
| enters_cde | (none) | (none) | match |
| enters_other | (none) | (none) | match |
| moves_to_cde | (none) | (none) | match |
| review | orders-db | orders-db | match |
| reductions_pending | (none) | (none) | match |
| review membership | orders-db | ad-pixel-service; bi-dashboards; cms; crm; customer-db; data-warehouse; erp; fraud-scoring; fulfillment; marketing-email; ml-notebooks; orders-db; refund-service | DIFF |

- review: [RD] orders-db: Change at orders-db. orders-db could go from OUT to OTHER only because of this change (orders-db -> hr-system -> dev-laptops -> log-aggregator -> jump-host); unresolved, together: whether log-aggregator forwards traffic from dev-laptops on to jump-host (not known); whether dev-laptops forwards traffic from hr-system on to log-aggregator (not known); whether hr-system forwards traffic from orders-db on to dev-laptops (not known); segmentation evidence on orders-db -> hr-system (none recorded) The same change could also raise 12 system(s) that reach orders-db: crm, customer-db, data-warehouse, erp, fraud-scoring, fulfillment, refund-service, marketing-email, ml-notebooks, ad-pixel-service, bi-dashboards, cms (routes and unresolved facts in the detail).
- grouped under orders-db: ad-pixel-service; bi-dashboards; cms; crm; customer-db; data-warehouse; erp; fraud-scoring; fulfillment; marketing-email; ml-notebooks; refund-service

## H04 (BH): engine BLOCK

| Field | Expected | Engine | Result |
|---|---|---|---|
| verdict | REVIEW | BLOCK | DIFF |
| enters_cde | (none) | (none) | match |
| enters_other | (none) | erp | DIFF |
| moves_to_cde | (none) | (none) | match |
| review | erp | (none) | DIFF |
| reductions_pending | (none) | (none) | match |
| review membership | erp | (none) | DIFF |
| note before erp | UNRESOLVED | UNRESOLVED | match |

- enters: [R4R] erp: reaches CDE through a system with restricted CDE access (erp -> orders-api -> checkout-api)

## H05 (B): engine PASS

| Field | Expected | Engine | Result |
|---|---|---|---|
| verdict | PASS | PASS | match |
| enters_cde | (none) | (none) | match |
| enters_other | (none) | (none) | match |
| moves_to_cde | (none) | (none) | match |
| review | (none) | (none) | match |
| reductions_pending | (none) | (none) | match |
| review membership | (none) | (none) | match |


## H06 (BV): engine REVIEW REQUIRED

| Field | Expected | Engine | Result |
|---|---|---|---|
| verdict | REVIEW | REVIEW | match |
| enters_cde | (none) | (none) | match |
| enters_other | (none) | (none) | match |
| moves_to_cde | (none) | (none) | match |
| review | ml-notebooks | dev-laptops; ml-notebooks | DIFF |
| reductions_pending | (none) | (none) | match |
| review membership | ml-notebooks | ad-pixel-service; bi-dashboards; cms; data-warehouse; dev-laptops; hr-system; marketing-email; ml-notebooks; wiki | DIFF |
| note before data-warehouse | UNRESOLVED | UNRESOLVED | match |
| note before ml-notebooks | UNRESOLVED | UNRESOLVED | match |

- review: [RD] dev-laptops: Unresolved: 3 system(s) could reach the CDE through this change under some resolution, but no same-resolution test settled them (the verdict was already REVIEW, so these were not searched further): dev-laptops, hr-system, wiki. Treated as REVIEW (fail-closed).
- review: [RD] ml-notebooks: Change at ml-notebooks. ml-notebooks could go from OUT to OTHER only because of this change (ml-notebooks -> orders-db -> orders-api -> checkout-api); unresolved, together: which operations ml-notebooks -> orders-db carries (not recorded) The same change could also raise 5 system(s) that reach ml-notebooks: bi-dashboards, data-warehouse, marketing-email, ad-pixel-service, cms (routes and unresolved facts in the detail).
- grouped under dev-laptops: hr-system; wiki
- grouped under ml-notebooks: ad-pixel-service; bi-dashboards; cms; data-warehouse; marketing-email
- note: the change claims ml-notebooks -- orders-db carries only 'unknown'; a claim is not evidence, so the operation is treated as unknown

## H07 (M): engine BLOCK

| Field | Expected | Engine | Result |
|---|---|---|---|
| verdict | BLOCK | BLOCK | match |
| enters_cde | ad-pixel-service | ad-pixel-service | match |
| enters_other | cms; marketing-email | cms; marketing-email | match |
| moves_to_cde | (none) | (none) | match |
| review | (none) | (none) | match |
| reductions_pending | orders-api | orders-api | match |
| review membership | (none) | (none) | match |
| before_floor orders-api | OTHER | OTHER | match |
| before_worst orders-api | CDE | CDE | match |

- enters: [R2] ad-pixel-service: unrestricted connectivity to card data system (ad-pixel-service -> token-vault)
- enters: [R2C] cms: connected to CDE system (cms -> ad-pixel-service)
- enters: [R2C] marketing-email: connected to CDE system (marketing-email -> ad-pixel-service)
- reduction: orders-api OTHER -> UNRESOLVED (pending validation)

## H08 (B): engine REVIEW REQUIRED

| Field | Expected | Engine | Result |
|---|---|---|---|
| verdict | REVIEW | REVIEW | match |
| enters_cde | (none) | (none) | match |
| enters_other | (none) | (none) | match |
| moves_to_cde | (none) | (none) | match |
| review | dev-laptops | data-warehouse; dev-laptops | DIFF |
| reductions_pending | (none) | (none) | match |
| review membership | dev-laptops | ad-pixel-service; bi-dashboards; cms; data-warehouse; dev-laptops; hr-system; marketing-email; ml-notebooks; wiki | DIFF |

- review: [RD] data-warehouse: Change at orders-db. data-warehouse could go from OUT to OTHER only because of this change (data-warehouse -> orders-db -> dev-laptops -> log-aggregator -> jump-host); unresolved, together: whether log-aggregator forwards traffic from dev-laptops on to jump-host (not known); whether dev-laptops forwards traffic from orders-db on to log-aggregator (not known); whether orders-db forwards traffic from data-warehouse on to dev-laptops (not known) The same change could also raise 5 system(s) that reach orders-db: bi-dashboards, marketing-email, ml-notebooks, ad-pixel-service, cms (routes and unresolved facts in the detail).
- review: [RD] dev-laptops: Change at dev-laptops. dev-laptops could go from OUT to OTHER only because of this change (dev-laptops -> orders-db -> orders-api -> checkout-api); unresolved, together: whether orders-db forwards traffic from dev-laptops on to orders-api (not known) The same change could also raise 2 system(s) that reach dev-laptops: hr-system, wiki (routes and unresolved facts in the detail).
- grouped under data-warehouse: ad-pixel-service; bi-dashboards; cms; marketing-email; ml-notebooks
- grouped under dev-laptops: hr-system; wiki
