---
type: System
is_tokenizer: false
name: refund-service
processes_pan: false
role: issues refunds by token
stores_pan: false
zone: app
CONNECTS_TO:
  - segmentation: validated
    target: "[[System/token-vault]]"
---
