---
type: System
is_tokenizer: false
name: pos-terminals
processes_pan: true
role: in-store card terminals
stores_pan: false
zone: store
CONNECTS_TO:
  - segmentation: none
    target: "[[System/pos-controller]]"
SENDS:
  - data: PAN
    target: "[[System/pos-controller]]"
---
