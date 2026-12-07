import collections
import sys, os
R=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))+os.sep
sys.path.insert(0,R)
from scopemoat import cli

def vmap(v):
    return {'PASS': 'PASS', 'BLOCK': 'BLOCK'}.get(v, 'REVIEW')


import functools
@functools.lru_cache(maxsize=None)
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


