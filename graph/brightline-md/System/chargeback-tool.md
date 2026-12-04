---
type: System
is_tokenizer: false
name: chargeback-tool
processes_pan: false
role: dispute handling, reads PAN
stores_pan: true
zone: cde
CONNECTS_TO:
  - segmentation: none
    target: "[[System/token-vault]]"
---
