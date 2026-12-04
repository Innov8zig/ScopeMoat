"""T5 secondary metrics S1 and S2 (no model calls, no spend).

S1: Relate audits every decisive fact an answer cites.
S2: three columns on every keyed state: Claude alone (A), Claude with a raw Relate graph (B), and ScopeMoat's own
gate (Relate supplies its onward routes; Python applies the policy), split into development cases (C), held-out
cases (H) and twin states (P): exact verdict and false PASS (the key says BLOCK or REVIEW, the answer says PASS).

Usage (repo root): python -m t5.audit NAME   -> prints the table and writes t5/runs/NAME/audit.json

Each answer lists decisive_facts. Every "x -> y" claim in them (x and y both systems in the facts) is checked
with Cypher against a Relate store holding exactly the facts that arm saw:
  supported    a REACH, REMOVED_REACH or SENDS relationship x -> y exists, and any segmentation the claim
               states right after the pair (validated, restricted, none, missing) matches the REACH row
  misquoted    the relationship exists but the stated segmentation differs
  unsupported  no relationship x -> y exists in the facts
A decisive fact with no checkable "x -> y" pair counts as unparsed. Rules fixed in t5/README.md (S1) before
any twin state of fri4 ran. Same checker, same store, both arms.
"""
import json
import os
import re
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)

from t5 import cases as C, facts as F  # noqa: E402
from t5.relate_tool import Store  # noqa: E402

PAIR = re.compile(r'([A-Za-z0-9][A-Za-z0-9_.-]*)\s*->\s*([A-Za-z0-9][A-Za-z0-9_.-]*)')
SEG = re.compile(r'^\s*(?:[:|,]\s*|\(?\s*segmentation:?\s*)(validated|restricted|none|missing)\b', re.I)

Q_REACH = "MATCH (a:System {name: $x})-[r:REACH]->(b:System {name: $y}) RETURN r.segmentation AS seg"
Q_OTHER = ("MATCH (a:System {name: $x})-[r]->(b:System {name: $y}) "
           "WHERE type(r) IN ['REMOVED_REACH', 'SENDS', 'SECURES'] RETURN type(r) AS t")


def claims(fact, names):
    out = []
    for m in PAIR.finditer(fact):
        x, y = m.group(1).strip('.'), m.group(2).strip('.')
        if x in names and y in names:
            s = SEG.match(fact[m.end():])
            out.append((x, y, s.group(1).lower() if s else None))
    return out


def check(store, x, y, seg):
    rows = list(store.conn.execute(Q_REACH, {"x": x, "y": y}))
    if rows:
        have = {r["seg"] for r in rows}
        return "supported" if seg is None or seg in have else "misquoted"
    return "supported" if list(store.conn.execute(Q_OTHER, {"x": x, "y": y})) else "unsupported"


def audit(batch):
    d = os.path.join(R, 't5', 'runs', batch)
    states = {s['id']: s for s in C.states()}
    per = []
    for fn in sorted(os.listdir(d)):
        if not fn.endswith('.json') or '-' not in fn or fn in ('report.json', 'audit.json'):
            continue
        rec = json.load(open(os.path.join(d, fn), encoding='utf-8'))
        st = states[rec['state']]
        facts = F.build(st['spec'], st['case'])
        names = {s['name'] for s in facts['systems']}
        row = {'state': rec['state'], 'arm': rec['arm'], 'tool_calls': rec.get('tool_calls', 0),
               'supported': 0, 'misquoted': 0, 'unsupported': 0, 'unparsed': 0, 'bad': []}
        ans = rec.get('answer') or {}
        store = Store(facts)
        try:
            for fact in ans.get('decisive_facts') or []:
                cs = claims(str(fact), names)
                if not cs:
                    row['unparsed'] += 1
                for x, y, seg in cs:
                    k = check(store, x, y, seg)
                    row[k] += 1
                    if k != 'supported':
                        row['bad'].append(f"{k}: {x} -> {y}" + (f" ({seg})" if seg else ''))
        finally:
            store.close()
        per.append(row)
    tot = {}
    for arm in ('A', 'B'):
        rs = [r for r in per if r['arm'] == arm]
        n = sum(r['supported'] + r['misquoted'] + r['unsupported'] for r in rs)
        tot[arm] = {'answers': len(rs), 'claims': n,
                    **{k: sum(r[k] for r in rs) for k in ('supported', 'misquoted', 'unsupported', 'unparsed')},
                    'answers_with_a_bad_claim': sum(1 for r in rs if r['bad'])}
    return per, tot


def three_way(batch):
    from t5 import score as S
    K = S.keys()
    d = os.path.join(R, 't5', 'runs', batch)
    recs = {}
    for fn in os.listdir(d):
        if fn.endswith('.json') and '-' in fn and fn not in ('report.json', 'audit.json'):
            r = json.load(open(os.path.join(d, fn), encoding='utf-8'))
            recs[(r['state'], r['arm'])] = r
    out = {}
    for grp in ('C', 'H', 'P'):
        sids = sorted({s for s, _ in recs if s[0] == grp and s in K and (s, 'A') in recs and (s, 'B') in recs})
        row = {'states': len(sids)}
        for col, get in (('A', lambda s: (recs[(s, 'A')]['answer'] or {}).get('verdict')),
                         ('B', lambda s: (recs[(s, 'B')]['answer'] or {}).get('verdict')),
                         ('gate', lambda s: recs[(s, 'A')]['gate']['verdict'])):
            v = {s: get(s) for s in sids}
            row[col] = {'exact': sum(1 for s in sids if v[s] == K[s]['verdict']),
                        'false_pass': sum(1 for s in sids if K[s]['verdict'] != 'PASS' and v[s] == 'PASS')}
        out[grp] = row
    return out


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    per, tot = audit(sys.argv[1])
    lab = [('answers', 'Answers audited'), ('claims', 'Checkable x -> y claims'), ('supported', 'Supported by the graph'),
           ('misquoted', 'Misquoted segmentation'), ('unsupported', 'No such relationship'),
           ('answers_with_a_bad_claim', 'Answers with any bad claim'), ('unparsed', 'Decisive facts with no pair')]
    print(f"T5 S1 audit ({sys.argv[1]}): Relate checks every cited fact\n")
    print(f"{'':44}{'A facts as text':>16}{'B + Relate tool':>17}")
    for k, t in lab:
        print(f"{t:44}{tot['A'][k]:>16}{tot['B'][k]:>17}")
    for r in per:
        for b in r['bad']:
            print(f"  {r['state']}-{r['arm']}: {b}")
    tw = three_way(sys.argv[1])
    print(f"\nT5 S2: verdicts against the key (exact / false PASS)\n")
    print(f"{'':30}{'states':>7}{'Claude alone':>15}{'+ raw Relate':>15}{'ScopeMoat gate':>16}")
    for grp, t in (('C', 'Development cases'), ('H', 'Held-out cases'), ('P', 'Twin states')):
        r = tw[grp]
        if r['states']:
            cell = lambda c: f"{r[c]['exact']} / {r[c]['false_pass']}"
            print(f"{t:30}{r['states']:>7}{cell('A'):>15}{cell('B'):>15}{cell('gate'):>16}")
    with open(os.path.join(R, 't5', 'runs', sys.argv[1], 'audit.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'totals': tot, 'answers': per, 'three_way': tw}, f, indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main())
