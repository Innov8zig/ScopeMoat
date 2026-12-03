"""Baseline comparison per FREEZE.md (sha256 in FREEZE.sha256): ScopeMoat vs a one-hop check and plain reachability
on 40 frozen cases. Read-only on the repo. Run: python blind/baselines/compare.py. It writes results_rerun.json next to
this file (git-ignored), which must equal the committed results.json."""
import csv, glob, json, os, sys, itertools, collections
import yaml

R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) + os.sep
sys.path.insert(0, R)
os.chdir(R)
from scopemoat import cli  # installs v5 over the engine and the loader
from scopemoat import engine as E

BASE = {'S': R + 'fixtures/t1_segmented.json', 'M': R + 'fixtures/t1_missing.json', 'B': R + 'graph/brightline.rl'}
HB = {k: R + f'blind/heldout/fixtures/{k}.json' for k in ('S', 'B', 'M', 'BH', 'BV')}


def vmap(v):
    return {'PASS': 'PASS', 'BLOCK': 'BLOCK'}.get(v, 'REVIEW')


def graph(path):
    conn, _ = cli.load_baseline(path)
    try:
        sysd = {r['p']['name']: r['p'] for r in conn.execute("MATCH (n:System) RETURN properties(n) AS p")}
        links, sends = {}, set()
        for r in conn.execute("MATCH (a:System)-[r:CONNECTS_TO]->(b:System) RETURN a.name AS a, b.name AS b, properties(r) AS p"):
            links[frozenset((r['a'], r['b']))] = r['p'].get('segmentation', 'missing')
        for r in conn.execute("MATCH (a:System)-[r:SENDS]->(b:System) RETURN a.name AS a, b.name AS b, r.data AS d"):
            sends.add((r['a'], r['b'], r['d']))
    finally:
        conn.close()
    return sysd, links, sends


def D(sysd):
    return {n for n, p in sysd.items() if p.get('zone') == 'cde' or p.get('stores_pan') or p.get('processes_pan') or p.get('is_tokenizer')}


def apply(sysd, links, sends, ops):
    links, sends = dict(links), set(sends)
    for o in ops:
        for n in (o.get('source'), o.get('target')):
            if n and n not in sysd:
                sysd = dict(sysd); sysd[n] = {'name': n}
        k = frozenset((o['source'], o['target']))
        if o.get('rel') == 'CONNECTS_TO':
            if o['op'] == 'add':
                links[k] = o.get('segmentation', 'missing')
            elif o['op'] == 'remove':
                links.pop(k, None)
        elif o.get('rel') == 'SENDS':
            t = (o['source'], o['target'], o.get('data'))
            if o['op'] == 'add':
                sends.add(t)
            elif o['op'] == 'remove':
                sends.discard(t)
    return sysd, links, sends


def reachers(sysd, links, d):
    g = collections.defaultdict(set)
    for k, seg in links.items():
        if seg != 'validated' and len(k) == 2:
            a, b = tuple(k); g[a].add(b); g[b].add(a)
    out = set()
    for s in sysd:
        if s in d:
            continue
        seen, st = {s}, [s]
        while st:
            x = st.pop()
            for y in g[x]:
                if y not in seen:
                    seen.add(y); st.append(y)
        if seen & d:
            out.add(s)
    return out


def pan_rule(ops, d_after):
    return any(o.get('rel') == 'SENDS' and o['op'] == 'add' and o.get('data') == 'PAN' and o['target'] not in d_after for o in ops)


def baselines(path, ops):
    s0, l0, f0 = graph(path)
    d0 = D(s0)
    s1, l1, f1 = apply(s0, l0, f0, ops)
    d1 = D(s1)
    n1 = any(o.get('rel') == 'CONNECTS_TO' and o['op'] == 'add' and o.get('segmentation', 'missing') != 'validated'
             and ((o['source'] in d1) != (o['target'] in d1)) for o in ops) or pan_rule(ops, d1)
    n2 = bool(reachers(s1, l1, d1) - reachers(s0, l0, d0)) or pan_rule(ops, d1)
    return ('BLOCK' if n1 else 'PASS'), ('BLOCK' if n2 else 'PASS')


def engine(path, ops):
    conn, _ = cli.load_baseline(path)
    try:
        return vmap(E.evaluate(conn, ops).verdict)
    finally:
        conn.close()


def compose_pairs(txt):
    c = yaml.safe_load(txt)
    by = collections.defaultdict(set)
    for svc, spec in c.get('services', {}).items():
        for n in (spec.get('networks') or []):
            by[n].add(svc)
    return {frozenset(p) for m in by.values() for p in itertools.combinations(sorted(m), 2)}


rows = []
for r in csv.DictReader(open(R + 'blind/expected_changes.csv')):
    ops = json.load(open(R + f"blind/cases/{r['case']}.json"))['ops']
    p = BASE[r['baseline']]
    n1, n2 = baselines(p, ops)
    rows.append(('1 blind Part B', r['case'], r['verdict'], engine(p, ops), n1, n2))
for r in csv.DictReader(open(R + 'blind/heldout/expected_heldout.csv')):
    ops = json.load(open(R + f"blind/heldout/cases/{r['case']}.json"))['ops']
    p = HB[r['baseline']]
    n1, n2 = baselines(p, ops)
    rows.append(('2 held-out', r['case'], r['verdict'], engine(p, ops), n1, n2))

eng = json.load(open(R + 't4/runs/live1/engine.json'))
frozen = {**eng['final'], **eng['intermediate_b']}
tasks = {json.load(open(p))['id']: json.load(open(p)) for p in glob.glob(R + 'blind/t4/tasks/*.json')}
for r in csv.DictReader(open(R + 'blind/t4/expected_t4.csv')):
    t = tasks[r['task']]
    cand = [x for x in t['candidates'] if x['id'] == r['candidate']][0]
    key = r['task'] + '|' + json.dumps(yaml.safe_load(cand['compose']), sort_keys=True, separators=(',', ':'))
    if key not in frozen:
        continue
    ops = []
    for pair in [x for x in r['links_added'].split(';') if '--' in x]:
        a, b = pair.split('--')
        ops.append({'op': 'add', 'rel': 'CONNECTS_TO', 'source': a, 'target': b, 'segmentation': 'none'})
    for pr in compose_pairs(t['head_compose']) - compose_pairs(cand['compose']):
        a, b = sorted(pr)
        ops.append({'op': 'remove', 'rel': 'CONNECTS_TO', 'source': a, 'target': b})
    n1, n2 = baselines(BASE['B'], ops)
    rows.append(('3 T4 inputs', f"{r['task']} {r['candidate']}", r['policy_verdict'], vmap(frozen[key]), n1, n2))

demo_ops = json.load(open(R + 'changes/bi_to_orders.json'))['ops']
dn1, dn2 = baselines(BASE['B'], demo_ops)
demo = ('seen', 'Brightline demo', 'BLOCK', engine(BASE['B'], demo_ops), dn1, dn2)

json.dump({'rows': rows, 'demo': demo}, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results_rerun.json'), 'w'), indent=1)
print('rows', len(rows))
