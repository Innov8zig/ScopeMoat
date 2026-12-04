---
type: System
is_tokenizer: false
name: jump-host
processes_pan: false
role: admin bastion
stores_pan: false
zone: corp
CONNECTS_TO:
  - segmentation: none
    target: "[[System/checkout-api]]"
  - segmentation: none
    target: "[[System/token-vault]]"
---
