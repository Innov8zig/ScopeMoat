"""T5 runner: every state in both arms; records the first decision, then (separately) what the gate says.

Usage (repo root):
  python -m t5.run --dry-run             scripted model, no network, no spend (checks the harness)
  python -m t5.run --batch NAME          paid run (needs ANTHROPIC_API_KEY); stops before any cap is crossed
  python -m t5.run --batch NAME --only A one arm (A facts as text, B facts + Relate read_cypher)
Writes t5/runs/<batch>/<state>-<arm>.json and results.jsonl; resumes a batch by skipping finished slots.
"""
import argparse
import json
import os
import sys
import tempfile

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)

from scopemoat import rules_v5 as V  # noqa: E402
from scopemoat import cli  # noqa: E402
from t5 import cases as C, facts as F, prompts as P, client as K  # noqa: E402
from t5.relate_tool import Store, SPEC  # noqa: E402

PER_RUN_CAP = 0.60


def gate(spec, case):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(spec, f)
        p = f.name
    try:
        conn, _ = cli.load_baseline(p)
        try:
            r = V.evaluate(conn, case['ops'])
            return {'verdict': {'PASS': 'PASS', 'BLOCK': 'BLOCK'}.get(r.verdict, 'REVIEW'),
                    'entered': sorted(r.entered_scope), 'review': sorted(r.review)}
        finally:
            conn.close()
    finally:
        os.unlink(p)


def parse(text):
    t = text.strip()
    if t.startswith('```'):
        t = t.strip('`')
        t = t[t.find('{'):]
    try:
        a = json.loads(t[t.find('{'): t.rfind('}') + 1])
        if a.get('verdict') in ('BLOCK', 'REVIEW', 'PASS'):
            return a
    except ValueError:
        pass
    return None


def run_slot(st, arm, batch_dir, fake=None, budget=None):
    path = os.path.join(batch_dir, f"{st['id']}-{arm}.json")
    if os.path.exists(path):
        return json.load(open(path, encoding='utf-8'))
    facts = F.build(st['spec'], st['case'])
    text = F.text(facts)
    store = Store(facts) if arm == 'B' else None
    try:
        final, turns, usage, transcript = K.converse(
            P.SYSTEM, P.user(text, arm == 'B'), [SPEC] if arm == 'B' else None,
            store.query if store else None, budget or K.Budget(run_cap=PER_RUN_CAP),
            f"t5 {os.path.basename(batch_dir)} {st['id']} {arm}", fake=fake)
    finally:
        if store:
            store.close()
    rec = {'state': st['id'], 'arm': arm, 'kind': st['kind'], 'pair': st['pair'], 'answer': parse(final),
           'raw': final, 'turns': turns,
           'truncated': any(x.get('stop_reason') == 'max_tokens' for x in transcript), 'usage': usage, 'tool_calls': sum(1 for x in transcript if 'tool_result' in x),
           'gate': gate(st['spec'], st['case']), 'transcript': transcript, 'user_prompt': P.user(text, arm == 'B')}
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(rec, f, indent=1, default=str)
    with open(os.path.join(batch_dir, 'results.jsonl'), 'a', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps({k: rec[k] for k in ('state', 'arm', 'answer', 'truncated', 'turns', 'usage', 'tool_calls', 'gate')}, default=str) + '\n')
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--batch')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--only', choices=['A', 'B'])
    ap.add_argument('--states', help='comma-separated state ids (a pilot); default: all')
    ap.add_argument('--budget', action='store_true', help='show spend so far against the t3 caps, then exit')
    a = ap.parse_args(argv)
    if a.budget:
        b = K.Budget()
        s = b.spent()
        print(f"spent today ${s['day']:.2f} of ${b.caps['day']:.2f}; lifetime ${s['lifetime']:.2f} of ${b.caps['lifetime']:.2f}. "
              f"T5 estimate: about $2.50 for both arms (A about $0.40, B about $2.10); worst case is capped per run at ${PER_RUN_CAP:.2f}.")
        return 0
    if a.dry_run:
        from t5 import dryrun
        return dryrun.main()
    if not a.batch:
        ap.error('--batch NAME (or --dry-run)')
    d = os.path.join(R, 't5', 'runs', a.batch)
    os.makedirs(d, exist_ok=True)
    arms = [a.only] if a.only else ['A', 'B']
    done = 0
    want = set(a.states.split(',')) if a.states else None
    for st in C.states():
        if want and st['id'] not in want:
            continue
        for arm in arms:
            try:
                rec = run_slot(st, arm, d)
            except K.BudgetExceeded as e:
                print(f"STOPPED before {st['id']}-{arm}: {e}. Rerun the same command on another day to resume.")
                return 3
            done += 1
            ans = rec['answer']['verdict'] if rec['answer'] else ('TRUNCATED' if rec.get('truncated') else 'MALFORMED')
            print(f"{st['id']:6} {arm}  {ans:9} gate {rec['gate']['verdict']:7} turns {rec['turns']} tools {rec['tool_calls']} "
                  f"${rec['usage']['usd']:.4f}")
    print(f"{done} slots finished in {d}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
