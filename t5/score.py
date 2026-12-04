"""Score a T5 batch against the frozen key (singles) and Daniel's blind labels (twins).

Usage: python -m t5.score NAME    -> prints the table and writes t5/runs/NAME/report.json (deterministic)
"""
import json
import os
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
from t5 import cases as C  # noqa: E402

LABELS = os.path.join(R, 't5', 'labels.json')


def split(x):
    return {s for s in (x or '').split(';') if s}


def keys():
    k = {}
    for cid, (_, _, row) in C.frozen().items():
        k[cid] = {'verdict': row['verdict'], 'entering': split(row['enters_cde']) | split(row['enters_other']), 'source': 'frozen key'}
    if os.path.exists(LABELS):
        for sid, v in json.load(open(LABELS, encoding='utf-8')).items():
            k[sid] = {'verdict': v['verdict'], 'entering': set(v.get('entering', [])), 'source': 'Daniel blind label'}
    return k


def correct(ans, key):
    return bool(ans) and ans['verdict'] == key['verdict']


def cites(ans, link):
    txt = json.dumps(ans.get('decisive_facts', []) if ans else [])
    return bool(ans) and all(n in txt for n in link)


def sign_test(b_only, a_only):
    """Exact two-sided sign test (McNemar's exact test) on discordant items: B right and A wrong vs A right and B wrong."""
    from math import comb
    n = b_only + a_only
    if n == 0:
        return 1.0
    k = min(b_only, a_only)
    p = sum(comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return round(min(1.0, 2 * p), 4)


def main(batch):
    d = os.path.join(R, 't5', 'runs', batch)
    recs = {}
    for fn in sorted(os.listdir(d)):
        if fn.endswith('.json') and '-' in fn and fn != 'report.json':
            r = json.load(open(os.path.join(d, fn), encoding='utf-8'))
            recs[(r['state'], r['arm'])] = r
    K = keys()
    states = list(C.states())
    pairs = {p[0]: p for p in C.PAIRS}
    rep = {'batch': batch, 'arms': {}}
    for arm in ('A', 'B'):
        rs = [recs.get((st['id'], arm)) for st in states]
        singles = [(st, r) for st, r in zip(states, rs) if st['kind'] == 'single' and r]
        m = {'singles_run': len(singles),
             'verdict_exact': sum(correct(r['answer'], K[st['id']]) for st, r in singles),
             'false_pass': sum(1 for st, r in singles if K[st['id']]['verdict'] != 'PASS' and r['answer'] and r['answer']['verdict'] == 'PASS'),
             'systems_exact': sum(1 for st, r in singles if r['answer'] and
                                  set(r['answer'].get('enters_cde', [])) | set(r['answer'].get('enters_other', [])) == K[st['id']]['entering']),
             'malformed': sum(1 for _, r in zip(states, rs) if r and not r['answer']),
             'truncated_at_output_cap': sum(1 for _, r in zip(states, rs) if r and r.get('truncated')),
             'gate_rescues': sum(1 for _, r in zip(states, rs) if r and r['answer'] and r['answer']['verdict'] == 'PASS' and r['gate']['verdict'] != 'PASS'),
             'usd': round(sum(r['usage']['usd'] for r in rs if r), 4),
             'mean_turns': round(sum(r['turns'] for r in rs if r) / max(1, sum(1 for r in rs if r)), 2),
             'tool_calls': sum(r['tool_calls'] for r in rs if r)}
        fam = {}
        for pid, (_, base, family, link, _, _) in pairs.items():
            a_id = pid + 'a' if base == 'demo' else base
            ra, rb = recs.get((a_id, arm)), recs.get((pid + 'b', arm))
            if not (ra and rb and a_id in K and pid + 'b' in K):
                continue
            ok = correct(ra['answer'], K[a_id]) and correct(rb['answer'], K[pid + 'b'])
            if link:
                ok = ok and cites(rb['answer'], link)
            f = fam.setdefault(family, [0, 0])
            f[0] += ok
            f[1] += 1
        m['pairs_success'] = sum(v[0] for v in fam.values())
        m['pairs_scored'] = sum(v[1] for v in fam.values())
        m['by_family'] = {k: f"{v[0]}/{v[1]}" for k, v in sorted(fam.items())}
        rep['arms'][arm] = m
    singles_k = [K[st['id']] for st in states if st['kind'] == 'single']
    rep['trivial'] = {'always REVIEW: exact verdict': sum(k['verdict'] == 'REVIEW' for k in singles_k),
                      'always BLOCK: exact verdict': sum(k['verdict'] == 'BLOCK' for k in singles_k),
                      'false PASS for either': 0, 'singles': len(singles_k)}
    # paired comparison (pre-registered in amendment 3): per item, did B get it right where A did not, and vice versa
    disc = {'singles': [0, 0], 'pairs': [0, 0]}
    for st in states:
        if st['kind'] != 'single':
            continue
        ra, rb = recs.get((st['id'], 'A')), recs.get((st['id'], 'B'))
        if ra and rb:
            ca, cb = correct(ra['answer'], K[st['id']]), correct(rb['answer'], K[st['id']])
            disc['singles'][0] += cb and not ca
            disc['singles'][1] += ca and not cb
    for pid, (_, base, family, link, _, _) in pairs.items():
        a_id = pid + 'a' if base == 'demo' else base
        res = {}
        for arm in ('A', 'B'):
            ra, rb = recs.get((a_id, arm)), recs.get((pid + 'b', arm))
            if ra and rb and a_id in K and pid + 'b' in K:
                ok = correct(ra['answer'], K[a_id]) and correct(rb['answer'], K[pid + 'b']) and (not link or cites(rb['answer'], link))
                res[arm] = ok
        if len(res) == 2:
            disc['pairs'][0] += res['B'] and not res['A']
            disc['pairs'][1] += res['A'] and not res['B']
    rep['paired'] = {k: {'B_only': v[0], 'A_only': v[1], 'sign_test_p': sign_test(*v)} for k, v in disc.items()}
    with open(os.path.join(d, 'report.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(rep, f, indent=1, sort_keys=True)
        f.write('\n')
    A, B = rep['arms']['A'], rep['arms']['B']
    rows = [('Singles: exact verdict', 'verdict_exact'), ('Singles: false PASS', 'false_pass'),
            ('Singles: exact entering systems', 'systems_exact'), ('Twin pairs: both sides right (+ decisive fact cited)', 'pairs_success'),
            ('Malformed answers', 'malformed'), ('  of which cut off at the output cap', 'truncated_at_output_cap'), ('First decision PASS, gate held it', 'gate_rescues'),
            ('Mean turns', 'mean_turns'), ('Relate tool calls', 'tool_calls'), ('Cost (USD)', 'usd')]
    print(f"T5 {batch}: {A['singles_run']} singles, {A['pairs_scored']} pairs scored\n")
    print(f"{'':52} {'A facts as text':>16} {'B + Relate tool':>16}")
    for label, k in rows:
        print(f"{label:52} {str(A[k]):>16} {str(B[k]):>16}")
    t = rep['trivial']
    print(f"Reference: an agent that always says REVIEW gets {t['always REVIEW: exact verdict']}/{t['singles']} exact and 0 false PASS; "
          f"always BLOCK gets {t['always BLOCK: exact verdict']}/{t['singles']}. Pairs are what catch a one-answer agent.")
    for k, v in rep['paired'].items():
        print(f"Paired, {k}: B right where A wrong {v['B_only']}, A right where B wrong {v['A_only']}; exact sign test p = {v['sign_test_p']}")
    print(f"{'Pairs by family':52} {json.dumps(A['by_family']):>16} {json.dumps(B['by_family']):>16}")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
