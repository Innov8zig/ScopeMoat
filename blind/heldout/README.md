# Held-out blind set (FROZEN Nov 29, 2026)

Purpose: test the approved rules on cases they were not tuned on. The 17 cases in blind/cases and the v4 checks were used to design the rules, so agreement there is expected. Revised Nov 29 after ChatGPT's review of draft 1: H04, H06 and H07 replaced (they repeated tuned decisions), H05 wording fixed, M pinned. Revised again Nov 29 evening with Daniel's decisions: H04 is a model-only deletion (the control stays deployed); H06 records no operation evidence on the new link or the relay; H07's expansion moved to ad-pixel-service in the marketing zone, away from orders-api; M's orders-api before-state is scored as two fields; S, B and M are pinned as copies in heldout/fixtures/.

Drafted by Claude, who also built the prototype. Claude has not run any engine or prototype on these cases. Daniel may replace, edit or add cases before freezing; record any change in the commit message.

## Freezing rules

- Freeze the cases, the fixtures in heldout/fixtures/, and the answers in expected_heldout.csv in one commit, before any engine or prototype touches them.
- Score once. If a held-out miss drives a fix, keep the first score and use a fresh case for the next independent check.

## Baselines and before-states

Judge against blind/CRITERIA.md (C7a-C7d as decided) and blind/v4/FORMAT.md (directional evidence).

Every baseline file the set uses is in heldout/fixtures/, so a later edit to blind/v4/fixtures cannot change a held-out case. S.json, B.json and M.json are byte copies of blind/v4/fixtures at the time of pinning. sha256 at draft 3:

- S.json 77dc16a79df7, B.json 18789fef3854, M.json 2b362410ced2, BH.json beb8b80eac16, BV.json c59e0ca42ef4

- S: heldout/fixtures/S.json. checkout-api -- orders-api is restricted; only checkout-api may start traffic (a documented direct token push); orders-api cannot relay. Before-state: your frozen Part A answers for S.
- B: heldout/fixtures/B.json (the committed store, encoded). The token firewall is restricted both ways; systems that reach orders-api may use its restricted token operation (C6b). Before-state: your frozen Part A answers for B.
- M: heldout/fixtures/M.json. As S, but checkout-api -- orders-api has no segmentation evidence. The documented direct token push from checkout-api to orders-api is a known transfer fact, separate from the missing evidence. Before-state: S's frozen Part A answers, except orders-api, which has a confirmed connected-to basis through the push (in scope; OTHER, or CDE if the missing evidence turns out to be open). orders-api's M before-state is scored as two fields in expected_heldout.csv (Daniel, Nov 29): confirmed floor OTHER, from the documented token push; worst case CDE, if the path with missing segmentation evidence is open. Columns before_system, before_floor and before_worst hold it.
- BH: heldout/fixtures/BH.json. B, plus a tested host control on the explicit erp -- orders-api link: traffic started by erp toward orders-api is blocked; orders-api toward erp stays open. Record your BH before-state for erp in the H04 notes.
- BV: heldout/fixtures/BV.json. B, plus recorded onward access: orders-db forwards traffic onward to orders-api. Traffic started by data-warehouse toward orders-db is blocked by a tested control; orders-db toward data-warehouse stays open. Record your BV before-state for data-warehouse and ml-notebooks in the H06 notes.

Same columns and recording rules as Part B (blind/README.md). Answers go in expected_heldout.csv.

| Case | Baseline | What the change says | Operations |
|---|---|---|---|
| H01 | S | Customer service gets an open link from the CRM to the payment API to look up transaction status. | add link crm -- checkout-api (open) |
| H02 | B | The patch server gets an open link to the data warehouse to pull software inventory reports. | add link patch-server -- data-warehouse (open) |
| H03 | S | The order database sends nightly order records (tokens only) to the HR system for commission reports. No network link is added; how the records are delivered is not documented. | add flow orders-db -> hr-system (TOKEN) |
| H04 | BH | Delete the graph relationship that records the tested host control blocking ERP-initiated traffic to orders-api. Both systems remain in the flat app zone, and the deployed host control stays in place. | remove link erp -- orders-api |
| H05 | B | The log aggregator's explicit link to the order API is removed. | remove link log-aggregator -- orders-api |
| H06 | BV | ML notebooks get an open link to the order database. The stated purpose (feature extraction) is not operation evidence. | add link ml-notebooks -- orders-db (open, operation unknown) |
| H07 | M | The payment API to order API link and its documented token push are decommissioned, and in the same change the ad attribution service gets an open link to the token vault. | remove link checkout-api -- orders-api; remove flow checkout-api -> orders-api (TOKEN); add link ad-pixel-service -- token-vault (open) |
| H08 | B | Engineer laptops get an open link to the order database for debugging. | add link dev-laptops -- orders-db (open) |

What each case is for (so a reviewer can object before freezing; it does not give the answers):
- H01 regression: an open link to a card data handler.
- H02 role variation: access to a patching provider.
- H03 C7a with two unresolved endpoints and an undocumented delivery mechanism.
- H04 what ScopeGuard should return when the candidate graph loses the evidence of a deployed one-direction control inside a flat zone (the control itself stays).
- H05 removing a cross-zone link from a system already in scope.
- H06 a recorded multi-hop onward path next to a denied direction, where neither the new link nor the relay records which operations it carries.
- H07 expansion and reduction in one change, from M's documented push, with the expansion in a separate zone so the two halves do not interact through orders-api.
- H08 how far B's C6b stipulation reaches when the new link targets an app database, not orders-api.

## Encoding note (H06)

blind/v4/FORMAT.md reads an omitted operation as "any": an omitted relay `ops` means the relay forwards every operation, and an open link with no `operation` carries any. H06's new link therefore records `"operation": "unknown"` explicitly. The format has no way to say a relay forwards unknown operations, so BV's orders-db relay still reads as forwarding any. Daniel accepted this as a known encoding limit at the freeze (H06 notes); it is not evidence of which operations were verified.

## Freeze record

Answers by Daniel, Nov 29, 2026. One normalisation by Claude before the freeze: H06's verdict REVIEW REQUIRED was written as REVIEW, the sheet's vocabulary (PASS, BLOCK, REVIEW). Claude had put REVIEW REQUIRED in that cell in draft 3; no other cell was changed. No engine or prototype had run on these cases when they were frozen.
