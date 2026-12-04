# W3 labels: Google's PCI on GKE blueprint (frozen Dec 3, 2026)

This is a second, public architecture, kept separate from the frozen 40-case comparison and the agent benchmark. It answers one question: does ScopeMoat's scope model give the published answer on an architecture the entrant did not design?

## Sources, cited separately
- Google Cloud, "PCI on GKE blueprint" (developed for PCI DSS 3.2.1), https://docs.cloud.google.com/architecture/gke-pci-dss-blueprint, fetched 2026-12-03. In-scope services: "In the example, this includes the Frontend, Payment, and Checkout services." Traffic from the in-scope cluster to the out-of-scope cluster goes through internal load balancers and is encrypted with mTLS using Istio.
- Repository configuration, github.com/GoogleCloudPlatform/pci-gke-blueprint: in-scope callers reach the out-of-scope cluster through one ingress gateway on a single SNI port.
- Coalfire, "PCI on GKE Blueprint: Review for PCI Compliance", p. 7: out-of-scope workloads cannot initiate connections to the in-scope cluster.

## Labels
| Service | Label | Who says so |
|---|---|---|
| frontend, checkoutservice, paymentservice | in scope | Google (published) |
| adservice, cartservice, currencyservice, emailservice, productcatalogservice, recommendationservice, shippingservice | out of scope | our inference from cluster placement (they run in the out-of-scope cluster) |
| oos-ingressgateway | not scored | no source labels it |

"Restricted" for the in-to-out link is our classification, combining Google's mTLS statement with the repository's single SNI port; neither source says "restricted" by itself.

## Model (data only; the engine is unchanged)
11 systems in two zones (gke-in-scope, gke-out-of-scope). frontend and checkoutservice each have a restricted link to oos-ingressgateway. Card data flows frontend -> checkoutservice -> paymentservice. Two variants differ in one recorded fact:
1. documented controls: the out-to-in direction of the gateway links is recorded as validated (denied), per Coalfire p. 7.
2. out-to-in denial not recorded: the same model with that fact missing.

## Expected results
| Variant | Google's 3 in-scope services | The 7 out-of-scope services |
|---|---|---|
| documented controls | CDE | OUT |
| out-to-in denial not recorded | CDE | UNRESOLVED |

## What this tests, and what it does not
- The three in-scope services are modeled as handling card data (from Google's labels and the card data flow), so their CDE result checks consistency, not discovery.
- The test is the out-of-scope cluster: the seven services should stay out of scope when the out-to-in denial is recorded, and become unresolved, not in scope, when it is missing.
- The ingress gateway is not labeled by any source. Its name (oos-ingressgateway) places it in the out-of-scope cluster; ScopeMoat classifies it OTHER (connected-to) because in-scope services connect to it. That is a disagreement with the implied placement, reported, not scored.

## Provenance and disclosure
The labels come only from the sources above. A prototype of this model was run on Dec 3, 2026, before this file was frozen; the labels were not changed after that run. The architecture is small (11 systems) and documents PCI DSS 3.2.1, not 4.0.1. It reconstructs Google's public reference blueprint and its demo application from published documentation; it is not a real company's network and contains no real data. Not affiliated with or endorsed by Google.
