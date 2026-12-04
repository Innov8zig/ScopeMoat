// node explorer/classes_parity.mjs : runs the Cypher implementation of the scoping rules in Relate's
// WebAssembly build (the file scope.html loads) on every exported state, and compares every in-scope class
// with the shipped Python rules. Exit 0 only if every state matches.
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { initSync, RelateDb } from "./vendor/relate-wasm-1.4.0/relate.js";
import { computeScope, compare } from "./relate_classes.js";

const here = dirname(fileURLToPath(import.meta.url));
const wasm = readFileSync(join(here, "vendor/relate-wasm-1.4.0/relate_bg.wasm"));
initSync({ module: wasm });
const raw = readFileSync(join(here, "data/classes.json"));
const data = JSON.parse(raw);
console.log(`relate-wasm 1.4.0 (sha256 ${createHash("sha256").update(wasm).digest("hex").slice(0, 12)}); ` +
            `classes.json sha256 ${createHash("sha256").update(raw).digest("hex").slice(0, 12)}`);
let ok = 0;
for (const s of data.states) {
  const r = computeScope(RelateDb, data.plan, s.inputs);
  const diffs = compare(r.classes, s.python);
  const inScope = Object.values(r.classes).filter(Boolean).length;
  if (!diffs.length) ok++;
  console.log(`${diffs.length ? "[FAIL]" : "[PASS]"} ${s.id}: ${inScope} systems in scope computed in the browser build in ` +
              `${r.ms.toFixed(1)} ms; ${diffs.length} differences from the Python rules`);
  for (const d of diffs) console.log(`  ${d.system}: relate ${d.relate}, python ${d.python}`);
}
console.log(`Scope parity: ${ok}/${data.states.length} states identical to the Python rules`);
process.exit(ok === data.states.length ? 0 : 1);
