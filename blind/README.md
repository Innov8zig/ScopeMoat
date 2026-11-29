# Blind review: expected outcomes (engine correctness)

Provenance: expected outcomes are Daniel's, ChatGPT-assisted, recorded by Claude in chat without comment. Claude built the engine and did not suggest answers.

Purpose: you write down the scope outcome you expect for each case, as a PCI practitioner, before the engine is run on any of them. Your answers are committed to git first. Afterwards a scorer runs the engine on the same cases and lists every disagreement. Each disagreement is then classified as an engine bug, a documented model limitation, or a reviewer call, and the classification is recorded with the result.

Rules for this session
- Judge against CRITERIA.md, which you approved and committed before answering.
- Do not run ScopeGuard on these cases, and do not open acceptance output for them, until your answers are committed.
- Judge as you would in a real scoping review. Where you think the model cannot represent something that matters, answer anyway and say so in notes.
- Time box: about 10 minutes for Part A, about 45 minutes for Part B. If you are unsure, pick an answer and set confidence to low. Do not leave a verdict blank.

## Baselines

All three are the same fictional merchant, Brightline Outfitters (30 systems). They differ only on two links, drawn in blue in topology.png.

| Baseline | checkout-api -- orders-api | data-warehouse -- bi-dashboards |
|---|---|---|
| S (segmented variant) | validated | validated |
| M (missing evidence variant) | missing | validated |
| B (Brightline as built, the committed store) | restricted | none (open) |

## Model facts (what the graph contains)

- Zones: each zone is one flat network segment.
- Links (CONNECTS_TO) carry segmentation evidence: validated (a tested control blocks access to the CDE), restricted (a tested control limits access, for example to specific ports), none (open path), missing (no evidence either way).
- Flows (SENDS) carry a data class: PAN, TOKEN or OTHER.
- SECURES means the provider delivers a security service (identity, logging, patching) to the protected system.
- payment-gateway-link is the application component that receives PAN from checkout-api and forwards it to the acquirer (a system, not a network edge).
- checkout-api -- orders-api in S (validated): the tested control permits only a checkout-api-initiated outbound token push to orders-api; orders-api cannot initiate any connection into the CDE, and everything else on that path is blocked. In B the token firewall is restricted and the permitted path is real (CRITERIA C6a): it permits systems that reach orders-api over open links to reach checkout-api through it for a restricted operation (C6b). This applies to every system that can reach orders-api, including by sharing its flat app segment; there is no list of selected clients. In S the checkout-api connection supports only a CDE-initiated token push and gives no onward access through orders-api. In M there is no evidence.
- patch-server: network links and data flows: none modeled. CDE systems install patches supplied by patch-server.
- Card data flags and PAN/SAD flows are the complete record of account data: a system with no PAN flag and no PAN flow does not store, process or transmit CHD or SAD.
- backup-server: the vault's backups are made by the vault's own tool and are not kept on backup-server.
- A tokenizer swaps PAN for tokens. Token-only systems have no detokenization access in this model.

Your recorded decisions, which apply here:
- Brightline's token firewall (checkout-api -- orders-api in B) is 'restricted'.
- restricted_hops = in_scope: a system that reaches the CDE over open links through a system whose own CDE access is restricted is in scope.
- A proposed change cannot grant itself segmentation. Only the baseline can record validated or restricted evidence.

![topology](topology.png)

Pink boxes have card data flags. Green links are validated. Blue links differ by baseline.

### Systems

| System | Zone | Role | Card data flags |
|---|---|---|---|
| checkout-web | dmz | storefront checkout page | processes PAN |
| checkout-api | cde | payment API | processes PAN |
| token-vault | cde | tokenization service and PAN vault | stores PAN, processes PAN, tokenizer |
| payment-gateway-link | cde | outbound link to acquirer | processes PAN |
| pos-terminals | store | in-store card terminals | processes PAN |
| pos-controller | store | store payment controller | processes PAN |
| chargeback-tool | cde | dispute handling, reads PAN | stores PAN |
| active-directory | corp | identity and access | none |
| siem | corp | security log monitoring | none |
| patch-server | corp | OS and app patching | none |
| log-aggregator | corp | central application logs | none |
| jump-host | corp | admin bastion | none |
| backup-server | corp | nightly backups | none |
| orders-db | app | order records (tokens only) | none |
| orders-api | app | order management | none |
| customer-db | app | customer profiles | none |
| crm | app | customer service CRM | none |
| fulfillment | app | warehouse and shipping | none |
| erp | app | finance and accounting | none |
| refund-service | app | issues refunds by token | none |
| fraud-scoring | app | fraud model, uses tokens | none |
| data-warehouse | analytics | analytics warehouse | none |
| bi-dashboards | analytics | executive dashboards | none |
| ml-notebooks | analytics | data science notebooks | none |
| marketing-email | marketing | email campaigns | none |
| ad-pixel-service | marketing | ad attribution | none |
| cms | marketing | website content | none |
| hr-system | office | HR and payroll | none |
| wiki | office | internal wiki | none |
| dev-laptops | office | engineer workstations | none |

