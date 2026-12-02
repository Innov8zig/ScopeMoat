// node explorer/parity.mjs : runs every recorded Relate state through Relate's WebAssembly build (the file the
// page loads) and compares its rows with the rows relate-db returned in Python. Exit 0 only if all match.
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { initSync, RelateDb } from "./vendor/relate-wasm-1.4.0/relate.js";
import { runState, canon } from "./relate_core.js";

const here = dirname(fileURLToPath(import.meta.url));
const wasm = readFileSync(join(here, "vendor/relate-wasm-1.4.0/relate_bg.wasm"));
initSync({ module: wasm });
const raw = readFileSync(join(here, "data/scenarios.json"));
const data = JSON.parse(raw);
console.log(`relate-wasm 1.4.0 (sha256 ${createHash("sha256").update(wasm).digest("hex").slice(0, 12)}); ` +
            `scenarios.json sha256 ${createHash("sha256").update(raw).digest("hex").slice(0, 12)}; export commit ${data.commit}`);
let ok = 0, total = 0;
const seen = new Set();
for (const s of data.scenarios) {
  for (const name of ["baseline", "candidate"]) {
    const st = s.states[name];
    total++;
    const { rows, ms } = runState(RelateDb, st);
    const same = canon(rows) === canon(st.rows);
    if (same) ok++;
    const dup = seen.has(st.revision) ? " (same revision as an earlier state)" : "";
    seen.add(st.revision);
    console.log(`${same ? "[PASS]" : "[FAIL]"} ${s.id}/${name}: browser build ${rows.length} rows, relate-db ${st.rows.length} rows, ` +
                `${ms.toFixed(1)} ms${dup}`);
    if (!same) { console.log("  wasm:     " + canon(rows)); console.log("  recorded: " + canon(st.rows)); }
  }
}
console.log(`Parity: ${ok}/${total} states identical (${seen.size} distinct revisions)`);
process.exit(ok === total ? 0 : 1);
