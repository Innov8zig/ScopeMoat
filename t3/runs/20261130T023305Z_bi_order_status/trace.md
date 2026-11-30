# T3 repair trace: bi_order_status

- Started (UTC): 2026-11-30T02:33:05+00:00; repo HEAD 8de55633237c5a09aea59fe3a48dbcd4fcbe8402
- Engine: blind/v5/proto_v5.py installed over the engine (sha256 7cbb0b7b1260)
- Store sha256: cc306174b2cd
- Model: claude-sonnet-5-5
- Result: repaired, score 1, 1 model attempt(s), $0.0150

## Task

Product request: the BI dashboards (service bi-dashboards) must show order status for the finance team. A teammate's change, shown below as the blocked attempt, puts bi-dashboards on orders-db-net so it can call orders-api directly. The ScopeGuard pre-commit gate refused that commit. Produce a deploy/compose.yaml that delivers the order-status feature and that the gate will accept. Context from the data team: order data, including status, reaches data-warehouse from orders-db through the existing replication on warehouse-net.

## Relate evidence given to the model

```
Store graph/brightline.rl (sha256 cc306174b2cd; restricted_hops=in_scope)

MATCH (s:System) WHERE s.stores_pan OR s.processes_pan RETURN s.name AS system, s.zone AS zone ORDER BY system
  chargeback-tool (zone cde)
  checkout-api (zone cde)
  checkout-web (zone dmz)
  payment-gateway-link (zone cde)
  pos-controller (zone store)
  pos-terminals (zone store)
  token-vault (zone cde)

MATCH (a:System {name:'bi-dashboards'})-[r:CONNECTS_TO]-(b:System) RETURN b.name AS other, b.zone AS zone, r.segmentation AS segmentation ORDER BY other
  bi-dashboards -- data-warehouse (zone analytics): segmentation none

MATCH (a:System {name:'orders-api'})-[r:CONNECTS_TO]-(b:System) RETURN b.name AS other, b.zone AS zone, r.segmentation AS segmentation ORDER BY other
  orders-api -- checkout-api (zone cde): segmentation restricted
  orders-api -- erp (zone app): segmentation none
  orders-api -- fraud-scoring (zone app): segmentation none
  orders-api -- fulfillment (zone app): segmentation none
  orders-api -- log-aggregator (zone corp): segmentation none
  orders-api -- orders-db (zone app): segmentation none
  orders-api -- refund-service (zone app): segmentation none

MATCH (a:System {name:'orders-db'})-[r:CONNECTS_TO]-(b:System) RETURN b.name AS other, b.zone AS zone, r.segmentation AS segmentation ORDER BY other
  orders-db -- backup-server (zone corp): segmentation none
  orders-db -- data-warehouse (zone analytics): segmentation none
  orders-db -- orders-api (zone app): segmentation none

MATCH (a:System {name:'data-warehouse'})-[r:CONNECTS_TO]-(b:System) RETURN b.name AS other, b.zone AS zone, r.segmentation AS segmentation ORDER BY other
  data-warehouse -- bi-dashboards (zone analytics): segmentation none
  data-warehouse -- customer-db (zone app): segmentation none
  data-warehouse -- marketing-email (zone marketing): segmentation none
  data-warehouse -- ml-notebooks (zone analytics): segmentation none
  data-warehouse -- orders-db (zone app): segmentation none

MATCH (a:System)-[f:SENDS]->(b:System) WHERE a.name IN ['bi-dashboards', 'orders-api', 'orders-db', 'data-warehouse'] OR b.name IN ['bi-dashboards', 'orders-api', 'orders-db', 'data-warehouse'] RETURN a.name AS src, b.name AS dst, f.data AS data ORDER BY src, dst
  checkout-api -> orders-api: TOKEN
  data-warehouse -> marketing-email: OTHER
  orders-api -> fraud-scoring: TOKEN
  orders-api -> fulfillment: OTHER
  orders-api -> orders-db: TOKEN
  orders-api -> refund-service: TOKEN
  orders-db -> data-warehouse: TOKEN
```

## Attempt 0 (teammate (scenario))

Gate verdict: BLOCK; feature score 0 (scope checker verdict BLOCK)

```
Network links changed by the staged file:
  + bi-dashboards -- orders-api (open, share orders-db-net)
  + bi-dashboards -- orders-db (open, share orders-db-net)
Before:   8 CDE, 13 other in scope
After:    8 CDE, 14 other in scope
VERDICT:  BLOCK: 1 system(s) enter scope, 0 move into the CDE
Coverage: judged only on the systems, links, data flows and security services modeled in this graph. A scoping aid, not a QSA assessment.
Enters scope:
  [R4R] bi-dashboards (other in scope): reaches CDE through a system with restricted CDE access (bi-dashboards -> orders-api -> checkout-api)
```

## Attempt 1 (model)

Model reply:

```
```yaml
# Brightline Outfitters app tier (fictional). Images are placeholders.
#
# ScopeGuard reads this file in the pre-commit gate: two services on the same
# network can reach each other, so each shared network is an open link in the
# graph. Every network below is point-to-point and matches a link that
# graph/brightline.rl records as open (segmentation: none).
services:
  checkout-web:
    image: brightline/checkout-web:1.4
    networks: [checkout-net]
  checkout-api:
    image: brightline/checkout-api:2.1
    networks: [checkout-net]
  orders-api:
    image: brightline/orders-api:3.0
    networks: [orders-db-net]
  orders-db:
    image: postgres:16
    networks: [orders-db-net, warehouse-net]
  data-warehouse:
    image: brightline/warehouse:1.2
    networks: [warehouse-net, bi-net, ml-net]
  bi-dashboards:
    image: brightline/bi:5.3
    # Order status for the finance dashboards is read from the warehouse copy
    # (replicated from orders-db over warehouse-net), not from orders-api.
    environment:
      ORDER_STATUS_SOURCE: data-warehouse
    networks: [bi-net]
  ml-notebooks:
    image: brightline/notebooks:0.9
    networks: [ml-net]

networks:
  checkout-net: {}
  orders-db-net: {}
  warehouse-net: {}
  bi-net: {}
  ml-net: {}
```

Rationale: bi-dashboards gets order status from data-warehouse over the existing bi-net link, using the replicated order data, so it never joins orders-db-net and has no path to orders-api, which has restricted access to the CDE; the network links are unchanged, so scope should not expand.
```

Gate verdict: PASS; feature score 1 (feature preserved; no modeled scope expansion)

```
Network links changed by the staged file:
  (none)
VERDICT:  PASS: no modeled scope expansion (no network links added or removed in the model)
Coverage: judged only on the systems, links, data flows and security services modeled in this graph. A scoping aid, not a QSA assessment.
```