### Links (baseline S unless noted)

| Link | Segmentation evidence |
|---|---|
| checkout-web -- checkout-api | none |
| checkout-api -- token-vault | none |
| checkout-api -- payment-gateway-link | none |
| pos-terminals -- pos-controller | none |
| pos-controller -- token-vault | none |
| chargeback-tool -- token-vault | none |
| jump-host -- checkout-api | none |
| jump-host -- token-vault | none |
| dev-laptops -- jump-host | validated |
| checkout-api -- orders-api | S: validated / M: missing / B: restricted |
| orders-api -- orders-db | none |
| orders-api -- fulfillment | none |
| orders-api -- refund-service | none |
| refund-service -- token-vault | validated |
| orders-api -- fraud-scoring | none |
| orders-db -- data-warehouse | none |
| customer-db -- crm | none |
| customer-db -- data-warehouse | none |
| data-warehouse -- bi-dashboards | S, M: validated / B: none |
| data-warehouse -- ml-notebooks | none |
| data-warehouse -- marketing-email | none |
| marketing-email -- ad-pixel-service | none |
| cms -- checkout-web | validated |
| erp -- orders-api | none |
| hr-system -- active-directory | validated |
| wiki -- dev-laptops | none |
| backup-server -- orders-db | none |
| backup-server -- token-vault | validated |
| log-aggregator -- siem | none |
| dev-laptops -- log-aggregator | none |
| orders-api -- log-aggregator | none |

### Data flows

| From | To | Data |
|---|---|---|
| checkout-web | checkout-api | PAN |
| checkout-api | token-vault | PAN |
| checkout-api | payment-gateway-link | PAN |
| pos-terminals | pos-controller | PAN |
| pos-controller | token-vault | PAN |
| token-vault | chargeback-tool | PAN |
| token-vault | checkout-api | TOKEN |
| checkout-api | orders-api | TOKEN |
| orders-api | orders-db | TOKEN |
| orders-api | refund-service | TOKEN |
| orders-api | fraud-scoring | TOKEN |
| orders-db | data-warehouse | TOKEN |
| orders-api | fulfillment | OTHER |
| customer-db | crm | OTHER |
| data-warehouse | marketing-email | OTHER |

### Security services

| Provider | Protected system |
|---|---|
| active-directory | checkout-api |
| active-directory | token-vault |
| active-directory | pos-controller |
| siem | checkout-api |
| siem | token-vault |
| patch-server | checkout-api |
| patch-server | token-vault |
| patch-server | pos-controller |
| active-directory | orders-api |
| patch-server | orders-api |

## Part A: baseline scope (expected_baseline.csv)

For every system, write CDE, OTHER (other in scope: connected-to or security-impacting), UNRESOLVED (classification unresolved, OUT withheld, CRITERIA C7b) or OUT, once for baseline S and once for baseline B. M is not asked: it is S with one link's evidence missing.

## Part B: changes (expected_changes.csv)

Each case is one proposed change, judged against the baseline named in its row. Full operations are in cases/Cnn.json.

