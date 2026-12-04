---
type: System
is_tokenizer: false
name: patch-server
processes_pan: false
role: OS and app patching
stores_pan: false
zone: corp
SECURES:
  - "[[System/checkout-api]]"
  - "[[System/orders-api]]"
  - "[[System/pos-controller]]"
  - "[[System/token-vault]]"
---
