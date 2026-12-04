---
type: System
is_tokenizer: false
name: hr-system
processes_pan: false
role: HR and payroll
stores_pan: false
zone: office
CONNECTS_TO:
  - segmentation: validated
    target: "[[System/active-directory]]"
---
