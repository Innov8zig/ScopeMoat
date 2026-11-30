"""Judge demo (v5 rules): the same change against three evidence states, then a PAN request and its tokenized
redesign against Brightline as built (the committed graph/brightline.rl).

Run:  python demo.py
Each step is the real CLI check: python -m scopeguard check FIXTURE CHANGE
The demo's PASS comes from the recorded agent repair (t3/README.md), not from these steps.
"""
from scopeguard.cli import check

STEPS = [
    ("1. Same change, open link between payment API and order API", "fixtures/t1_open.json", "changes/bi_to_orders.json"),
    ("2. Same change. Brightline: forwarding evidence incomplete (the report names the unresolved forwarding facts)",
     "fixtures/t1_segmented.json", "changes/bi_to_orders.json"),
    ("3. Same change, no segmentation evidence for that link", "fixtures/t1_missing.json", "changes/bi_to_orders.json"),
    ("4. Brightline as built, from the committed Relate store: analytics asks for full card numbers",
     "graph/brightline.rl", "changes/pan_to_warehouse.json"),
    ("5. Brightline as built: the tokenized redesign still BLOCKs (its new open link reaches the order API, "
     "which has restricted access to the payment API)", "graph/brightline.rl", "changes/tokenized_redesign.json"),
]

for title, fixture, change in STEPS:
    print("=" * 72)
    print(title)
    print("-" * 72)
    check(fixture, change)
    print()
