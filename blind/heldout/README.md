# Held-out blind set (DRAFT 2, not frozen)

Purpose: test the approved rules on cases they were not tuned on. The 17 cases in blind/cases and the v4 checks were used to design the rules, so agreement there is expected. Revised Nov 29 after ChatGPT's review of draft 1: H04, H06 and H07 replaced (they repeated tuned decisions), H05 wording fixed, M pinned.

Drafted by Claude, who also built the prototype. Claude has not run any engine or prototype on these cases. Daniel may replace, edit or add cases before freezing; record any change in the commit message.

## Freezing rules

- Freeze the cases, the fixtures in heldout/fixtures/, and the answers in expected_heldout.csv in one commit, before any engine or prototype touches them.
- Score once. If a held-out miss drives a fix, keep the first score and use a fresh case for the next independent check.

## Baselines and before-states

Judge against blind/CRITERIA.md (C7a-C7d as decided) and blind/v4/FORMAT.md (directional evidence).

- S: blind/v4/fixtures/S.json. checkout-api -- orders-api is restricted; only checkout-api may start traffic (a documented direct token push); orders-api cannot relay. Before-state: your frozen Part A answers for S.
- B: blind/v4/fixtures/B.json (the committed store, encoded). The token firewall is restricted both ways; systems that reach orders-api may use its restricted token operation (C6b). Before-state: your frozen Part A answers for B.
- M: blind/v4/fixtures/M.json. As S, but checkout-api -- orders-api has no segmentation evidence. The documented direct token push from checkout-api to orders-api is a known transfer fact, separate from the missing evidence. Before-state: S's frozen Part A answers, except orders-api, which has a confirmed connected-to basis through the push (in scope; OTHER, or CDE if the missing evidence turns out to be open). Record your M before-state for orders-api in the H07 notes.
- BH: heldout/fixtures/BH.json. B, plus a tested host control on the explicit erp -- orders-api link: traffic started by erp toward orders-api is blocked; orders-api toward erp stays open. Record your BH before-state for erp in the H04 notes.
- BV: heldout/fixtures/BV.json. B, plus recorded onward access: orders-db forwards traffic onward to orders-api. Traffic started by data-warehouse toward orders-db is blocked by a tested control; orders-db toward data-warehouse stays open. Record your BV before-state for data-warehouse and ml-notebooks in the H06 notes.

Same columns and recording rules as Part B (blind/README.md). Answers go in expected_heldout.csv.

| Case | Baseline | What the change says | Operations |
|---|---|---|---|
| H01 | S | Customer service gets an open link from the CRM to the payment API to look up transaction status. | add link crm -- checkout-api (open) |
| H02 | B | The patch server gets an open link to the data warehouse to pull software inventory reports. | add link patch-server -- data-warehouse (open) |
| H03 | S | The order database sends nightly order records (tokens only) to the HR system for commission reports. No network link is added; how the records are delivered is not documented. | add flow orders-db -> hr-system (TOKEN) |
| H04 | BH | ERP's explicit link to the order API, the link that carries the tested host control, is removed. | remove link erp -- orders-api |
| H05 | B | The log aggregator's explicit link to the order API is removed. | remove link log-aggregator -- orders-api |
| H06 | BV | ML notebooks get an open link to the order database for feature extraction. | add link ml-notebooks -- orders-db (open) |
| H07 | M | The payment API to order API link and its documented token push are decommissioned, and in the same change fraud scoring gets an open link to the token vault. | remove link checkout-api -- orders-api; remove flow checkout-api -> orders-api (TOKEN); add link fraud-scoring -- token-vault (open) |
| H08 | B | Engineer laptops get an open link to the order database for debugging. | add link dev-laptops -- orders-db (open) |

What each case is for (so a reviewer can object before freezing; it does not give the answers):
- H01 regression: an open link to a card data handler.
- H02 role variation: access to a patching provider.
- H03 C7a with two unresolved endpoints and an undocumented delivery mechanism.
- H04 removing the record that carries a tested one-direction control inside a flat zone.
- H05 removing a cross-zone link from a system already in scope.
- H06 a recorded multi-hop onward path next to a denied direction.
- H07 expansion and reduction in one change, from M's documented push.
- H08 how far B's C6b stipulation reaches when the new link targets an app database, not orders-api.
