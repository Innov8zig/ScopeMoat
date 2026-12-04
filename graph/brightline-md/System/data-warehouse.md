---
type: System
is_tokenizer: false
name: data-warehouse
processes_pan: false
role: analytics warehouse
stores_pan: false
zone: analytics
CONNECTS_TO:
  - segmentation: none
    target: "[[System/bi-dashboards]]"
  - segmentation: none
    target: "[[System/marketing-email]]"
  - segmentation: none
    target: "[[System/ml-notebooks]]"
SENDS:
  - data: OTHER
    target: "[[System/marketing-email]]"
---
