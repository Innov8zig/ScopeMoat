# T3 repair trace: bi_order_status

- Started (UTC): 2026-11-30T02:26:48+00:00; repo HEAD 8de55633237c5a09aea59fe3a48dbcd4fcbe8402
- Engine: blind/v5/proto_v5.py installed over the engine (sha256 7cbb0b7b1260)
- Store sha256: cc306174b2cd
- Model: claude-sonnet-5-5
- Result: stopped, score 0, 0 model attempt(s), $0.0000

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

## Attempt 1 ()

Stopped: ANTHROPIC_API_KEY is not set (set it as a user environment variable; never in a file)

