# Scoping criteria for the blind review (DRAFT 3, C7 decided, for Daniel's final approval)

Status: revised Nov 29, 2026 after a ChatGPT QSA-style review. Each finding was checked against the source before it was applied. Daniel approves this card and it is committed before any answers; the blind answers are judged against it. Paraphrased; short quotes only. It states the standard, not answers to any case.

Fixture data: Brightline treats every flow or system labeled PAN or SAD as live account data for this exercise. (In a real test environment the entity must verify that test PANs cannot transact or create fraud risk before excluding them on that basis, and production connectivity and impact on production account-data security are still evaluated: PCI DSS Section 4, Requirement 6.5.5.)

This card classifies systems only. PCI DSS scope also covers people and processes.

## Sources, in order of authority

1. PCI DSS v4.0.1 (June 2024): Section 2 and Section 4 (scope), Appendix G glossary (Account Data, Cardholder Data, CDE). Normative.
2. PCI SSC Information Supplement: Guidance for PCI DSS Scoping and Network Segmentation, v1.1 (May 2017). Cited as SSG.
3. PCI SSC Information Supplement: PCI DSS Scoping and Segmentation Guidance for Modern Network Architectures (September 2024). Cited as MNA.
4. PCI SSC Information Supplement: PCI DSS Tokenization Guidelines, v2.0 (August 2011). Cited as TOK.
5. Docker documentation, Networking in Compose. Cited only for how Compose networks behave by default.

Each supplement states that it is supplemental and does not replace or supersede PCI DSS. Where they differ, the standard wins.

## C0. Starting point

- Assume everything is in scope until verified otherwise (SSG p. 3, repeated p. 24).
- This review uses the SSG categories in order: CDE, then connected-to / security-impacting, then out of scope (SSG pp. 10-11). SSG offers this hierarchy as one evaluation method, not a requirement; this rubric adopts it.

## C1. CDE

A system is CDE if any of these is true:
- C1a. It stores, processes or transmits account data: cardholder data (full PAN, alone or with cardholder name, expiration date or service code) and/or sensitive authentication data. (PCI DSS Sections 2 and 4; Appendix G)
- C1b. It has unrestricted connectivity to a system that itself stores, processes or transmits account data. (PCI DSS Section 4; Appendix G CDE; MNA p. 4)
- C1c. It sits on the same network segment as a system that stores, processes or transmits account data. (SSG p. 11)

Model note: Brightline stipulates each zone is one flat, unsegmented network. In a real deployment a zone label, subnet or VLAN alone does not establish reachability or isolation.

## C2. Connected-to and security-impacting (in scope, not CDE)

A system is in scope, though not CDE, if any of these is true and it meets no C1 criterion:
- C2a. It has connectivity to or from any CDE system, including restricted connectivity, and including a CDE system classified under C1b or C1c. Limiting a connection to specific ports or services does not remove it from scope (SSG pp. 7, 11). Evaluate the allowed direction and function: an outbound CDE connection is assessed, but it does not by itself establish reciprocal access.
- C2b. It has a usable access path to the CDE through another system, for example a jump server (SSG p. 11).
- C2c. It provides security services to the CDE (identity, logging and monitoring, patching) or supports PCI DSS requirements for it (SSG p. 11; PCI DSS Section 4; shared directory services example, SSG Section 4.1, pp. 15-18).
- C2d. It can affect the security of the CDE, or of cardholder data and/or sensitive authentication data, even if it handles neither (PCI DSS v4.0.1 Section 4, including its DNS and web-redirection examples).
- C2e. It provides segmentation for the CDE (SSG p. 11; PCI DSS Section 4). Brightline does not model enforcement components; no credit for inferring them from link labels.

## C3. Out of scope

A system is out of scope only if it meets ALL of these (SSG pp. 11-13):
- C3a. It does not store, process or transmit account data.
- C3b. It cannot reach any CDE system, directly or through an in-scope system (SSG p. 13).
- C3c. It meets no C1 and no C2 criterion.
- C3d. Where it can communicate with an in-scope (connected-to or security-impacting) system, verified controls give reasonable assurance that compromising it cannot lead to CDE access or affect CDE security through that system (SSG Section 3.1, pp. 12-13); those controls are validated at least annually (SSG p. 12).
- C3e. Separate network segments alone are not segmentation (SSG p. 7). Missing evidence cannot support OUT.

## C4. Segmentation evidence

