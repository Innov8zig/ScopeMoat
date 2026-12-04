---
type: System
is_tokenizer: true
name: token-vault
processes_pan: true
role: tokenization service and PAN vault
stores_pan: true
zone: cde
SENDS:
  - data: PAN
    target: "[[System/chargeback-tool]]"
  - data: TOKEN
    target: "[[System/checkout-api]]"
---
