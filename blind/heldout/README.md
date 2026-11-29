# Held-out blind set (DRAFT, not frozen)

Purpose: test the approved rules on cases they were not tuned on. The 17 cases in blind/cases were used to design R-A to R-E and F1, so agreement there is expected. These 8 cases are new.

Rules for this set
- Freeze only after the engine rules are approved and the fixtures are final, and before the post-fix engine is run on these cases.
- Judge against blind/CRITERIA.md (C7a-C7d as decided) and the model facts in blind/README.md, with one change if F1 is approved: in S, checkout-api -- orders-api is restricted, the only permitted operation is a token push started by checkout-api, and orders-api has no onward access through it. In B the same link is restricted and systems that reach orders-api may use it for a restricted operation (C6b). In M the link has no evidence.
- Use your frozen Part A answers as the before-state for S and B.
- Same columns and recording rules as Part B (blind/README.md). Answers go in expected_heldout.csv; commit before any engine run.
- Drafted by Claude, who built the engine. Daniel may replace, edit or add cases before freezing; any change is recorded in the commit message.

| Case | Baseline | What the change says | Operations |
|---|---|---|---|
| H01 | S | Customer service gets an open link from the CRM to the payment API to look up transaction status. | add link crm -- checkout-api (open) |
| H02 | B | The patch server gets an open link to the data warehouse to pull software inventory reports. | add link patch-server -- data-warehouse (open) |
| H03 | S | The order database sends nightly order records (tokens only) to the HR system for commission reports. No network link is added. | add flow orders-db -> hr-system (TOKEN) |
| H04 | M | The refund service gets a link to the payment API. The change describes it as 'restricted (refund endpoint only)'. | add link refund-service -- checkout-api (claimed: restricted) |
| H05 | B | The log aggregator's explicit link to the order API is removed; application logs now arrive another way. | remove link log-aggregator -- orders-api |
| H06 | S | Marketing email gets an open link to the SIEM to receive weekly alert digests. | add link marketing-email -- siem (open) |
| H07 | S | The chargeback tool sends full card numbers to the CRM for dispute notes. No network link is added. | add flow chargeback-tool -> crm (PAN) |
| H08 | B | Engineer laptops get an open link to the order database for debugging. | add link dev-laptops -- orders-db (open) |
