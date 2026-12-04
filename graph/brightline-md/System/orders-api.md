---
type: System
is_tokenizer: false
name: orders-api
processes_pan: false
role: order management
stores_pan: false
zone: app
CONNECTS_TO:
  - segmentation: none
    target: "[[System/fraud-scoring]]"
  - segmentation: none
    target: "[[System/fulfillment]]"
  - segmentation: none
    target: "[[System/log-aggregator]]"
  - segmentation: none
    target: "[[System/orders-db]]"
  - segmentation: none
    target: "[[System/refund-service]]"
SENDS:
  - data: TOKEN
    target: "[[System/fraud-scoring]]"
  - data: OTHER
    target: "[[System/fulfillment]]"
  - data: TOKEN
    target: "[[System/orders-db]]"
  - data: TOKEN
    target: "[[System/refund-service]]"
---
