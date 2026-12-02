// Shared by the page (index.html) and the Node parity check (parity.mjs): write one recorded Relate state
// into a fresh in-memory Relate database and run the exact query reach.py ran. No other logic.
export function loadState(RelateDb, state) {
  const db = new RelateDb();
  const run = (q, p) => {
    const env = JSON.parse(db.execute(q, p === undefined ? null : JSON.stringify(p)));
    if (env.error) throw new Error(`Relate: ${env.error}`);
    return env;
  };
  run("UNWIND $names AS n CREATE (:System {name: n, reach_cde: n IN $cde})",
      { names: state.systems, cde: state.cde });
  run("UNWIND $rows AS r MATCH (a:System {name: r.x}), (b:System {name: r.y}) " +
      "CREATE (a)-[:REACH {rid: r.rid, seg: r.seg, op: r.op, relay: r.relay, ops: r.ops, change: r.change}]->(b)",
      { rows: state.evidence });
  const count = run("MATCH ()-[e:REACH]->() RETURN count(e) AS n").rows[0].n;
  if (count !== state.evidence.length) throw new Error(`wrote ${state.evidence.length} evidence edges, Relate holds ${count}`);
  return { db, run };
}

export function runState(RelateDb, state) {
  const { db, run } = loadState(RelateDb, state);
  const t0 = performance.now();
  const env = run(state.query, state.params);
  const ms = performance.now() - t0;
  return { db, run, rows: env.rows, ms };
}

export function canon(rows) {
  const sortKeys = (v) => Array.isArray(v) ? v.map(sortKeys)
    : (v && typeof v === "object") ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, sortKeys(v[k])])) : v;
  return JSON.stringify(sortKeys(rows));
}
