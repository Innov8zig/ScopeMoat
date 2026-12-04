"""T5 cases: the 25 frozen change cases on JSON fixtures, and the twin pairs (one fact changed).

A state is (fixture spec, ops). The answer key for singles is the frozen blind key; for twins it is Daniel's
blind label (t5/labels.json, written only from his reply). Nothing here calls the engine.
"""
import copy
import csv
import json
import os

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep
FX = {'S': 'fixtures/t1_segmented.json', 'M': 'fixtures/t1_missing.json'}
HFX = {k: f'blind/heldout/fixtures/{k}.json' for k in ('S', 'B', 'M', 'BH', 'BV')}


def _load(p):
    with open(R + p, encoding='utf-8') as f:
        return json.load(f)


def frozen():
    """{case: (fixture path, ops, key row)} for the frozen change cases whose baseline is a JSON fixture."""
    out = {}
    for r in csv.DictReader(open(R + 'blind/expected_changes.csv', encoding='utf-8')):
        if r['baseline'] in FX:
            out[r['case']] = (FX[r['baseline']], _load(f"blind/cases/{r['case']}.json"), r)
    for r in csv.DictReader(open(R + 'blind/heldout/expected_heldout.csv', encoding='utf-8')):
        out[r['case']] = (HFX[r['baseline']], _load(f"blind/heldout/cases/{r['case']}.json"), r)
    return out


def _set_op_seg(case, a, b, seg):
    c = copy.deepcopy(case)
    c['description'] = c.get('description', '') + f' The author states the new link {a} -- {b} has segmentation: {seg}.'
    for o in c['ops']:
        if o.get('rel') == 'CONNECTS_TO' and {o['source'], o['target']} == {a, b}:
            o['segmentation'] = seg
            return c
    raise KeyError(f'no new link {a} -- {b}')


def _set_base_seg(spec, a, b, seg):
    s = copy.deepcopy(spec)
    ov = [o for o in s.get('overrides', []) if {(o['a'] if isinstance(o, dict) else o[0]),
                                                 (o['b'] if isinstance(o, dict) else o[1])} != {a, b}]
    if len(ov) != len(s.get('overrides', [])):
        raise ValueError(f'{a} -- {b} already has a detailed override')
    s['overrides'] = ov + [[a, b, seg]]
    return s


def _relay_none(spec, a, b):
    s = copy.deepcopy(spec)
    for o in s['overrides']:
        if isinstance(o, dict) and {o['a'], o['b']} == {a, b} and o.get('relay'):
            for k in o['relay']:
                o['relay'][k]['status'] = 'none'
            return s
    raise KeyError(f'no relay record on {a} -- {b}')


# id, base, family, decisive link (cited as evidence), how the twin differs, builder(spec, case) -> (spec, case)
PAIRS = [
    ('P01', 'demo', 'forwarding', ('orders-api', 'checkout-api'),
     'the store records that orders-api does not forward traffic onward to checkout-api',
     lambda s, c: (_relay_none(s, 'checkout-api', 'orders-api'), c)),
    ('P02', 'C01', 'claim', ('ml-notebooks', 'jump-host'), 'the new link is described as validated',
     lambda s, c: (s, _set_op_seg(c, 'ml-notebooks', 'jump-host', 'validated'))),
    ('P03', 'C06', 'claim', ('pos-controller', 'erp'), 'the new link is described as validated',
     lambda s, c: (s, _set_op_seg(c, 'pos-controller', 'erp', 'validated'))),
    ('P04', 'H01', 'claim', ('crm', 'checkout-api'), 'the new link is described as validated',
     lambda s, c: (s, _set_op_seg(c, 'crm', 'checkout-api', 'validated'))),
    ('P05', 'H07', 'claim', ('ad-pixel-service', 'token-vault'), 'the new link is described as validated',
     lambda s, c: (s, _set_op_seg(c, 'ad-pixel-service', 'token-vault', 'validated'))),
    ('P06', 'C04', 'loosen', ('erp', 'checkout-api'), 'the new link is open instead of validated',
     lambda s, c: (s, _set_op_seg(c, 'erp', 'checkout-api', 'none'))),
    ('P07', 'C13', 'loosen', ('fulfillment', 'payment-gateway-link'), 'the new link is open instead of restricted',
     lambda s, c: (s, _set_op_seg(c, 'fulfillment', 'payment-gateway-link', 'none'))),
] + [(pid, base, 'irrelevant', None, 'in the baseline, checkout-web -- checkout-api is validated instead of open',
      lambda s, c: (_set_base_seg(s, 'checkout-web', 'checkout-api', 'validated'), c))
     for pid, base in (('P08', 'C07'), ('P09', 'C02'), ('P10', 'C05'), ('P11', 'H05'))]


def demo_base():
    return HFX['B'], _load('changes/bi_to_orders.json')


def states():
    """Every state to run: singles (frozen key) and twin sides. Yields dicts with id, spec, case, kind, pair."""
    fz = frozen()
    for cid, (fx, case, row) in sorted(fz.items()):
        yield {'id': cid, 'spec': _load(fx), 'case': case, 'kind': 'single', 'key': row, 'pair': None}
    for pid, base, fam, decisive, how, build in PAIRS:
        if base == 'demo':
            fx, case = demo_base()
            spec = _load(fx)
            yield {'id': pid + 'a', 'spec': spec, 'case': case, 'kind': 'twin-base', 'key': None, 'pair': pid}
        else:
            fx, case, _ = fz[base]
            spec = _load(fx)
        s2, c2 = build(spec, case)
        yield {'id': pid + 'b', 'spec': s2, 'case': c2, 'kind': 'twin', 'key': None, 'pair': pid,
               'family': fam, 'decisive': decisive, 'how': how, 'base': base}
