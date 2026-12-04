---
type: System
is_tokenizer: false
name: checkout-api
processes_pan: true
role: payment API
stores_pan: false
zone: cde
CONNECTS_TO:
  - segmentation: restricted
    target: "[[System/orders-api]]"
  - segmentation: none
    target: "[[System/payment-gateway-link]]"
  - segmentation: none
    target: "[[System/token-vault]]"
SENDS:
  - data: TOKEN
    target: "[[System/orders-api]]"
  - data: PAN
    target: "[[System/payment-gateway-link]]"
  - data: PAN
    target: "[[System/token-vault]]"
---