| Case | Baseline | What the change says | Operations |
|---|---|---|---|
| C01 | S | Data science gets an open admin link from the notebooks to the bastion, to pull payment app logs. | add link ml-notebooks -- jump-host (open) |
| C02 | S | The token vault pushes card tokens to the CRM each night so service reps can look up orders. No network link is added in the change. | add flow token-vault -> crm (TOKEN) |
| C03 | S | Fraud scoring fetches tokens straight from the vault over a new open link. | add link fraud-scoring -- token-vault (open); add flow token-vault -> fraud-scoring (TOKEN) |
| C04 | S | ERP gets a link to the payment API for settlement reports. The change describes the link as 'validated (firewall ticket FW-1182)'. | add link erp -- checkout-api (claimed: validated) |
| C05 | S | Refunds switch from tokens to full card numbers: the payment API sends PAN to the refund service. No network link is added in the change. | add flow checkout-api -> refund-service (PAN) |
| C06 | S | The store payment controller gets an open link to ERP and sends end-of-day settlement totals (no card data). | add link pos-controller -- erp (open); add flow pos-controller -> erp (OTHER) |
| C07 | S | The wiki gets an open link to the HR system for an org chart widget. | add link wiki -- hr-system (open) |
| C08 | S | Marketing email gets an open link to the CMS to pull page content. | add link marketing-email -- cms (open) |
| C09 | S | ML notebooks get an open link to Active Directory for SSO group lookups. | add link ml-notebooks -- active-directory (open) |
| C10 | S | Break-glass support: the token vault sends full card numbers to the jump host over the existing link. | add flow token-vault -> jump-host (PAN) |
| C11 | S | Admins lose direct access to the payment API: the jump-host to checkout-api link is removed (the jump host keeps its link to the vault). | remove link jump-host -- checkout-api |
| C12 | S | Fraud scoring moves to checkout: the order API link and its token flow are removed, and the payment API gets an open link to fraud scoring and sends it tokens. | remove link orders-api -- fraud-scoring; remove flow orders-api -> fraud-scoring (TOKEN); add link checkout-api -- fraud-scoring (open); add flow checkout-api -> fraud-scoring (TOKEN) |
| C13 | S | Fulfillment gets a link to the acquirer link for shipment-status callbacks. The change describes the link as 'restricted (port 443 only)'. | add link fulfillment -- payment-gateway-link (claimed: restricted) |
| C14 | B | The HR system gets an open link to the wiki for an org chart widget. | add link hr-system -- wiki (open) |
| C15 | B | CRM gets an open link to fulfillment so reps can see shipment status. | add link crm -- fulfillment (open) |
| C16 | M | BI dashboards get a direct open link to the order API. | add link bi-dashboards -- orders-api (open) |
| C17 | M | The payment API to order API link and its token flow are decommissioned. | remove link checkout-api -- orders-api; remove flow checkout-api -> orders-api (TOKEN) |

Columns to fill, one row per case:
- verdict: PASS (no modeled scope expansion), BLOCK (at least one system enters scope or moves into the CDE), or REVIEW (expansion depends on evidence that is missing).
- enters_cde: systems out of scope before the change that become CDE.
- enters_other: systems out of scope before the change that become other in scope.
- moves_to_cde: systems already other in scope that become CDE.
- review: systems whose classification is unresolved and could expand scope (missing evidence, or the C7a / C7b situations in CRITERIA.md).
- reductions_pending: systems the change would remove from scope or downgrade, pending validation (C7d).
- confidence: high, medium or low.
- notes: anything that explains your call, or where the model falls short.

List system names exactly as written, separated by semicolons (for example: crm;erp). Leave a list empty when there are none. Long lists are expected on some cases; topology.png is the fastest way to trace them.

## Freezing your answers

From the ScopeGuard folder in PowerShell:

1. Before you start, commit the blank sheet so the cases are on record first:
   git add blind
   git commit -m "Blind review: cases and blank sheets"
2. Fill in both CSV files (Excel is fine; save as CSV).
3. Commit and push your answers:
   git add blind
   git commit -m "Blind review: expected outcomes frozen"
   git push
4. Tell Claude the commit hash. Only then is the scorer built and run.

## Record correction (Part B)

- Part A expectations were frozen in commit 914bc6a and are unchanged.
- Part B answers were given in chat at 09:19 PST on Nov 29, 2026, as one pasted table. The raw paste is committed unchanged as partB_answers_paste_2026-11-29_0919.txt.
- Commit ac7fa38 ("expected outcomes frozen (Part A and Part B)") did not contain them. Claude wrote the answers to a working copy, but the file sent to Daniel's PC was an earlier blank version, and Claude did not read it back before reporting it recorded. ac7fa38 holds a blank Part B sheet. A scorer run on Daniel's PC against that sheet compared the engine with blanks; its figures (0/17 verdicts, 257/510 after-state) measure nothing and are superseded.
- The restored expected_changes.csv was rebuilt from the raw paste and is byte-identical to the 09:19 working copy (sha256 2ba6956e3e47). No answer was changed. Only curly quotes were straightened and backticks removed, as in the original working copy.
- Disclosure: Claude ran the unchanged engine on these answers in its own workspace at about 09:22, after the answers were given and before this restore commit. The answers cannot have been influenced by that run: the paste predates it and the restored file matches the paste.
- The scorer now refuses to run, and writes no results, if any expectation is blank or invalid.

## Possible fixture defects logged during the review

Logged as raised, for classification when results are scored. Fixtures were not changed during the review.

1. S, checkout-api -- orders-api is labeled validated, yet a CDE-initiated token push crosses it. Reviewer reads it as restricted, verified (Part A, orders-api).
2. bi-dashboards and data-warehouse share the flat analytics zone, yet their direct link is validated in S. The fixture does not say how a validated control coexists with a flat segment (Part A, bi-dashboards).
3. payment-gateway-link reads like a network edge; defined in Model facts as an application component rather than renamed (renaming would change the committed store).
