# Provider reference graphs: gaps, inexpressible facts and schema choices

Five input graphs (`graphs/A1.json` ... `graphs/G2.json`) built from the published sources listed in `SOURCES.md`.
The only scope input per case is its CDE seed. The expected labels (`labels.json`, `labels_addendum.json`) were not
opened while building. Neither the engine, `verify.py`, the loader, nor any scoring was run in this session.

## Format

Each file holds the JSON fixture format that `scopemoat/rules_v5.py` `load_baseline` reads under the `"graph"` key:
`systems` (name, zone, stores_pan, processes_pan), `links` (a, b, segmentation, from, relay; operation left out),
`flows` (source, target, data; mechanism left out) and `secures` ([provider, target] pairs). This carries the same
properties the SSC run wrote straight into Relate (`origin/ssc-reference-examples:experiments/ssc_examples/run.py`:
`System` nodes, `CONNECTS_TO {segmentation, from_json, relay_json}`, `SENDS`, `SECURES`).

Keys the loader does not read, added for traceability: `case`, `description`, `cde_seed`, `groups_for_reporting_only`,
and on items `source`, `stated`, `unstated`, `permission`, `data`, `citation`, `secures_sources`, `no_secures_source`.
From reading `load_baseline`, it only accesses named keys, so these should be ignored. That was checked by reading the code, not by loading the files.

Where rules_v5 reads the facts (read from `rules_v5.Model._directions` and `scope_of.forwards`):
- Direction: `from[x]` on a link is the segmentation for traffic **initiated by x** toward the other end; an end not
  in `from` falls back to the link's `segmentation`. Every link here sets `from` for both ends explicitly, and `a` is
  always the stated initiator.
- Forwarding: `relay[x]` on a link records whether x forwards traffic **onward to the other end of that link**
  (`relay[(n, y)]`, n = the forwarding system, y = its egress neighbour). Forwarding facts are therefore placed on the
  forwarding system's **egress** links, keyed by the forwarding system. There is no ingress key.

## Schema choices that apply to every case

- **G-SEED.** A CDE seed is written as `processes_pan: true`, `stores_pan: false`, mirroring the SSC run's `cde-app`.
  The engine treats either flag the same way. Whether a seed stores or processes data is UNSTATED.
  `false/false` on every other system means "not given as a CDE seed", not "the source says it handles no account data".
  The one exception is A3's `non-cde-resource-via-api-gateway`, where the source does state this.
- **G-ZONE.** Each system gets its own zone, named after it. Zones are UNSTATED by the sources. The engine treats two
  systems in one zone as one open segment (R1S, plus implicit `none` both ways). G1 states that every unlisted path is
  blocked, so a shared zone would contradict the source. G2's project boxes are reporting groups only
  (`groups_for_reporting_only`), not zones.
- **G-SEG (NOT EXPRESSIBLE: "a connection exists, its control is not stated").** Segmentation takes one of four
  values: `validated` (tested block), `restricted` (tested limit), `none` (open) and `missing` (no evidence). A
  connection the source states, with no stated control, is known to carry traffic, so `validated` is wrong. Whether it
  is `none` or `restricted` is UNSTATED. These links record `missing`, the schema's no-evidence value.
  The cost: in the best case the engine treats `missing` as blocked, so it drops a stated connection. It keeps it only
  in the worst case. Recording `none` instead would assert an open link (R2 or R4 reachability). `restricted` would
  assert a tested control and, under the default `in_scope` hop policy, default forwarding (C6b).
  Affected after the review fixes: A1's two log links, A2 (both peerings), A3 (both links) and G2 (all ten links).
- **G-DIR (NOT EXPRESSIBLE where the control is unstated).** A one-way stated edge needs its reverse direction to be
  "not stated". The schema can only record that as `missing`. When the forward direction is also `missing` (G-SEG),
  the two directions are identical and the stated direction is lost. It survives only as the `stated` annotation and
  the `a` -> `b` order. Affected after the review fixes: A1's log links and every one-way G2 edge.
