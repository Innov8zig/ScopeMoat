"""Relate ablation for the Brightline decisive check (two separate experiments; never writes the store).

  python experiments/relate_ablation.py shipped          # as shipped: Relate answers the path question
  python experiments/relate_ablation.py no_relate        # Relate removed: the hook cannot answer, so REVIEW REQUIRED
  python experiments/relate_ablation.py python_transit   # Relate replaced by the Python cross-check search
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sys, runpy, io, contextlib
mode = sys.argv[1]
sys.argv = ["scopemoat", "check", "graph/brightline.rl", "changes/bi_to_orders.json"]
from scopemoat import rules_v5, reach
if mode == "no_relate":
    class Dead:
        def __init__(self, *a, **k): self.record = None
    orig = rules_v5.scope_of
    def scope_of(m, worst, extra=None, transit=None):
        if transit is not None:
            raise reach.Unavailable("Relate removed for the experiment")
        return orig(m, worst, extra, transit)
    rules_v5.scope_of = scope_of
elif mode == "python_transit":
    orig = rules_v5.scope_of
    rules_v5.scope_of = lambda m, worst, extra=None, transit=None: orig(m, worst, extra, None)
try:
    runpy.run_module("scopemoat", run_name="__main__")
except SystemExit as e:
    print("EXIT", e.code)