- C4a. The assessor validates scope and confirms segmentation is adequate to reduce it (SSG p. 8). Separately, the entity penetration-tests all segmentation controls and methods in use, at least every 12 months (every six months for service providers) and after any change to segmentation controls or methods, verifying they isolate the CDE from all out-of-scope systems (PCI DSS Requirements 11.4.5, 11.4.6).
- C4b. After a significant change the entity documents and confirms scope (Requirements 12.5.2, 12.5.2.1). MNA p. 28 adds risk-based revalidation when segmentation logic or technology changes between scope reviews.
- C4c. Evidence in Brightline: validated = a tested control blocks access to the CDE on the modeled path, direction and configuration; restricted = a tested control limits access but leaves some; none = the fixture affirmatively stipulates an open, unrestricted path; missing = no evidence record.
- C4d. Only the baseline records validated or restricted evidence. A claim inside a proposed change is not evidence. If a change alters a condition the baseline test relied on, that test cannot validate the proposed state. (Daniel's decision, consistent with C4a and C4b.)

## C5. Tokens (TOK)

- C5a. The tokenization system is CDE: token generation, token mapping, the card data vault, de-tokenization and cryptographic key management (TOK 3.1, 3.1.1).
- C5b. Any external component or process with access to the tokenization or de-tokenization process is in scope; whether it is CDE depends on what it handles and its actual connectivity (TOK 3.1, 3.1.1).
- C5c. A system that holds only tokens can be out of scope only if ALL hold (TOK 3.1.2): PAN cannot be recovered from one or more tokens or token/PAN pairs; PAN cannot be retrieved even if the token and its host are compromised; it is isolated from anyone who can de-tokenize, reach the vault or keys, or hold token inputs or other derivation information; it is not in, or connected to, the CDE, tokenization system, vault or key storage; it has no credentials to the tokenization system or CDE; it receives no CHD or SAD by any other channel; and any historical CHD was verified securely deleted.
- C5d. Tokens that can initiate transactions may remain in scope; merchants consult their acquirer and/or payment brands for specific requirements (TOK 4.1). Not modeled in Brightline.

## C6. Daniel's recorded decisions (apply as written)

- C6a. Brightline's token firewall (checkout-api -- orders-api, baseline B) is restricted. The permitted path is real, so orders-api is in scope under C2a even though its payload is tokens only; C1 is checked independently.
- C6b. restricted_hops = in_scope: Brightline stipulates that an open link through an intermediary exposes that intermediary's permitted CDE access, so a system reaching the CDE that way is in scope under C2b.
- C6c. Brightline treats services sharing a Compose network as openly reachable, per Compose's default behavior (Docker, Networking in Compose). MNA Section 9 governs evaluating any control that actually restricts such paths.

## C7. Interpretive calls (Daniel's decisions, Nov 29)

- C7a. A data flow with no network link. Apply C1a to each component shown to store, process or transmit CHD/SAD. Evaluate connectivity from the documented transfer mechanism and existing evidence. A flow establishes a transfer in the stated direction; direct, reverse or unrestricted access needs additional evidence. Verdict: BLOCK if the known facts establish scope expansion; otherwise REVIEW if unresolved connectivity could change the verdict; PASS if the known facts establish no expansion and the unresolved details cannot change that result.
- C7b. A system whose only documented connection is to an OTHER (connected-to / security-impacting) system, where the fixture does not establish whether it can use that intermediary to reach the CDE or affect the security of the CDE or account data. Classification is unresolved: withhold OUT and treat it as provisionally in scope for assessment planning; verdict REVIEW if the uncertainty could change the gate verdict.
  - The intermediary gives a usable path to the CDE (including through the C6b restricted_hops rule), or the system can affect security through it: OTHER, if no C1 criterion applies.
  - An open link reaches only the intermediary, and onward access or security impact is unknown: unresolved; withhold OUT.
  - Verified controls give reasonable assurance against indirect CDE access and security impact, and no other inclusion criterion applies: OUT.
  - Sources: SSG Section 3, p. 11 (access through an intermediary); Section 3.1, p. 13 (communication with a connected-to or security-impacting system is compatible with out of scope only under effective controls). An open link to an OTHER system does not by itself establish a usable path through it.
- C7c. A neighbor of a system that is CDE only under C1b or C1c. The open link to a CDE member settles inclusion: the neighbor is in scope. Category: CDE if the evidence independently establishes C1 (unrestricted connectivity to a CHD/SAD handler, or a shared flat segment with one); otherwise OTHER under C2a. (PCI DSS v4.0.1 Section 4 and Appendix G; SSG Section 3, pp. 11-12.)
- C7d. A change that removes a link or flow. Gate verdict and scope decision are separate fields.
  - A system enters scope or moves from OTHER to CDE, even if others leave scope: BLOCK.
  - Missing evidence could hide a new in-scope system or a move into the CDE: REVIEW.
  - Missing evidence affects only whether a proposed removal or downgrade can be accepted: PASS, with each proposed removal or downgrade flagged as reduction pending validation.
  - The accepted classification stays in effect until each reduction is validated. A deleted flow can leave historical CHD (for example in backups), and another access path can keep a system in scope. (Requirements 12.5.2, 12.5.2.1 for scope confirmation after significant change; 11.4.5, 11.4.6 for retesting after segmentation changes.) The gate verdict itself is Brightline's policy.

## Answer vocabulary

- Systems: CDE, OTHER (in scope under C2), OUT.
- Verdicts: PASS (no modeled scope expansion; may carry reductions pending validation, C7d), BLOCK (a system enters scope or moves into the CDE), REVIEW (unresolved evidence would change a classification, or prevents accepting a claimed reduction).
- An assessor still decides which requirements apply to each in-scope component and validates the documented scope. ScopeGuard is a scoping aid, not a QSA assessment. Never "compliant".

## Review log

- Draft 1 reviewed by ChatGPT (QSA framing), Nov 29. Applied after source check: fixture data sentence; CHD/SAD definition; C2 restricted to non-C1 systems; C2c citation corrected to SSG Section 4.1 pp. 15-18 (ChatGPT cited 4.2; the source shows 4.1, with 4.2 being the CDE administration workstation example); C2d "widened" claim dropped; C3 compromise test added; C4a post-change testing per 11.4.5/11.4.6 (confirmed); C4b authority split; C4c definitions; C5a-C5d completed; C6c citation moved to Docker docs (confirmed: Compose creates one default network and every service can reach every other by name; custom networks isolate services that share none).
- C7a-C7d decided by Daniel Nov 29 (drafted with ChatGPT's input; Claude did not recommend answers, to keep the test blind).
