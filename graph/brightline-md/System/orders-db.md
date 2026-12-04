---
type: System
is_tokenizer: false
name: orders-db
processes_pan: false
role: order records (tokens only)
stores_pan: false
zone: app
CONNECTS_TO:
  - segmentation: none
    target: "[[System/data-warehouse]]"
SENDS:
  - data: TOKEN
    target: "[[System/data-warehouse]]"
---
