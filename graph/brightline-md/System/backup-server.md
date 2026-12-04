---
type: System
is_tokenizer: false
name: backup-server
processes_pan: false
role: nightly backups
stores_pan: false
zone: corp
CONNECTS_TO:
  - segmentation: none
    target: "[[System/orders-db]]"
  - segmentation: validated
    target: "[[System/token-vault]]"
---
