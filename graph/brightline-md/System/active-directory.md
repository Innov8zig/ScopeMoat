---
type: System
is_tokenizer: false
name: active-directory
processes_pan: false
role: identity and access
stores_pan: false
zone: corp
SECURES:
  - "[[System/checkout-api]]"
  - "[[System/orders-api]]"
  - "[[System/pos-controller]]"
  - "[[System/token-vault]]"
---
