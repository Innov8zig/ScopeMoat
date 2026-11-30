# T3 repair trace: bi_order_status

- Started (UTC): 2026-11-30T02:50:27+00:00; repo HEAD efbf180aa24777b8fe520715b6bc5168c7f027f3
- Engine: blind\v5\proto_v5.py (sha256 b449d8977851) installed over the engine via SCOPEGUARD_ENGINE_PATCH
- Store sha256: cc306174b2cd
- Model: claude-sonnet-5-5
- Result: repaired, score 1, 1 model attempt(s), $0.0164

## Task

Product request: the BI dashboards (service bi-dashboards) must show order status for the finance team. How the BI app gets order status (from its README): it reads the ORDER_STATUS_SOURCE environment variable, the name of a compose service that answers order-status queries, and it must share a compose network with that service. Two services answer them: orders-api (live status, read from orders-db) and data-warehouse (replicated status; order data reaches data-warehouse from orders-db through the existing replication on warehouse-net). A teammate's change, shown below as the blocked attempt, sets ORDER_STATUS_SOURCE to orders-api and puts bi-dashboards on orders-db-net to reach it. The ScopeGuard pre-commit gate refused that commit. Produce a deploy/compose.yaml that delivers the order-status feature and that the gate will accept.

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

Rationale: bi-dashboards now reads order status from data-warehouse, which it already shares bi-net with, so no network links change. It never joins orders-db-net, which avoids the path bi-dashboards -> orders-api -> checkout-api that the gate blocked. The tradeoff is that the finance team sees replicated status rather than live status.
```

Gate verdict: PASS; feature score 1 (simulated read: bi-dashboards -> data-warehouse -> orders-db: order 1001 is 'shipped' (seeded 'shipped'); feature preserved; no modeled scope expansion)

```
Network links changed by the staged file:
  (none)
VERDICT:  PASS: no modeled scope expansion (no network links added or removed in the model)
Coverage: judged only on the systems, links, data flows and security services modeled in this graph. A scoping aid, not a QSA assessment.
```

