---
type: System
is_tokenizer: false
name: log-aggregator
processes_pan: false
role: central application logs
stores_pan: false
zone: corp
CONNECTS_TO:
  - segmentation: none
    target: "[[System/siem]]"
---
