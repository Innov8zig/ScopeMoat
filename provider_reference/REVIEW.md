# Cold review: provider_reference input graphs A1, A2, A3, G1, G2 against the cited sources

**Method.** I extracted the AWS PDF text with pypdf. Printed page numbers match the PDF page indices. Headless Edge rendered PDF pages blank, so I could not use it for the AWS figures. Instead I decoded the embedded raster images directly: Fig 10 (p. 36), Fig 12 (p. 44), Fig 13 (p. 46) and Fig 19 (p. 52). I viewed them, along with Edge renders of both Google SVGs at 2.2x and 2.5x zoom. The Google HTML was reduced to text. All scratch files are in `C:\Users\danzi\AppData\Local\Temp\claude\s\294023074531\scratchpad\review\`. I modified nothing in the repository.

---

## A1: AWS Fig 12/13/19, Table 1, pp. 23, 31, 44-48, 52-53

**A1-R1: link `internet -> Network-Prod-Account`.** Category 1/2. Severity: **wrong**.
- Fig 13 (p. 46) puts the entry point inside the PCI account. The IGW-id, the Inspect-subnet GWLB-ENI and the "Internet Gateway Ingress Route Table" (PCI-Public subnet -> GWLB-ENI) are all drawn inside **PCI-Workload-Prod-Account** / PCI-Workload-Prod-VPC.
- Step 1 (p. 46): "the uninspected ingress network packet ... is routed to a Gateway Load Balancer endpoint (GWLB-ENI) for inspection using the Internet Gateway Route (IGW-id) route table".
- Step 2 (p. 46): "AWS PrivateLink enables the private delivery of the network packet to the Gateway Load Balancer (GWLB-id) in the Inspect subnet of Network-Prod-Account".
- The egress text agrees on where the endpoint sits. p. 52 item 8: "Gateway Load Balancer (GWLB) endpoint in the Inspect subnet of the PCI-Workload-Prod-VPC account ... forward ... to the internet gateway".
- So the internet reaches the PCI account directly, and Network-Prod-Account is reached from the PCI account's GWLB endpoint over PrivateLink. No internet-to-Network-Prod hop is shown or stated.
- The quotes in the link's citation are accurate, but they support a different topology from the one encoded.

**A1-R2: missing link `internet -> PCI-Workload-Prod-Account` (IGW).** Category 3. Severity: **missing**.
- Source: Fig 13 step 1 and the IGW ingress route table (p. 46).
- Segmentation evidence for this direction is in Table 1 (p. 47): "Allow traffic from known sources | [Known IPs/applications] | [PCI Workloads] | Allow | The traffic could be from external or internal known service or request sources which are allowlisted".
- p. 48 adds Deny rows: "Block malicious IPs" (Any, Deny), "Block unapproved applications" and "Block specific regional traffic".
- This direction is therefore **restricted**, not missing.

**A1-R3: link `Network-Prod-Account <-> PCI-Workload-Prod-Account`, value `from{PCI-Workload-Prod-Account: missing}`.** Category 2/3. Severity: **wrong**.
- The PCI-to-Network direction is stated twice inside the in-scope pages:
  - Fig 13 step 2 (p. 46) is itself PCI-account GWLB endpoint -> PrivateLink -> Network-Prod GWLB-id.
  - Table 1 (p. 47), first row ("Allow traffic only from known CDE systems, connected to, and security impacting systems"), has a sub-row with Source "PCI-Workload-Prod-Account: VPC (10.0.0.0/16)", Destination "Network-Prod-Account: PCI-Network-Prod-VPC (192.168.0.0/16)", Action Allow, Note "Service requests, upon inspection by firewall rules and traffic policies that enforce PCI compliance and segmentation, shall be allowed."
- So the value should be **restricted**.
- The annotation "egress journey Fig 15 is not in the fact list" is beside the point: the reverse direction is stated in Fig 13 and Table 1.
- The `from{Network-Prod-Account: restricted}` value is supported by Table 1's second sub-row (Network-Prod VPC -> PCI VPC, Allow) and p. 48 item 6. That part is OK.

**A1-R4: relay `Network-Prod-Account: usable` on the Network-Prod–PCI link.** Category 1/5. Severity: **unsupported** as cited.
- The `stated` field says Network-Prod forwards traffic "from internet, Fig 13; from Shared-Services-Prod-Account, Fig 19" to PCI.
- **Internet traffic:** per A1-R1, internet traffic reaches Network-Prod only from the PCI account's own GWLB endpoint. Network-Prod then returns it to that same account. p. 48 item 6: "the inspected network packet is sent from Network-Prod-Account to the GWLB endpoint in PCI-Workload-Prod-Account."
- **Shared-Services traffic:** the Fig 19 text says the inspected packet goes back to Shared-Services, not on to PCI.
  - p. 54 item 6: "The GWLB endpoint in the Inspect subnet of Shared-Services-Prod-Account receives the previously inspected network packet."
  - p. 54 item 7: "...forward the network packet to the TGW endpoint (TGW-ENI) in the PCI-TGW subnet. The TGW route table forwards the network packet to the PCI-TGW subnet of the PCI-Prod-Workload-VPC in PCI-Workload-Prod-Account."
  - The figure (p. 52) agrees: green steps 5 -> 6 -> 7 run Network-Prod -> Shared-Services GWLB-ENI -> Shared-TGW-ENI -> TGW-id -> PCI-TGW subnet.
- The cited "Fig 19, p. 53 item 4" is about firewall rules ("These rules restrict traffic between PCI and non-PCI environments..."). It says nothing about forwarding to PCI.
- Partial counter-evidence: the Fig 19 image includes "Pre-Inspection Transit Gateway Route Table: 0.0.0.0 -> PCI-Network-Prod-Account VPC-Attachment" and "Post-Inspection ... 10.0.0.0/16 -> PCI-Prod-Workload-VPC Attachment". These hint at a TGW-attached inspection VPC that could forward to PCI. The numbered journey does not describe that path.
- Net: the forwarding claim is ambiguous at best and is not supported by the passage cited.

**A1-R5: link `Shared-Services-Prod-Account -> Network-Prod-Account`, `stated` "via Transit Gateway".** Category 2/5. Severity: **wrong**.
- p. 53 item 2: "The GWLB endpoint routes the network packet through AWS PrivateLink to the GWLB instance that resides in Network-Prod-Account for inspection."
- The hop is PrivateLink, as the figure also shows (red 1 -> 2 via "AWS PrivateLink Endpoint Service"). The TGW is used for the later Shared-Services -> PCI hop.

**A1-R6: same link, values `from{Shared-Services: missing, Network-Prod: missing}`.** Category 2. Severity: **wrong**.
- Table 3 (east-west, starting p. 53 and continuing p. 54) lists "Shared-Services-Prod-Account: Shared-Services-VPC (10.1.0.0/16)" <-> "Network-Prod-Account: PCI-Network-Prod-VPC (192.168.0.0/16)" as **Allow in both directions** (p. 54 sub-rows).
- p. 53 item 4: "These rules restrict traffic between PCI and non-PCI environments, permitting only necessary traffic while explicitly denying all other traffic."
- The Network -> Shared-Services direction (inspected packets returned, step 5) is shown in the figure and stated on p. 54.
- Both directions should be **restricted**.
- Table 3 begins on p. 53 but its Shared-Services rows run onto p. 54, one page outside the listed range. I treated them as part of the Fig 19 material in scope.

**A1-R7: missing link `Shared-Services-Prod-Account -> PCI-Workload-Prod-Account` (Transit Gateway).** Category 3. Severity: **missing**.
- p. 54 item 7 (quoted in A1-R4); Fig 19 green step 7 (TGW-id -> PCI TWG-ENI).
- Table 3 (p. 53) gives direct sub-rows "PCI-Workload-Prod-Account: VPC (10.0.0.0/16) -> Shared-Services-Prod-Account: Shared-Services-VPC (10.1.0.0/16) Allow" and "Shared-Services ... -> PCI-Workload-Prod-Account Allow".
- So the link is **restricted in both directions**.
- This is the actual delivery hop of the east-west journey, and the graph lacks it. In the graph, the only Shared-Services-to-PCI path runs through the unsupported Network-Prod relay (A1-R4).

**A1-R8: missing TGW attachments.** Category 3. Severity: **missing** (minor).
- Fig 13 and Fig 19 both draw TGW-id with two-headed arrows to PCI-Workload-Prod, Shared-Services-Prod and Network-Prod.
- Only some of these appear as links, and none is identified as TGW connectivity. This includes the PCI–Network-Prod path via TGW, which the Pre-Inspection route table (0.0.0.0 -> Network-Prod attachment) shows.

**A1-R9: missing `PCI-Workload-Prod-Account -> internet` and `Shared-Services-Prod-Account <-> internet`.** Category 3. Severity: **missing** (minor).
- Fig 13 (p. 46) includes "Inspect Subnet Route Table 0.0.0.0 -> IGW-id" and "PCI App Subnet ... 0.0.0.0 -> NAT AZ-x".
- Fig 19 (p. 52) draws an IGW-id on Shared-Services-Prod-Account.
- The egress journey (Fig 15, p. 49) is outside the listed range, but these route tables and gateways appear in the in-scope figures.

**A1-R10: link `Non-PCI-Workload-Prod-Account -> PCI-Workload-Prod-Account`, `from{PCI-Workload-Prod-Account: missing}`, and its citation.** Category 2/5. Severity: **wrong** plus **citation**.
- The "Deny non-PCI workload traffic accessing PCI-Production-Workload traffic" row has **two** sub-rows:
  - p. 47: Source "PCI-Workload-Prod-Account: VPC (10.0.0.0/16)", Destination "Non-PCI-Workload-Prod-Account: VPC (xx.xx.xx.xx/xx)", **Deny**, Note "Blocks non-PCI traffic to PCI workloads."
  - p. 48 (continuation): Source Non-PCI VPC -> Destination PCI VPC, **Deny**.
- Table 3 (p. 54) repeats the same pair.
- So the PCI -> Non-PCI direction is also denied and should not be "missing".
- The graph's citation joins the Non-PCI -> PCI source/destination with the note text. In the extracted layout, that note sits on the PCI -> Non-PCI sub-row on p. 47.
- `validated`: these are example rules ("This is not a comprehensive list of firewall rules. The information is for guidance purposes only.", p. 47). Nothing says the rules were tested. The builder already flagged this (G-VAL), so I treat it as an OK note.

**A1-R11: links `PCI-Workload-Prod-Account -> Log-Archive-Prod-Account` and `Network-Prod-Account -> Log-Archive-Prod-Account`.** Category 4. Severity: **untraceable** (reasonable encoding).
- p. 45 item 4 names no source accounts: "VPC Flow Logs sends logs to an S3 bucket as network packets traverse VPCs, while AWS WAF and AWS Network Firewall record security enforcement actions on network packets in an S3 bucket."
- The account pairs are inferred. Fig 12 puts Network Firewall in Network-Prod, WAF in Security-Tooling, and the Log Data S3 bucket in Log-Archive; p. 48 attaches WAF to the ALB in the PCI account.
- By the same inference, a Shared-Services -> Log-Archive link (Shared-Services VPC traffic in Fig 19) is missing.
- The initiator direction (the producing account pushes to S3) is a reasonable reading of "sends logs to".

**A1-R12: missing security relationship `Management-Account` -> CDE.** Category 3. Severity: **missing**.
- p. 23: "You should consider the management account in-scope for PCI DSS because it impacts the security of your organization and your CDE."
- Fig 12 shades the Management OU green ("PCI DSS Partial In-Scope Resources").
- The graph's node note says this is NOT EXPRESSIBLE. Even so, this is a stated security-impacting fact with no edge.

**A1-R13: possible missing `secures` pair `Log-Archive-Prod-Account -> PCI-Workload-Prod-Account`.** Category 3. Severity: **missing** (judgment).
- p. 45 item 4: "The log archive account is exclusively designated to store immutable log data for security, operations, audit, and compliance."
- Fig 12 shades it green (partial in-scope).
- The text does not use the phrase "security services", so this is weaker than A1-R12.

**A1-R14: `secures` pair `[Security-Tooling-Prod-Account, PCI-Workload-Prod-Account]`.** Severity: **OK note**.
- Supported by p. 45 item 5: "Security services and tools in the security tooling account enhance PCI environment security."
- The `stated` list (Security Hub, GuardDuty, Inspector, Firewall Manager, WAF) leaves out Macie and IAM Access Analyzer, which item 5 also names, and AppConfig, which appears in Fig 12's Security-Tooling box.
- GuardDuty and Inspector are named in item 5, but Fig 12 draws them in the "Common AWS services in each PCI in-scope and supporting accounts" box, not inside Security-Tooling.

**A1-R15: `secures` pair `[Shared-Services-Prod-Account, PCI-Workload-Prod-Account]`.** Severity: **OK note**.
- The quote from p. 45 item 6 is accurate.
- "IAM Identity Center" comes from Fig 12, not the text, which says "AWS manages identity and access permissions".

**A1-R16: `PCI-Workload-Prod-Account` `stores_pan: false`.** Category 4. Severity: **untraceable** (arguably contradicted).
- p. 23 lists among the resource types hosted in PCI application accounts: "Resources that store account data at rest".
- The seed sets `processes_pan` only.

**A1-R17: test and other accounts ("No connectivity ... p. 31 'Out-of-scope OUs' (no edge)").** Category 4/5. Severity: **citation** / reasonable encoding.
- p. 31 is a generic recommendation that names none of these accounts: "Use separate AWS accounts to provision resources that don't require connectivity to or don't provide services for CDE systems".
- Better support is Fig 12's legend, which shades Workload-Test-OU, Security-Test-OU, Infrastructure Test OU and Other Out-Of-Scope as "PCI DSS Out-of-Scope Resources".

**A1-R18: zones, one per account.** Category 4. Severity: **OK note**.
- Every VPC in Fig 13 and Fig 19 is labeled "(Shared)", for example "PCI-Workload-Prod-VPC (Shared)" and "Shared-Services-VPC (Shared)".
- Fig 12 shows "Shared Amazon VPC" in Network-Prod-Account.
- One zone per account is a reasonable encoding, but the source hints at VPC sharing across accounts, which the graph does not represent.

**A1-R19: `internet` node citation.** Severity: **OK**. The p. 45 quote is accurate.

---

## A2: AWS p. 32, VPC peering

**A2-R1: links `cde-account <-> connected-account` and `connected-account <-> out-of-scope-account`, relay `connected-account: none` on both.** Severity: **OK**.
- p. 32: "You can enable connections between your Amazon EC2 instances in out-of-scope AWS accounts with a connected to AWS account without impacting your overall PCI DSS scope. Because Amazon VPC peering connections are non-transitive, the peering connection between CDE accounts and connected to system accounts does not extend connectivity and scope into those out-of-scope accounts as long as there is no explicit peering connection between CDE accounts and out-of-scope accounts."
- Both relay = none entries are a fair encoding of "non-transitive / does not extend connectivity".
- The absence of a CDE–out-of-scope link matches the stated condition.

**A2-R2: connected-account <-> out-of-scope-account described as "VPC peering".** Category 4. Severity: **OK note**.
- The text says only "enable connections". Peering is implied by context but not stated for this pair.

**A2-R3: initiators (`a` fields) and `segmentation: missing`.** Category 4. Severity: **OK note**.
- No initiator is stated for either pair, and both `from` values are missing, which is consistent.
- p. 32 discusses chaining security groups "Between peered Amazon VPCs" only in general terms. "Missing" is correct.

**A2-R4: context outside p. 32.** Severity: **OK note**.
- Fig 9 (p. 33) shows a different case: direct "VPC Peering" between AWS Account 1 ("Out of scope systems SG") and AWS Account 2 ("In-scope systems SG").
- It is not in A2's scope. It should not be confused with this graph.

**A2-R5: single-node encoding.** Severity: **OK note**. The source speaks of "CDE accounts", "connected to system accounts" and "out-of-scope accounts" in the plural. Collapsing each to one node is a reasonable encoding.

---

## A3: AWS pp. 35-36, Fig 10, API Gateway

**A3-R1: node `cde-vpc-resources` source "Fig 10, p. 36 (CDE VPC ...)".** Category 5. Severity: **citation** (minor).
- In Fig 10 the red box is labeled only "VPC" and contains Elastic Load Balancing, Amazon EC2 Endpoints, AWS Elastic Beanstalk and AWS Lambda. The figure never labels it CDE.
- The CDE identification comes from the p. 35 text ("CDE resources and services"). It is a reasonable reading, but the figure itself does not say "CDE VPC".

**A3-R2: single node `non-cde-resource-via-api-gateway`.** Category 3. Severity: **missing**.
- Fig 10 shows distinct entities on the non-CDE side, none of them modeled:
  - **Internet**, connected to Amazon API Gateway;
  - **Corporate data center** with "Custom application 1" and "Custom application 2", each connected to the Internet;
  - **"Other supported AWS services"**, connected to API Gateway.
- The text also names "web or mobile applications" and "other supported AWS services" (p. 35).

**A3-R3: link `cde-vpc-resources -> api-gateway`, with `a` = CDE as initiator.** Category 2/3. Severity: **missing** (direction).
- The text supports CDE-initiated connections terminating at the API (p. 35).
- The same paragraph also describes the opposite use: "API Gateway can act as a 'front door' to applications for accessing data, business logic, or functionality from backend services. This could include workloads running on Amazon EC2, code running on AWS Lambda...". That is inbound to the VPC backends through API Gateway.
- Every arrow in Fig 10 is double-headed: API Gateway <-> ELB, API Gateway <-> Internet, API Gateway <-> Other services.
- The graph's `from` values are both "missing", so nothing is wrongly asserted. But the "front door" ingress direction is stated and not captured in the `stated` field.

**A3-R4: no relay entry for `api-gateway`.** Category 3. Severity: **missing**.
- p. 35: "the connections from CDE systems and services are terminated by your custom API instance, and a new connection is established from your API instance to the non-CDE destination system or services."
- This is an explicit fact about whether, and how, API Gateway passes traffic from one side on to the other: it brokers through a new connection rather than passing traffic through.
- It needs an explicit relay value on both links. Whether that value is "usable" (application-level brokering) or "none" (connection termination) is the encoder's choice. Leaving it out drops a stated fact.

**A3-R5: `segmentation: missing` on both links.** Category 2/4. Severity: **wrong** / judgment.
- p. 35: "You can use API Gateway as the CDE boundary interface"; "Because this is a PCI DSS validated service, you do not need to maintain and validate the service itself and its ability to act as a segmentation boundary for PCI DSS compliance."
- The source states that API Gateway is a segmentation boundary, which is more than "no evidence either way".
- `restricted` is the closest value. Which hop carries it is an encoding choice.

**A3-R6: `non-cde-resource-via-api-gateway` with both PAN flags false and no `secures` pair.** Category 4. Severity: **OK note**.
- The source states this as a condition, not a fact: "as long as the resource does not handle account data or provide security services to CDE systems".
- The same page warns that "applications validate incoming data, including monitoring for unexpected account data from a CDE".

**A3-R7: `api-gateway` node.** Severity: **OK note**.
- p. 35: "Only the API Gateway instance is in-scope as a connected system."
- The flags are consistent. The IAM and CloudTrail responsibilities on p. 35 are not edges.

---

## G1: Google Figure 3 and surrounding text

**G1-R1: all 13 links (direction, permission, data).** Severity: **OK**.
- I checked each one against the Figure 3 render and the list under it ("Read-only / Write-only / Read and write").
- Figure arrows, in direction and colour:
  - User -> Main web application, blue, "Session ID";
  - User -> Payment processing application, yellow, "Cart ID / Cart authentication key";
  - Main -> Cart database, Session store and App main database, each "R & W" blue;
  - Main -> Logging, "W" blue;
  - Payment -> Cart database "R" (labeled "Cart ID"), App main database "W", Logging "W", DNS "R" and NTP "R", all grey;
  - Payment -> Card tokenization service "R & W", yellow;
  - Payment -> Credit card processor "R & W", yellow.
- All 13 are present, with matching permission and initiator.

**G1-R2: reverse directions `validated` and forward directions `restricted`.** Category 4. Severity: **OK note**.
- Reverse directions are stated: "Any path or request direction that isn't explicitly described is blocked by segmentation" and "the only ingress path to the checkout application is from the user".
- Nothing says these controls were tested, so `validated` means "stated blocked", not "tested".
- `restricted` for permitted directions is a reasonable encoding: "a connection can be initiated between two entities only in the directions described".

**G1-R3: grey arrows carry no data class.** Category 4. Severity: **OK note**.
- In the figure, the payment application's arrows to the Cart DB, App main DB, Logging, DNS and NTP are grey, not the blue "No CHD or SAD" colour.
- The graph gives no data class for checkout -> logging, dns or ntp. That is consistent.
- `checkout-app -> cart-db` data "cart ID" follows the list text ("reads a cart ID from an out-of-scope cart database"). The data-flow text says more precisely: "the CartID is used to read the cart contents from the cart database."

**G1-R4: missing reverse-direction flows for read-and-write CHD links.** Category 3. Severity: **missing**.
- "An in-scope payment processing application reads and writes data to an in-scope card tokenization service and to a credit card processor on the public web. This data includes CHD and SAD."
- "The user reads and writes to an in-scope payment processing application. This request metadata ... contain[s] CHD and SAD."
- "If payment profiles are used, the cardholder data is stored in the tokenization service."
- Only the initiator -> target flows are present. Missing:
  - `tokenization-service -> checkout-app` (PAN);
  - `card-processor -> checkout-app` (PAN; the read half);
  - `checkout-app -> user` (the user's read).

**G1-R5: `tokenization-service` `stores_pan: false`.** Category 4. Severity: **untraceable** (conditionally contradicted).
- "If payment profiles are used, the cardholder data is stored in the tokenization service."

**G1-R6: `user` and `card-processor` with `processes_pan: false`.** Category 4. Severity: **untraceable**.
- Both nodes are endpoints of PAN flows in this same graph (`user -> checkout-app`, `checkout-app -> card-processor`).
- The source says the processor receives CHD/SAD and that "All cardholder data is sent from the user directly to the checkout application."
- The false flags are an encoding choice for external parties and are not stated.

**G1-R7: no link `main-web-app -> checkout-app`.** Severity: **OK note** (ambiguity).
- "The main application forwards the user to the checkout application and uses an HTTP POST to transmit the CartID and a validator called the CartAuthKey. The CartAuthKey is a hash of the CartID and a pre-shared secret known only to the main and checkout applications."
- That could be read as the main application talking to checkout. But the figure has no such arrow, and the text says "the only ingress path to the checkout application is from the user", so the POST travels through the user's browser.
- The main application holding a shared secret could arguably affect CDE security. The source explicitly says otherwise: "no out-of-scope service or application provides any configuration or security data to the payment processing application." The graph's `no_secures_source` quotes this accurately.

**G1-R8: one `logging` node.** Severity: **OK note**. The text says "Cloud Logging" for checkout and "a logging service" for the main application. The figure has a single "Logging" box, so merging them is supported.

**G1-R9: citations.** Severity: **OK**. All quotes match the HTML text verbatim. The caption is "Figure 3. In-scope applications that are capable of calling out-of-scope services and applications."; the graph description truncates it harmlessly.

---

## G2: Google Figure 7 and surrounding text

**G2-R1: all 10 links match the arrows in Figure 7.** Severity: **OK**.
- Settlement service -> Pub/Sub (blue);
- Pub/Sub -> Dataflow (blue) and Dataflow -> Pub/Sub (grey);
- Pub/Sub -> Fulfillment (grey);
- Cloud DLP <-> Dataflow (blue, double-headed);
- Fulfillment -> Inventory DB (grey);
- Dataflow -> Inventory DB (grey);
- Dataflow -> Transaction DB (blue);
- Transaction DB -> BI and reporting (grey);
- Inventory DB -> Ecommerce webapp (grey);
- Ecommerce webapp <-> Ecommerce DB (grey, double-headed).

No figure arrow is missing and no link lacks an arrow.

**G2-R2: missing TOKEN flows.** Category 3. Severity: **missing**.
- The legend reads "Tokenized data" for blue arrows. Only `cde-project -> pubsub` is recorded as a flow. Missing:
  - `pubsub -> dataflow` (blue);
  - `dataflow -> transaction-db` (blue). The text also states it: "Tokenized data is processed by Dataflow and stored in the Spanner transaction database."
  - `dataflow <-> cloud-dlp` (blue).

**G2-R3: possible missing `secures` pair `cloud-dlp -> dataflow` (or the transaction processing project).** Category 3. Severity: **missing** (judgment).
- "Before the tokenized data is published to other subscribers, Sensitive Data Protection verifies that it doesn't contain CHD."
- The text around Figure 6 calls it "another layer of defense against unintended leakage of PANs or other cardholder data."
- The text does not literally say it provides "security services" to the CDE, so this is weaker than a stated fact.

**G2-R4: `cde-project` `stores_pan: false`.** Category 4. Severity: **untraceable** (arguably contradicted).
- Figure 7 shows "HashiCorp Vault / Token data store" inside the CDE project, fed by a red "CHD and PAN data" arrow from the Tokenizer service.
- The text around Figure 6 says "The tokenization service encrypts the PAN, generates a token, and then stores them both in a secure token vault."

**G2-R5: CDE internals collapsed into one node.** Severity: **OK note**. Tokenizer -> Vault (red) and Vault -> Settlement (blue) are internal to the one `cde-project` node, which is reasonable.

**G2-R6: link `cde-project -> pubsub`, data "tokenized data, no CHD".** Category 4. Severity: **OK note**. "Tokenized data" is stated (legend and text). "No CHD" is an inference: the text has DLP checking for CHD only before the data is published onward, which implies CHD is possible upstream.

**G2-R7: initiators on `pubsub -> fulfillment-service`, `pubsub <-> dataflow` and `cde-project -> pubsub`.** Category 4. Severity: **OK note**.
- The figure arrows show data direction, not which side opens the connection. With Pub/Sub, subscribers usually pull.
- The graph flags initiator uncertainty only on `transaction-db -> looker` and `inventory-db -> ecommerce-webapp`. The same uncertainty applies to the Pub/Sub links.
- No `from` values are asserted, so nothing is wrong.

**G2-R8: one zone per system; project boxes not used as zones.** Category 4. Severity: **OK note**.
- Reasonable. The text gives scope by project: "the transaction processing project is a connected-to system, and it's in-scope for PCI. It isn't security-impacting"; "The webapp project is out-of-scope, because it doesn't connect to the CDE, and only interacts with sanitized data."
- The graph's topology agrees: the webapp reaches the CDE only through the transaction project.

**G2-R9: citations.** Severity: **OK**. The quotes match the HTML, and the `cloud-dlp` placement ("Shared services project") matches the figure.

---

## What I could not verify, and why

- **Cell layout of AWS Tables 1–3 (pp. 47–48, 50–51, 53–54).** These tables are PDF text, not images, and Edge could not render PDF pages. My reading of which Source/Destination/Note belong to which sub-row comes from pypdf extraction order. It is consistent across Tables 1, 2 and 3, but I did not check it visually. A1-R3, A1-R6, A1-R7 and A1-R10 depend on it.
- **Fine detail in the AWS figures.** I viewed Figs 10, 12, 13 and 19 as decoded embedded rasters at native resolution. Small labels such as step-number badges, and arrowheads where lines overlap in Fig 19 (around steps 2, 5 and 8 near the PCI GWLB-ENI), are read with moderate confidence.
- **Arrow colours in the Google figures.** The blue, grey and yellow/red colours in Figures 3 and 7 were judged by eye from renders at 2.2x and 2.5x.
- **Figure 20 (p. 55) and Figure 15 (p. 49).** Not decoded. They are outside the listed scope, but parts of the Fig 19 journey (steps 6–8 on pp. 54–55) depend on the TGW route table in Figure 20.
- **Whether any firewall or segmentation control was tested.** Neither source says so. Every `validated` value in A1 and G1 rests on "denied" or "blocked" wording, not on evidence of testing.
