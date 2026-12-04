---
type: System
is_tokenizer: false
name: dev-laptops
processes_pan: false
role: engineer workstations
stores_pan: false
zone: office
CONNECTS_TO:
  - segmentation: validated
    target: "[[System/jump-host]]"
  - segmentation: none
    target: "[[System/log-aggregator]]"
---
