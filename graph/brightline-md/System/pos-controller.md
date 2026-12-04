---
type: System
is_tokenizer: false
name: pos-controller
processes_pan: true
role: store payment controller
stores_pan: false
zone: store
CONNECTS_TO:
  - segmentation: none
    target: "[[System/token-vault]]"
SENDS:
  - data: PAN
    target: "[[System/token-vault]]"
---
