# PCI SSC worked examples (outside labels)

Source: PCI SSC, Information Supplement: Guidance for PCI DSS Scoping and Network Segmentation, v1.1 (May 2017),
Example 1 ("Connected-to" Shared Services, pp. 15-17) and Example 2 (CDE administration workstation outside the CDE,
pp. 18-23). The labels in `labels.json` come from that document and were committed (69f6c1d) before the engine was
run on this model. Data only: the engine, rules and answer key are unchanged.

Run: `python -m experiments.ssc_examples.run`

## Result: 8 of 10 SSC labels matched; the 2 differences are stricter, none looser
| System | SSC label | ScopeMoat (segmentation verified) | ScopeMoat (verification not recorded) |
|---|---|---|---|
| cde-app | CDE | CDE | CDE |
| shared-svc | connected-to | OTHER (in scope) | OTHER |
| jump-box | connected-to | OTHER | OTHER |
| admin-ws (reaches the CDE only through the jump box) | security-impacting | OTHER | OTHER |
| corp-pc (other Corporate LAN) | out of scope once verified | UNRESOLVED | OTHER (label written: UNRESOLVED) |

The Python rules and the gate's Relate provider agree on every system in both variants.

Why the two differ: the SSC states that segmentation was verified as a whole. ScopeMoat asks for a recorded forwarding
fact for each system on the route. The jump box shares the Shared Services segment, and the model records no fact
that shared services do not forward Corporate LAN traffic to it, so the verified variant stays UNRESOLVED
(route: corp-pc -> shared-svc -> jump-box -> cde-app). Without verification, the default policy treats the restricted
route as a potential path, so corp-pc is in scope (OTHER), stricter than the UNRESOLVED label written in advance.
No system is out of scope in ScopeMoat where the SSC places it in scope.

## Run log (both runs kept)
1. First run: 8/10. The model attached forwarding facts to the ingress link; the schema records forwarding on the
   egress link, keyed by the forwarding system (`rules_v5.forwards`, `relay[(n, y)]`). A modeling error, not a rule change.
2. Second run, forwarding facts on the egress links, labels unchanged: 8/10, as above. Stopped here: further facts
   (for example a recorded shared-services relay toward the jump box) are not stated in the SSC document, and adding
   them after seeing the result would fit the model to the answer.

Scope model on the SSC's illustrative examples; not a QSA assessment.
