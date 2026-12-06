// node explorer/same_graph.mjs OUT.json : loads every exported state with the page's own loadState into Relate's
// WebAssembly build and dumps the whole graph it then holds. Called by python -m explorer.same_graph.
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { initSync, RelateDb } from "./vendor/relate-wasm-1.4.0/relate.js";
import { loadState } from "./relate_core.js";

const here = dirname(fileURLToPath(import.meta.url));
initSync({ module: readFileSync(join(here, "vendor/relate-wasm-1.4.0/relate_bg.wasm")) });
const data = JSON.parse(readFileSync(join(here, "data/scenarios.json")));
const NODES = "MATCH (n) RETURN labels(n) AS l, properties(n) AS p";
const RELS = "MATCH (a)-[r]->(b) RETURN labels(a) AS al, properties(a) AS ap, type(r) AS t, properties(r) AS p, " +
             "labels(b) AS bl, properties(b) AS bp";
const out = {};
for (const s of data.scenarios) for (const st of ["baseline", "candidate"]) {
  for (const which of ["graph", "class_graph"]) {
    const { run } = loadState(RelateDb, s.states[st], which);
    out[`${s.id}/${st}/${which}`] = { nodes: run(NODES).rows, rels: run(RELS).rows };
  }
}
writeFileSync(process.argv[2], JSON.stringify(out));
