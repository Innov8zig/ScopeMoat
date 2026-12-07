"""Scale sweep per SWEEP_PREREG_2026-12-06: every single added link, ScopeMoat vs N1/N2 (copied from blind/baselines/compare.py)."""
import sys, os, json, itertools, time, collections
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(HERE)) + os.sep
sys.path.insert(0, R); sys.path.insert(0, HERE); os.chdir(R)
from _baselines import graph, D, apply, reachers, pan_rule, vmap, baselines
from scopemoat import cli
from scopemoat import engine as E
G = ['graph/brightline.rl', 'fixtures/t1_segmented.json', 'fixtures/t1_missing.json', 'fixtures/t1_open.json'] + \
    [f'blind/heldout/fixtures/{k}.json' for k in ('B', 'BH', 'BV', 'M', 'S')] + \
    [f'provider_reference/graphs/{k}.json' for k in ('A1', 'A2', 'A3', 'G1', 'G2')]
if len(sys.argv) > 2:
    G = sys.argv[2].split(',')
out = open(os.path.join(HERE, sys.argv[1] if len(sys.argv) > 1 else 'rows.jsonl'), 'w')
for path in G:
    sysd, links, _ = graph(path)
    names = sorted(sysd)
    conn, _ = cli.load_baseline(path)
    t0 = time.time(); n = 0
    for a, b in itertools.combinations(names, 2):
        if frozenset((a, b)) in links:
            continue
        for seg in ('none', 'restricted', 'validated'):
            ops = [{'op': 'add', 'rel': 'CONNECTS_TO', 'source': a, 'target': b, 'segmentation': seg}]
            try:
                raw = E.evaluate(conn, ops).verdict
                v = vmap(raw)
            except Exception as e:
                raw = v = 'CRASH:' + type(e).__name__
            n1, n2 = baselines(path, ops)
            out.write(json.dumps({'g': path, 'a': a, 'b': b, 'seg': seg, 'sm': v, 'raw': raw, 'n1': n1, 'n2': n2}) + '\n'); n += 1
    conn.close(); out.flush()
    print(path, n, round(time.time() - t0, 1), flush=True)
print('DONE')
