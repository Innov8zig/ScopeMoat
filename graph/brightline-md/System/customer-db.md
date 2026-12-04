---
type: System
is_tokenizer: false
name: customer-db
processes_pan: false
role: customer profiles
stores_pan: false
zone: app
CONNECTS_TO:
  - segmentation: none
    target: "[[System/crm]]"
  - segmentation: none
    target: "[[System/data-warehouse]]"
SENDS:
  - data: OTHER
    target: "[[System/crm]]"
---
