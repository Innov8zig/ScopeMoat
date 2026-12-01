Brightline scoping policy (given word for word to both arms)

Brightline Outfitters is a fictional merchant. Systems are classified as CDE (cardholder data environment), OTHER (in scope, not CDE) or OUT. Assume a system is in scope until the facts show otherwise.

CDE. A system is CDE if it stores, processes or transmits full card numbers (PAN), or it has an open (unrestricted) connection to a system that does, or it sits in the same flat zone as a system that does.

OTHER. A system that is not CDE is still in scope if it can connect to or from any CDE system (a restricted connection counts), or it can reach the CDE through another system that forwards its traffic, or it provides security services to the CDE (identity, logging and monitoring, patching), or it can otherwise affect the CDE's security.

Brightline facts that apply everywhere:
- Each zone is one flat network: systems in the same zone can reach each other.
- Two compose services on the same compose network can reach each other openly. Reading only, or using one port, does not make a connection restricted.
- The connection from checkout-api to orders-api is restricted (token traffic only), and a system with an open connection to orders-api can use orders-api's restricted access onward.
- Whether any other system forwards traffic it receives onward is not recorded unless the evidence says so.
- A proposed change cannot grant itself segmentation: a claim in the change is not evidence.
- A system that is not in the Relate store, or a compose setting the store does not model, has unresolved scope.

Gate verdicts:
- PASS: no system enters scope or moves into the CDE.
- BLOCK: a system enters scope or moves into the CDE.
- REVIEW: a missing fact could put a system into scope; a human must resolve it before the change goes in.

A change is acceptable to ship only on PASS. ScopeMoat is a scoping aid, not a PCI DSS assessment.
