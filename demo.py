"""Judge demo: the same change against three architectures, then a PAN request and its tokenized redesign.

Run:  python demo.py
Each step is the real CLI check: python -m scopeguard check FIXTURE CHANGE
"""
from scopeguard.cli import check

STEPS = [
    ("1. Same change, open link between payment API and order API", "fixtures/t1_open.json", "changes/bi_to_orders.json"),
    ("2. Same change, validated segmentation on that link", "fixtures/t1_segmented.json", "changes/bi_to_orders.json"),
    ("3. Same change, no segmentation evidence for that link", "fixtures/t1_missing.json", "changes/bi_to_orders.json"),
    ("4. Analytics asks for full card numbers", "fixtures/brightline.json", "changes/pan_to_warehouse.json"),
    ("5. Redesign with tokens", "fixtures/brightline.json", "changes/tokenized_redesign.json"),
]

for title, fixture, change in STEPS:
    print("=" * 72)
    print(title)
    print("-" * 72)
    check(fixture, change)
    print()
