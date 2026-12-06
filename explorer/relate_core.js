// Shared by the page (index.html) and the Node parity check (parity.mjs): write one recorded Relate state
// (the whole graph the gate queried: "graph" for the path query, "class_graph" for the in-scope class queries) into a fresh in-memory Relate database and run the exact query reach.py ran.
export function loadState(RelateDb, state, which = "graph") {
  const db = new RelateDb();
  const run = (q, p) => {
    const env = JSON.parse(db.execute(q, p === undefined ? null : JSON.stringify(p)));
    if (env.error) throw new Error(`Relate: ${env.error}`);
    return env;
  };
  // The whole graph the gate's connection held when it ran its transit query: systems, links, flows,
  // security relations, the baseline node, the REACH evidence and the revision node. Labels and relationship
  // types cannot be parameters in Cypher, so each known one gets its own statement; anything else is refused.
  const g = state[which];
  const LABELS = ["Baseline", "ReachRevision", "System"], TYPES = ["CONNECTS_TO", "REACH", "SECURES", "SENDS"];
  const nodes = g.nodes.map((n, i) => ({ i, l: n.labels.join(":"), p: n.p }));
  for (const n of nodes) if (!LABELS.includes(n.l)) throw new Error(`unexpected node labels ${n.l}`);
  for (const e of g.rels) if (!TYPES.includes(e.t)) throw new Error(`unexpected relationship type ${e.t}`);
  for (const l of LABELS)
    run(`UNWIND $rows AS r CREATE (n:${l}) SET n = r.p, n._i = r.i`, { rows: nodes.filter((n) => n.l === l) });
  for (const t of TYPES)
    run(`UNWIND $rows AS r MATCH (a {_i: r.a}), (b {_i: r.b}) CREATE (a)-[e:${t}]->(b) SET e = r.p`,
        { rows: g.rels.filter((e) => e.t === t) });
  run("MATCH (n) REMOVE n._i");
  const held = run("MATCH (n) RETURN count(n) AS n").rows[0].n, links = run("MATCH ()-[e]->() RETURN count(e) AS n").rows[0].n;
  if (held !== g.nodes.length || links !== g.rels.length)
    throw new Error(`wrote ${g.nodes.length} nodes and ${g.rels.length} relationships, Relate holds ${held} and ${links}`);
  const count = run("MATCH ()-[e:REACH]->() RETURN count(e) AS n").rows[0].n;
  if (which === "graph" && count !== state.evidence.length) throw new Error(`wrote ${state.evidence.length} evidence edges, Relate holds ${count}`);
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