- **G-VAL.** A stated denial is recorded as `validated`. The engine defines `validated` as a *tested* control
  (`engine.py` docstring: "a tested control blocks access to the CDE"). **The sources state blocking; none states
  testing.** The AWS tables are introduced as "not a comprehensive list of firewall rules. The information is for
  guidance purposes only." (p. 47). Whether any of these controls was tested is UNSTATED. Every `validated` value in
  the primary graphs (A2, A3 and G2 have none):

  | Case | Link | Validated direction | Source sentence |
  |---|---|---|---|
  | A1 | Non-PCI-Workload-Prod-Account -- PCI-Workload-Prod-Account (`segmentation` field) | link fallback | Table 1, p. 47: rule "Deny non-PCI workload traffic accessing PCI-Production-Workload traffic" |
  | A1 | same | Non-PCI -> PCI | Table 1, p. 48 sub-row: Source Non-PCI-Workload-Prod-Account VPC, Destination PCI-Workload-Prod-Account VPC, Action Deny (repeated in Table 3, p. 54) |
  | A1 | same | PCI -> Non-PCI | Table 1, p. 47 sub-row: Source PCI-Workload-Prod-Account VPC, Destination Non-PCI-Workload-Prod-Account VPC, Deny, "Blocks non-PCI traffic to PCI workloads." (repeated in Table 3, p. 54) |
  | G1 | user -- main-web-app | main-web-app -> user | Text under Figure 3: "a connection can be initiated between two entities only in the directions described by the preceding list ... Any path or request direction that isn't explicitly described is blocked by segmentation." |
  | G1 | user -- checkout-app | checkout-app -> user | same sentence; also "segmentation prevents any remote caller (other than a cardholder) from initiating a connection into the CDE directly or indirectly." |
  | G1 | main-web-app -- cart-db | cart-db -> main-web-app | same sentence |
  | G1 | main-web-app -- session-store | session-store -> main-web-app | same sentence |
  | G1 | main-web-app -- main-app-db | main-app-db -> main-web-app | same sentence |
  | G1 | main-web-app -- logging | logging -> main-web-app | same sentence |
  | G1 | checkout-app -- cart-db | cart-db -> checkout-app | same sentence; also "Figure 3 shows that the only ingress path to the checkout application is from the user." |
  | G1 | checkout-app -- main-app-db | main-app-db -> checkout-app | same two sentences |
  | G1 | checkout-app -- logging | logging -> checkout-app | same two sentences |
  | G1 | checkout-app -- dns | dns -> checkout-app | same two sentences |
  | G1 | checkout-app -- ntp | ntp -> checkout-app | same two sentences |
  | G1 | checkout-app -- tokenization-service | tokenization-service -> checkout-app | "Any path or request direction that isn't explicitly described is blocked by segmentation." |
  | G1 | checkout-app -- card-processor | card-processor -> checkout-app | same sentence; also "segmentation prevents any remote caller (other than a cardholder) from initiating a connection into the CDE directly or indirectly." |

  **Decided by Daniel, 2026-12-04:** `validated` stays in the PRIMARY graphs. The variants `A1_gval_restricted.json`
  and `G1_gval_restricted.json` set every `validated` value to `restricted`. They are reported as label-change tables
  only (`VARIANTS.md`).
- **G-RESTR.** A stated allowed connection through a stated limiting control is recorded as `restricted`. That is A1
  Network->PCI, past the firewall that "allow[s] only necessary traffic". It is also every listed G1 direction, since
  "any path or request direction that isn't explicitly described is blocked by segmentation". Whether these controls
  were tested is UNSTATED. The alternative is `none`.
