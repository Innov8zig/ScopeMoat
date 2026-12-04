"""T5 dry run: the real harness (facts, prompts, Relate tool, tool loop, parsing, gate, scoring) with a scripted
model. No network, no key, no spend. Exit 0 only if every check passes."""
import json
import os
import shutil
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
from t5 import cases as C, run as RUN, score as S  # noqa: E402


class Fake:
    def __init__(self):
        self.calls = []

    def __call__(self, body):
        self.calls.append(body)
        msgs = body['messages']
        if body.get('tools') and len(msgs) == 1:
            return {'stop_reason': 'tool_use', 'usage': {'input_tokens': 1, 'output_tokens': 1}, 'content': [
                {'type': 'tool_use', 'id': 't1', 'name': 'read_cypher', 'input': {'query':
                 "MATCH p = (s:System)-[:REACH {added_by_change: true}]->(t:System) RETURN s.name AS s, t.name AS t LIMIT 5"}}]}
        return {'stop_reason': 'end_turn', 'usage': {'input_tokens': 1, 'output_tokens': 1}, 'content': [
            {'type': 'text', 'text': json.dumps({'verdict': 'REVIEW', 'enters_cde': [], 'enters_other': [], 'review': [],
                                                 'decisive_facts': ['x -> y'], 'reason': 'scripted'})}]}


def main():
    checks = []
    d = os.path.join(R, 't5', 'runs', '_dryrun')
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    fake = Fake()
    states = list(C.states())
    recs = [RUN.run_slot(st, arm, d, fake=fake, budget=RUN.K.Budget(run_cap=1.0, ledger=os.path.join(d, 'ledger.json')))
            for st in states for arm in ('A', 'B')]
    checks.append(('D1 every state ran in both arms', len(recs) == 2 * len(states)))
    checks.append(('D2 every answer parsed', all(r['answer'] for r in recs)))
    checks.append(('D3 arm B called Relate and got rows, arm A never had the tool',
                   all(r['tool_calls'] == 1 for r in recs if r['arm'] == 'B') and all(r['tool_calls'] == 0 for r in recs if r['arm'] == 'A')
                   and all('"rows"' in next(x['tool_result'] for x in r['transcript'] if 'tool_result' in x) for r in recs if r['arm'] == 'B')))
    tool_out = next(x['tool_result'] for x in recs[1]['transcript'] if 'tool_result' in x)  # state 0, arm B
    checks.append(('D4 the Relate tool answers from the facts (the change\'s added link is in its rows)',
                   all(o['source'] in tool_out or o['target'] in tool_out for o in states[0]['case']['ops'] if o.get('rel') == 'CONNECTS_TO' and o['op'] == 'add')))
    from t5.relate_tool import Store
    from t5 import facts as F
    st = Store(F.build(states[0]['spec'], states[0]['case']))
    w = st.query("CREATE (:System {name: 'x'}) RETURN 1")
    st.close()
    checks.append(('D5 the Relate tool refuses writes', '"error"' in w))
    # no frozen answer text reaches a prompt
    notes = [row['notes'] for _, (_, _, row) in C.frozen().items() if row.get('notes')]
    leak = [n[:30] for n in notes for c in fake.calls if n[:40] in json.dumps(c)]
    checks.append(('D6 no frozen-key note appears in any prompt', not leak))
    checks.append(('D7 same system prompt for every call', len({c['system'] for c in fake.calls}) == 1))
    a_users = {r['state']: r['user_prompt'] for r in recs if r['arm'] == 'A'}
    b_users = {r['state']: r['user_prompt'] for r in recs if r['arm'] == 'B'}
    checks.append(('D8 arms get identical facts (B only adds the tool note)', all(b_users[k].endswith(a_users[k]) for k in a_users)))
    gates = {r['state']: r['gate']['verdict'] for r in recs}
    checks.append(('D9 the gate is recorded separately for every state', len(gates) == len(states)))
    checks.append(('D10 twins differ from their base in the facts',
                   all(a_users[p + 'b'] != a_users[(p + 'a') if b == 'demo' else b] for p, b, *_ in C.PAIRS)))
    # a reply cut off at the output cap must be recorded as truncated, not silently as malformed
    from t5 import client as K2
    cut = lambda body: {'stop_reason': 'max_tokens', 'usage': {'input_tokens': 1, 'output_tokens': 1},
                        'content': [{'type': 'text', 'text': '{"verdict": "BLO'}]}
    d2 = os.path.join(d, 'cut')
    os.makedirs(d2)
    rc_cut = RUN.run_slot(states[0], 'A', d2, fake=cut, budget=RUN.K.Budget(run_cap=1.0, ledger=os.path.join(d, 'ledger.json')))
    checks.append(('D12 a reply cut off at the output cap is recorded as truncated', rc_cut['truncated'] and not rc_cut['answer']))
    from t5 import prompts as _P
    checks.append(('D17 prompt defines CDE membership (C1a, C1b, C1c) and the C6b default (amendment 5)',
                   all(k in _P.SYSTEM for k in ('C1b, C1c:', 'This does not chain', 'Restricted hops (C6b)', 'it is narrowed, not blocked'))))
    checks.append(('D13 output cap is 12000 tokens (amendment 5; was 4096)', K2.MAX_TOKENS == 12000))
    f02 = F.build(*next((x['spec'], x['case']) for x in states if x['id'] == 'C02'))
    checks.append(('D14 a flow the change adds shows its transfer direction as added by the change (amendment 2)',
                   any(r['x'] == 'token-vault' and r['y'] == 'crm' and r['added'] == 'yes' for r in f02['rows'])))
    rem = [x for x in states if any(o['op'] == 'remove' and o['rel'] == 'CONNECTS_TO' for o in x['case']['ops'])]
    checks.append(('D15 link evidence a change removes is listed for every removal case (amendment 2)',
                   all(F.build(x['spec'], x['case'])['removed'] or x['id'] in ('C12', 'H04') for x in rem)))  # C12, H04: same zone, reach stays
    import time
    st3 = Store(F.build(states[0]['spec'], states[0]['case']))
    t0 = time.time()
    boom = st3.query('MATCH p=(a:System)-[:REACH]->{1,8}(c:System {handles_card_data: true}) RETURN count(p) AS n')
    took = time.time() - t0
    st3.close()
    checks.append((f'D16 an exploding path query is cancelled with advice, not hung (amendment 3; {took:.0f} s)',
                   '"error"' in boom and 'named system' in boom and took < 30))
    rc = S.main('_dryrun')
    checks.append(('D11 scorer runs', rc == 0 and os.path.exists(os.path.join(d, 'report.json'))))
    fails = 0
    for name, ok in checks:
        print(('[PASS] ' if ok else '[FAIL] ') + name)
        fails += not ok
    print(f"T5 dry run: {len(checks)} checks, {fails} failed; {len(fake.calls)} scripted calls; gate verdicts: "
          + json.dumps({k: gates[k] for k in sorted(gates) if k.startswith('P')}))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
