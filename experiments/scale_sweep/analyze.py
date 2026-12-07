"""Summarize experiments/scale_sweep rows (SUMMARY.md is this output). Run: python experiments/scale_sweep/analyze.py"""
import json, glob, collections, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
seen = {}
for f in sorted(glob.glob(os.path.join(HERE, 'rows*.jsonl'))):
    for l in open(f):
        r = json.loads(l); seen.setdefault((r['g'], r['a'], r['b'], r['seg']), r)
rows = list(seen.values())
fam = lambda g: 'provider' if 'provider_reference' in g else 'brightline-family'
def stats(rs):
    c = collections.Counter(r['sm'] for r in rs)
    blk = [r for r in rs if r['sm'] == 'BLOCK']; pas = [r for r in rs if r['sm'] == 'PASS']
    f = lambda xs, k, v: (sum(r[k] == v for r in xs), len(xs))
    return dict(n=len(rs), BLOCK=c['BLOCK'], REVIEW=c['REVIEW'], PASS=c['PASS'], other=len(rs)-c['BLOCK']-c['REVIEW']-c['PASS'],
                n1_miss=f(blk,'n1','PASS'), n2_miss=f(blk,'n2','PASS'), n1_false_alarm=f(pas,'n1','BLOCK'), n2_false_alarm=f(pas,'n2','BLOCK'))
def pct(t): return f"{t[0]}/{t[1]} ({100*t[0]/t[1]:.1f}%)" if t[1] else "0/0"
groups = collections.OrderedDict()
for r in rows: groups.setdefault(r['g'], []).append(r)
out = []
for name, rs in list(groups.items()) + [('POOLED brightline-family', [r for r in rows if fam(r['g'])=='brightline-family']), ('POOLED provider', [r for r in rows if fam(r['g'])=='provider']), ('POOLED all', rows)]:
    s = stats(rs)
    out.append(f"| {name} | {s['n']} | {s['BLOCK']} | {s['REVIEW']} | {s['PASS']} | {s['other']} | {pct(s['n1_miss'])} | {pct(s['n2_miss'])} | {pct(s['n1_false_alarm'])} | {pct(s['n2_false_alarm'])} |")
print("| graph | edits | BLOCK | REVIEW | PASS | other | N1 misses BLOCK | N2 misses BLOCK | N1 false alarm on PASS | N2 false alarm on PASS |\n|---|---|---|---|---|---|---|---|---|---|")
print("\n".join(out))
raws = collections.Counter(r['raw'] for r in rows); print('raw verdicts:', dict(raws))
print('by segmentation (pooled):')
for seg in ('none','restricted','validated'):
    s = stats([r for r in rows if r['seg']==seg]); print(seg, s['n'], 'BLOCK', s['BLOCK'], 'REVIEW', s['REVIEW'], 'N1 miss', pct(s['n1_miss']), 'N2 miss', pct(s['n2_miss']))