- **G-RW (NOT EXPRESSIBLE: read-only vs write-only).** G1 gives R, W or R&W "from the caller's perspective". The
  schema has no per-link data-direction or permission field, so all three become the same thing: a connection the
  caller may initiate. The permission survives only as the `permission` annotation.
  - **What `operation` means in rules_v5.** It is a traffic label that controls which multi-hop routes can chain
    through relays. It does not record which way data moves.
    - The loader reads it with a default of `any` (`rules_v5.py:55-57`, `:1331`, `:1336`).
    - `_directions` copies the same `op` onto **both** directions of the link (`rules_v5.py:103-107`), so it cannot
      say anything about one direction only.
    - Its only use is route matching:
      - `_meet(t, e)` (`rules_v5.py:138-144`): "Traffic labelled t crossing a link that carries e. 'any' carries every
        operation." It returns `t` or `e` when they are compatible and `None` (route blocked) when they are two
        different specific labels.
      - `_passes(ops, t)` (`rules_v5.py:147-154`) narrows labels at a relay that forwards only some operations.
      - Both are applied only to transit steps: `leaving` (`rules_v5.py:211-221`), `_python_transit`, `_forward_best`,
        `_forward_exhaustive` and `_transit`.
    - The direct rules R1, R1S, R2, R2C, R3 and R3U (`rules_v5.py:229-271`) never read it.
    - A change that claims an operation is downgraded to `unknown` (`rules_v5.py:381-384`). `unknown` becomes `any`
      in the worst case or when the operation is resolved as a fact (`rules_v5.py:197-201`).
  - **Why G1 stays at `any`.** G1 checkout-app -> cart-db ("reads a cart ID", R) and checkout-app -> main-app-db
    ("write-only database service account", W) are left at the default `any`. Writing `"read"` or `"write"` there would
    not say "checkout only reads" or "checkout only writes". It would say "only traffic labelled read (or write) may
    cross this link, in either direction". That would cut transit routes whose labels do not match, which the source
    does not state.
  - **Closest available encoding.** The source's direction fact (only checkout-app initiates) is already carried by
    `from` (`restricted` from checkout-app, `validated` from the database). That is the part of the R/W statement the
    schema can hold.
- **G-DATA.** The data classes are `PAN`, `TOKEN` and `OTHER`; `validate_graph` rejects `SAD` in a baseline.
  "CHD and SAD" is recorded as one `PAN` flow. That loses nothing for R1, which treats PAN and SAD alike.
  Flows are recorded only for account data (`PAN`) and tokens (`TOKEN`). Other data statements stay as `data`
  annotations on the link, because `OTHER` would assert a class the source does not give. Those statements are
  "session ID", "cart ID", "logs" and "no CHD/SAD".
  A PAN flow on an R&W edge is written initiator -> target. R1 marks both ends of a PAN flow, so the direction does not
  change R1. Which half of the R&W exchange carries the account data is UNSTATED. Flow `mechanism` is left to the loader
  default `unknown` (UNSTATED). Every flow sits on a stated link.
- **G-CITE.** On flows the schema uses `source` for the sending system, so a flow's citation is in `citation`.
  `secures` entries must be two-element pairs, because the loader unpacks `for p, c in ...`. Their citations are in
  the parallel `secures_sources` list, in the same order.
- **G-NOLINK.** "No connectivity" is expressed by having no link. With no link, neither direction exists in the
  best or the worst case. This covers A1's test accounts and Other-Accounts, A2's missing CDE/out-of-scope peering
  and every unlisted G1 pair.
- **G-POLICY.** `restricted_hops` is not set, so the engine default (`in_scope`) applies. The sources do not state a
  hop policy (UNSTATED).

## A1, AWS Figure 12 account structure

