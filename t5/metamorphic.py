"""Metamorphic checks on the engine (no answer key needed): relations the written rules guarantee.

M1 invariance: hardening a baseline link whose two ends both store or process card numbers (and that the
   change does not touch) never changes the verdict or the entering systems.
M2 claim: a link the change adds gives the same verdict and entering systems whether it claims validated,
   claims restricted, or has missing evidence ("a claim is not evidence").
Runs over every frozen change case on a JSON fixture. Exit 0 if no relation is violated.
Usage: python -m t5.metamorphic
"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from t5 import cases as C, facts as F  # noqa: E402
from t5.run import gate  # noqa: E402


def main():
    n = bad = 0
    for cid, (fx, case, _) in sorted(C.frozen().items()):
        spec = C._load(fx)
        base = gate(spec, case)
        m = F.model(spec)
        touched = {o['source'] for o in case['ops']} | {o['target'] for o in case['ops']}
        for l in m.links:
            a, b = l['a'], l['b']
            if a in m.pan and b in m.pan and not ({a, b} & touched):
                try:
                    s2 = C._set_base_seg(spec, a, b, 'validated')
                except ValueError:
                    continue
                g = gate(s2, case)
                n += 1
                if (g['verdict'], g['entered']) != (base['verdict'], base['entered']):
                    bad += 1
                    print(f"M1 VIOLATED {cid}: hardening {a} -- {b} changed {base['verdict']} to {g['verdict']}")
        for o in case['ops']:
            if o.get('rel') == 'CONNECTS_TO' and o['op'] == 'add':
                seen = set()
                for seg in ('validated', 'restricted', 'missing'):
                    c2 = copy.deepcopy(case)
                    for x in c2['ops']:
                        if x.get('rel') == 'CONNECTS_TO' and {x['source'], x['target']} == {o['source'], o['target']}:
                            x['segmentation'] = seg
                    g = gate(spec, c2)
                    seen.add((g['verdict'], tuple(g['entered'])))
                    n += 1
                if len(seen) > 1:
                    bad += 1
                    print(f"M2 VIOLATED {cid}: {o['source']} -- {o['target']} gives {sorted(seen)}")
    print(f"metamorphic: {n} checks over {len(C.frozen())} frozen cases, {bad} violations")
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
