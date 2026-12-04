"""The facts every arm gets: the baseline and the proposed change as written, never a derived path or verdict.

Rows are the per-direction link evidence the gate's own query reads (scopemoat/reach.evidence), for the
baseline with the proposed change applied exactly as written (a proposed segmentation is shown as proposed;
whether a claim counts is for the policy text to say). Rows the change adds or widens carry
added_by_change = yes. Systems carry zone and whether they store or process card numbers; data flows and
security services are listed as recorded.
"""
import json
import os
import tempfile

from scopemoat import cli  # noqa: F401 (installs v5 over the engine and the loader)
from scopemoat import reach
from scopemoat import rules_v5 as V

RELATE_LOAD = [
    "UNWIND $systems AS n CREATE (:System {name: n.name, zone: n.zone, handles_card_data: n.pan})",
    "UNWIND $flows AS f MATCH (a:System {name: f.s}), (b:System {name: f.t}) "
    "CREATE (a)-[:SENDS {data: f.d, added_by_change: f.added = 'yes'}]->(b)",
    "UNWIND $secures AS p MATCH (a:System {name: p.a}), (b:System {name: p.b}) CREATE (a)-[:SECURES]->(b)",
    "UNWIND $rows AS r MATCH (a:System {name: r.x}), (b:System {name: r.y}) "
    "CREATE (a)-[:REACH {segmentation: r.seg, operation: r.op, forwards_onward: r.relay, forwards_ops: r.relay_ops, added_by_change: r.added = 'yes'}]->(b)",
    "UNWIND $removed AS r MATCH (a:System {name: r.x}), (b:System {name: r.y}) "
    "CREATE (a)-[:REMOVED_REACH {segmentation: r.seg, operation: r.op}]->(b)",
]


def model(spec):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(spec, f)
        p = f.name
    try:
        conn, _ = cli.load_baseline(p)
        try:
            return V.Model.from_conn(conn)
        finally:
            conn.close()
    finally:
        os.unlink(p)


def build(spec, case):
    before = model(spec)
    after = before.copy()
    for o in case['ops']:
        V._apply_model(after, {k: v for k, v in o.items() if k not in ('from', 'relay')})
    added = [(o['source'], o['target']) for o in case['ops'] if o['op'] == 'add' and o['rel'] == 'CONNECTS_TO']
    rows = reach.evidence(after, added, before)
    # amendment 2: a row is new if the baseline has no row for that direction with the same segmentation and
    # operation (a flow the change adds creates a transfer direction too, not only an added network link)
    old = {(r['x'], r['y'], r['seg'], r['op']) for r in reach.evidence(before)}
    for r in rows:
        r['change'] = r['change'] or ((r['x'], r['y'], r['seg'], r['op']) not in old)
    new_keys = {(r['x'], r['y']) for r in rows}
    removed = [r for r in reach.evidence(before) if (r['x'], r['y']) not in new_keys]
    f0 = {(f['source'], f['target'], f['data']) for f in before.flows}
    return {
        'policy': after.policy,
        'systems': [{'name': n, 'zone': z or '', 'pan': n in after.pan} for n, z in sorted(after.zone.items())],
        'flows': [{'s': f['source'], 't': f['target'], 'd': f['data'],
                   'added': 'yes' if (f['source'], f['target'], f['data']) not in f0 else 'no'} for f in after.flows],
        'secures': [{'a': a, 'b': b} for a, b in after.secures],
        'rows': [{'x': r['x'], 'y': r['y'], 'seg': r['seg'], 'op': r['op'], 'relay': r['relay'],
                  'relay_ops': ','.join(r.get('ops') or ['any']),
                  'added': 'yes' if r['change'] else 'no'} for r in rows],
        'removed': [{'x': r['x'], 'y': r['y'], 'seg': r['seg'], 'op': r['op']} for r in removed],
        'change': case,
    }


def text(f):
    out = ["PROPOSED CHANGE (as written by its author):", f"  {f['change'].get('description', '')}"]
    for o in f['change']['ops']:
        extra = f", segmentation: {o['segmentation']}" if 'segmentation' in o else ''
        extra += f", data: {o['data']}" if 'data' in o else ''
        out.append(f"  {o['op']} {o['rel']} {o['source']} -- {o['target']}{extra}")
    out += ["", f"POLICY FOR RESTRICTED HOPS: {f['policy']}", "",
            "SYSTEMS (name | zone | stores or processes card numbers):"]
    out += [f"  {s['name']} | {s['zone']} | {'yes' if s['pan'] else 'no'}" for s in f['systems']]
    out += ["", "DATA FLOWS (source -> target | data | added by the change):"]
    out += [f"  {x['s']} -> {x['t']} | {x['d']} | {x['added']}" for x in f['flows']]
    out += ["", "SECURITY SERVICES (provider -> system):"]
    out += [f"  {x['a']} -> {x['b']}" for x in f['secures']] or ["  none recorded"]
    out += ["", "LINK EVIDENCE PER DIRECTION, with the change applied as written "
            "(from -> to | segmentation | operation | does 'from' forward traffic onward: usable/none/unrecorded | operations it forwards | added by the change):"]
    out += [f"  {r['x']} -> {r['y']} | {r['seg']} | {r['op']} | {r['relay']} | {r['relay_ops']} | {r['added']}" for r in f['rows']]
    out += ["", "LINK EVIDENCE THE CHANGE REMOVES (in the baseline, gone after the change; from -> to | segmentation | operation):"]
    out += [f"  {r['x']} -> {r['y']} | {r['seg']} | {r['op']}" for r in f['removed']] or ["  none"]
    return "\n".join(out)