- **A1-NE1, NOT EXPRESSIBLE. Management-Account applies SCPs to all accounts** (p. 23, "organization policies are
  enforced by using SCPs"; also pp. 21, 44 item 3). The schema has no control-plane edge, so the node is kept with
  no edge. The closest option is a `SECURES` Management-Account -> PCI-Workload-Prod-Account pair (R3, "can change
  the configuration of a CDE system"). That would make the management account security-impacting, and anything that
  can reach it a candidate for R3U. The p. 23 sentence "You should consider the management account in-scope" is a
  scope conclusion, not a connection fact, and was not used.
- **A1-NE2, NOT EXPRESSIBLE: per-ingress forwarding.** rules_v5 keys a forwarding record by (forwarder, egress
  neighbour) only. The source says something narrower: Network-Prod-Account returns inspected traffic to the account it
  came from (Fig 13 step 6, Fig 19 steps 5-6). In rules_v5, returning traffic to the neighbour it came from is not
  relaying (the `y == u` step is skipped), so nothing needs recording for it. Whether Network-Prod forwards one
  account's traffic on to a *different* account is UNSTATED, so no relay is recorded. That direction is `restricted`,
  so the C6b default (restricted links forward under `in_scope`) applies.
- internet <-> PCI-Workload-Prod-Account: `restricted` both ways (G-RESTR). Inbound is limited to allowlisted known
  sources plus deny rules (Table 1, pp. 47-48). Outbound is limited to allowlisted known destinations (Table 2, p. 51)
  through the same IGW (p. 52 item 8). This replaces the fact list's internet->Network-Prod link (F-OPEN-1, below).
- PCI <-> Network-Prod: `restricted` both ways over PrivateLink for inspection. Both directions have Allow sub-rows in
  Table 1 (p. 47); Fig 13 steps 2 and 6 describe the journey. There is no relay (A1-NE2).
- Shared-Services <-> Network-Prod: `restricted` both ways, over PrivateLink (p. 53 item 2), with Allow rows both ways
  in Table 3 (p. 54).
- Shared-Services <-> PCI: `restricted` both ways, the Transit Gateway delivery hop (p. 54 item 7), with Allow rows
  both ways in Table 3 (pp. 53-54).
- Shared-Services also `SECURES` PCI (IAM Identity Center, KMS, p. 45 item 6). Identity and key management are read
  as "security services" (R3). That reading is a mapping choice, not the source's wording.
- Security-Tooling `SECURES` PCI (p. 45 item 5). No network link is stated for it.
- PCI->Log-Archive and Network->Log-Archive: `missing` both ways. The log data class is UNSTATED, so no flow is written.
- Non-PCI <-> PCI: `validated` both ways (G-VAL). The Table 1 deny rule has one sub-row in each direction
  (pp. 47-48), and Table 3 (p. 54) repeats the pair.
- PCI-Workload-Prod-Account has `stores_pan: true`. p. 23 lists "Resources that store account data at rest" among the
  resources hosted in PCI application accounts.
- The test accounts and Other-Accounts are nodes with no links (G-NOLINK). Their citation is the Fig 12 legend
  ("PCI DSS Out-of-Scope Resources") and p. 31.
- The fact list's directions were applied as given. Where the cited source differed, **the source wins**: this is the
  user's ruling of 2026-12-04 on F-OPEN-1, applied to every such conflict (listed under the fixes below).

## A2, AWS non-transitive VPC peering (p. 32)

- The no-forwarding fact is placed where rules_v5 reads it. Both of connected-account's egress links carry
  `relay: {"connected-account": {"status": "none"}}`: one gives relay[(connected-account, cde-account)], the other
  relay[(connected-account, out-of-scope-account)]. connected-account has exactly two peers, so "forwards nothing
  toward y, from any ingress" equals the stated "does not forward between its two peers".
- Both peerings are `missing` (G-SEG): p. 32 says security groups *can* control peering traffic, not that they do.
- There is no cde-account/out-of-scope-account link (G-NOLINK).

## A3, AWS API Gateway (Figure 10, pp. 35-36)

- **A3-NE1, NOT EXPRESSIBLE: connection termination with a new onward connection.** p. 35: "the connections from
  CDE systems and services are terminated by your custom API instance, and a new connection is established from your
  API instance to the non-CDE destination". The schema's forwarding record is `none` or `usable`. The gateway
  re-originates requests, so the communication does continue, but the network connection does not.
  `relay none` on api-gateway's egress links would assert the gateway carries nothing onward, which is stronger than
  the source. `usable` would assert transit forwarding and contradict the termination. No relay is recorded.
  rules_v5 therefore treats api-gateway's forwarding as an unknown fact: it forwards in the worst case and does not in
  the best case. The links are `missing`, so the C6b restricted default does not apply.
- The data fact is expressed: non-cde-resource-via-api-gateway has `stores_pan/processes_pan: false` and no `SECURES`.
- Both links are `missing` (G-SEG).

## G1, Google Figure 3

- Each listed edge is `from[initiator] = restricted`, `from[target] = validated` (G-RESTR, G-VAL). The source says "a
  connection can be initiated between two entities only in the directions described".
- R / W / R&W: NOT EXPRESSIBLE (G-RW).
- "The only ingress to checkout-app is from the user" is expressed by the directions: every link into checkout-app
  is `validated` from the other end except user->checkout-app. No forwarding fact is stated or needed.
- "No out-of-scope service provides configuration or security data to checkout-app" is expressed as no `SECURES`
  (cited in `no_secures_source`).
- PAN flows in both halves of each R&W account-data exchange (G-DATA):
  - user <-> checkout-app;
  - checkout-app <-> tokenization-service;
  - checkout-app <-> card-processor.

  The reverse halves were added after review G1-R4. user and card-processor keep `stores_pan/processes_pan: false`
  (G-SEED). The flows are data facts from the source.
- tokenization-service keeps `stores_pan: false`. The source makes storage conditional ("If payment profiles are
  used, the cardholder data is stored in the tokenization service"), so it is UNSTATED (review G1-R5).
- `operation` stays at the default `any` on every link (see G-RW for why it cannot express R or W).
- logging is one node (Cloud Logging / "a logging service").

## G2, Google Figure 7

- All ten links are `missing` both ways (G-SEG, G-DIR). No segmentation is stated for this architecture.
- The figure's arrows may show data direction rather than the initiator. This applies to transaction-db -> looker,
  inventory-db -> ecommerce-webapp and the Pub/Sub links. The fact list's order is kept and the initiator is marked
  UNSTATED in `unstated`.
- `TOKEN` flows on every arrow the Figure 7 legend draws as "Tokenized data":
  - cde-project -> pubsub;
  - pubsub -> dataflow;
  - dataflow -> transaction-db;
  - dataflow <-> cloud-dlp.

  All but the first were added after review G2-R2. rules_v5 does not read `TOKEN` (R1 counts only PAN and SAD), so
  these flows are traceability only.
- The cde-project -> pubsub link's `data` annotation cites the Figure 7 legend ("Tokenized data", a separate class
  from the red "CHD and PAN data"). The fact list said "no CHD", which the source does not state for that hop. The
  annotation also keeps the note that the CHD check runs only before data is published onward (review G2-R6). The link
  `data` field is an annotation: rules_v5 does not read it (`_create_link`, `rules_v5.py:1334-1338`).
- cde-project has `stores_pan: true`, from the Figure 7 token vault and the text under Figure 6 (review G2-R4).
- **G2-NE1, NOT EXPRESSIBLE: content inspection.** "Sensitive Data Protection verifies that it doesn't contain CHD"
  before publishing. The schema has no data-sanitization concept. cloud-dlp is a plain node linked to dataflow. It is
  not `SECURES` to the CDE, because it inspects dataflow's data, not a CDE system. The closest options are a
  `SECURES` cloud-dlp->cde-project pair (not stated) or a flow class (none fits).
- The project boxes are reporting groups only (G-ZONE).

## Fixes after review

Rule for these fixes: change only what `REVIEW.md` shows to be unsupported or missing against the source. Where the
build fact list and the cited source conflict, the source wins (user ruling of 2026-12-04, first made on F-OPEN-1).

| Review item | Fix |
|---|---|
| A1-R1, A1-R2 (**F-OPEN-1, resolved**) | Fact-list error. internet->Network-Prod-Account removed; internet<->PCI-Workload-Prod-Account added (IGW, GWLB endpoint in the PCI account's Inspect subnet), `restricted` both ways. Cites Fig 13 p. 46 items 1-2, Table 1 p. 47, p. 48 deny rows, Table 2 p. 51, p. 52 item 8. PCI<->Network-Prod stays the PrivateLink inspection hop. |
| A1-R9 (PCI -> internet) | Covered by the same link's PCI-initiated direction (`restricted`, Table 2 p. 51, p. 52 item 8). Shared-Services <-> internet was not added: Fig 19 only draws an IGW on Shared-Services, with no stated traffic. |
| A1-R3 | PCI->Network-Prod changed from `missing` to `restricted` (Table 1 PCI VPC -> Network VPC Allow; Fig 13 step 2). |
| A1-R4 | Relay `Network-Prod-Account: usable` removed. The source returns inspected traffic to its origin account (p. 48 item 6, p. 54 item 6), which is not relaying. The Fig 19 forwarding claim and its p. 53 item 4 citation were dropped. |
| A1-R5 | Fact-list wording "via Transit Gateway" corrected to AWS PrivateLink (p. 53 item 2). |
| A1-R6 | Shared-Services<->Network-Prod changed from `missing` to `restricted` both ways (Table 3, p. 54; p. 53 item 4). |
| A1-R7 | Link Shared-Services<->PCI added, `restricted` both ways (p. 54 item 7; Table 3 pp. 53-54). |
| A1-R10 | PCI->Non-PCI changed from `missing` to `validated` (second deny sub-row). Citation rewritten to separate the two sub-rows. |
| A1-R14 | `secures_sources` stated text now lists every service p. 45 item 5 names. |
| A1-R16 | PCI-Workload-Prod-Account `stores_pan` set to true (p. 23). |
| A1-R17 | Test/Other account citations now give the Fig 12 legend as well as p. 31. |
| A2-R2 | connected-account<->out-of-scope-account `stated` text now says "connections" as the source does, with peering only implied. Values unchanged. |
| A3-R1 | cde-vpc-resources citation corrected: Fig 10 labels the box "VPC"; the CDE identification comes from p. 35. |
| A3-R3 | The `stated` text and citation now include the "front door" (api-gateway -> backend) use from p. 35. `from` stays `missing` both ways. |
| G1-R4 | Reverse PAN flows added: tokenization-service->checkout-app, card-processor->checkout-app, checkout-app->user. |
| G2-R2 | TOKEN flows added: pubsub->dataflow, dataflow->transaction-db, dataflow->cloud-dlp, cloud-dlp->dataflow. |
| G2-R4 | cde-project `stores_pan` set to true. |
| G2-R6 | cde-project->pubsub `data` annotation now cites the Figure 7 legend instead of the fact list's "no CHD". The source text adds the transaction processing project's "isn't security-impacting ... cannot provide an attacker with access to CHD", and the note that the CHD check runs before publishing onward is kept. The annotation is not read by rules_v5. |
| G2-R7 | Initiator uncertainty also marked on the Pub/Sub links. |

Not changed, with reasons:

| Review item | Why not |
|---|---|
| A1-R8 | No specific TGW attachment beyond A1-R7 is stated as carrying traffic. The route-table hints are not a described connection. |
| A1-R11 | Reasonable encoding, kept. A Shared-Services->Log-Archive link would be an inference; the source does not state it. |
| A1-R12 | Management-Account SCPs: NOT EXPRESSIBLE (A1-NE1). The p. 23 in-scope sentence is a scope conclusion. |
| A1-R13 | The source does not call the log archive a security service to the CDE (judgment item). |
| A1-R15, A1-R18, A1-R19 | OK notes. |
| A2-R1, A2-R3, A2-R4, A2-R5 | OK. |
| A3-R2 | **Decided by Daniel, 2026-12-04:** keep one node (matches the committed labels_addendum entry A3-05). Fig 10's Internet, corporate data center applications and other AWS services stay collapsed into non-cde-resource-via-api-gateway. |
| A3-R4 | Termination plus a new connection is NOT EXPRESSIBLE (A3-NE1). Both relay values would misstate the source. |
| A3-R5 | The source calls API Gateway itself a segmentation boundary. The schema puts segmentation on links, and the source does not say which hop carries the control. **Decided by Daniel, 2026-12-04:** do not pick an encoding. The PRIMARY keeps `missing` on both links. Three sensitivity variants are added: `variants/A3_r5_gw_noncde.json`, `variants/A3_r5_cde_gw.json` and `variants/A3_r5_both.json` (`VARIANTS.md`). |
| A3-R6, A3-R7 | OK notes. |
| G1-R5 | Storage in the tokenization service is conditional in the source (UNSTATED). |
| G1-R6 | Flags on external parties are G-SEED encoding; R1 already reads the PAN flows. |
| G1-R1, G1-R2, G1-R3, G1-R7, G1-R8, G1-R9 | OK. |
| G2-R3 | The source does not say cloud-dlp provides security services to the CDE (G2-NE1). |
| G2-R1, G2-R5, G2-R8, G2-R9 | OK. |
