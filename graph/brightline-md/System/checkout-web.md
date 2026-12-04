---
type: System
is_tokenizer: false
name: checkout-web
processes_pan: true
role: storefront checkout page
stores_pan: false
zone: dmz
CONNECTS_TO:
  - segmentation: none
    target: "[[System/checkout-api]]"
SENDS:
  - data: PAN
    target: "[[System/checkout-api]]"
---
