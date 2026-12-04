"""Parity: scope classes from Relate queries (scopemoat/relate_classes.py) vs rules_v5.classes (Python).

States compared: every baseline used by the frozen comparison (Brightline, the two T1 fixtures, the five held-out
fixtures), the state after each of the 40 frozen cases (blind Part B, held-out, T4 inputs), the Brightline demo
change, the two W3 variants, and synthetic security-service (R3) states on Brightline. Read-only on the repo. Exit 0 when every state matches, 1 otherwise.

Usage: python -m experiments.relate_classes_parity
"""
import csv, glob, json, os, sys
import yaml

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep
sys.path.insert(0, R)
from scopemoat import cli  # installs v5 over the engine and the loader
from scopemoat import rules_v5 as V
from experiments import relate_classes as RC

BASE = {'S': R + 'fixtures/t1_segmented.json', 'M': R + 'fixtures/t1_missing.json', 'B': R + 'graph/brightline.rl'}
HB = {k: R + f'blind/heldout/fixtures/{k}.json' for k in ('S', 'B', 'M', 'BH', 'BV')}


def model(path):
    conn, _ = cli.load_baseline(path)
    try:
        return V.Model.from_conn(conn)
    finally:
        conn.close()


def after(m, ops):
    norm, problems, _ = V._normalize(ops)
    if problems:
        return None
    m1 = m.copy()
    for o in norm:
        V._apply_model(m1, o)
    return m1


def compose_pairs(txt):
    import itertools
    c = yaml.safe_load(txt) or {}
    by = {}
    for svc, spec in c.get('services', {}).items():
        for n in (spec.get('networks') or []):
            by.setdefault(n, []).append(svc)
    return {frozenset(p) for m in by.values() for p in itertools.combinations(sorted(m), 2)}


def states():
    models = {k: model(p) for k, p in {**BASE, **{'H' + k: p for k, p in HB.items()}}.items()}
    for k, m in models.items():
        yield f"baseline {k}", m
    for r in csv.DictReader(open(R + 'blind/expected_changes.csv')):
        yield f"case {r['case']}", after(models[r['baseline']], json.load(open(R + f"blind/cases/{r['case']}.json"))['ops'])
    for r in csv.DictReader(open(R + 'blind/heldout/expected_heldout.csv')):
        yield f"held-out {r['case']}", after(models['H' + r['baseline']], json.load(open(R + f"blind/heldout/cases/{r['case']}.json"))['ops'])
    eng = json.load(open(R + 't4/runs/live1/engine.json'))
    frozen = {**eng['final'], **eng['intermediate_b']}
    tasks = {json.load(open(p))['id']: json.load(open(p)) for p in glob.glob(R + 'blind/t4/tasks/*.json')}
    for r in csv.DictReader(open(R + 'blind/t4/expected_t4.csv')):
        t = tasks[r['task']]
        cand = [x for x in t['candidates'] if x['id'] == r['candidate']][0]
        key = r['task'] + '|' + json.dumps(yaml.safe_load(cand['compose']), sort_keys=True, separators=(',', ':'))
        if key not in frozen:
            continue
        ops = [{'op': 'add', 'rel': 'CONNECTS_TO', 'source': a, 'target': b, 'segmentation': 'none'}
               for a, b in (x.split('--') for x in r['links_added'].split(';') if '--' in x)]
        ops += [{'op': 'remove', 'rel': 'CONNECTS_TO', 'source': a, 'target': b}
                for a, b in (sorted(p) for p in compose_pairs(t['head_compose']) - compose_pairs(cand['compose']))]
        yield f"T4 {r['task']} {r['candidate']}", after(models['B'], ops)
    yield "Brightline demo change", after(models['B'], json.load(open(R + 'changes/bi_to_orders.json'))['ops'])
    # No shipped fixture records a security service (SECURES), so R3 is exercised synthetically: each system that
    # Brightline leaves outside the known scope (unresolved or out) in turn becomes a security-service provider to a CDE system.
    b = models['B']
    py = V.classes(b)
    cde = sorted(n for n, k in py.items() if k == 'CDE')
    for i, n in enumerate(sorted(n for n, k in py.items() if k in ('OUT', 'UNRESOLVED'))):
        m1 = b.copy()
        m1.secures.append((n, cde[i % len(cde)]))
        yield f"synthetic R3: {n} secures {cde[i % len(cde)]}", m1
    try:
        from experiments.w3_gke import run as W3
        import tempfile
        d = tempfile.mkdtemp(prefix='scopemoat-parity-')
        for name, oti in W3.VARIANTS:
            p = os.path.join(d, name + '.rl')
            W3.build(p, oti)
            c = __import__('relate').connect(p, read_only=True)
            try:
                yield f"W3 {name}", V.Model.from_conn(c)
            finally:
                c.close()
    except ImportError:
        pass


def main():
    same = diff = skipped = guard = 0
    for name, m in states():
        if m is None:
            skipped += 1
            continue
        py = V.classes(m)
        try:
            rq = RC.classes(m, V.scope_of(m, True))
        except RC.Unavailable:
            guard += 1
            print(f"GUARD  {name}: transit search above the guard (the gate holds such states for review)")
            continue
        if py == rq:
            same += 1
        else:
            diff += 1
            print(f"DIFF   {name}: " + ", ".join(f"{n} python={py[n]} relate={rq[n]}" for n in sorted(py) if py[n] != rq[n]))
    print(f"states identical: {same}; different: {diff}; above guard: {guard}; skipped (invalid change): {skipped}")
    return 0 if diff == 0 and guard == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
