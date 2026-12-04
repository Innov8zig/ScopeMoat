import init, { RelateDb } from "./vendor/relate-wasm-1.4.0/relate.js";
import { computeScope, compare } from "./relate_classes.js";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const cls = (k) => k === "CDE" ? "CDE" : k === "other in scope" ? "other" : k === "unresolved" ? "unres" : "";
let data;

function show(id) {
  const s = data.states.find((x) => x.id === id);
  document.querySelectorAll(".tab").forEach((t) => t.setAttribute("aria-selected", t.dataset.id === id));
  const r = computeScope(RelateDb, data.plan, s.inputs);
  const diffs = compare(r.classes, s.python);
  const inScope = Object.values(r.classes).filter(Boolean).length;
  $("summary").innerHTML = (diffs.length ? `<span class="bad">${diffs.length} differences from the Python rules.</span>`
    : `<span class="ok">Identical to the Python rules.</span>`) +
    ` Relate placed ${inScope} of ${s.inputs.systems.length} systems in scope, in ${r.ms.toFixed(0)} ms in this tab.`;
  $("source").textContent = `${s.title}. Source: ${s.source}. Policy for restricted hops: ${s.inputs.policy}.`;
  $("steps").innerHTML = r.steps.map((st) => `<p><b>${esc(st.rule)}</b> ${esc(st.label)}: ` +
    (st.found.length ? esc(st.found.join(", ")) : '<span class="note">none</span>') + "</p>" +
    (st.paths && st.found.length ? `<details><summary class="note">paths</summary><pre>${esc(Object.entries(st.paths).map(([n, p]) => n + ": " + p.join(" -> ")).join("\n"))}</pre></details>` : "")).join("");
  $("table").innerHTML = "<table><tr><th>system</th><th>zone</th><th>Relate, in this tab</th><th>Python rules</th><th></th></tr>" +
    s.inputs.systems.map((x) => {
      const rel = r.classes[x.name] || "not in scope on recorded facts";
      const py = s.python[x.name];
      const same = !diffs.some((d) => d.system === x.name);
      return `<tr><td>${esc(x.name)}</td><td>${esc(x.zone)}</td><td class="${cls(r.classes[x.name])}">${esc(rel)}</td>` +
             `<td class="${cls(py)}">${esc(py)}</td><td>${same ? '<span class="ok">match</span>' : '<span class="bad">differs</span>'}</td></tr>`;
    }).join("") + "</table>";
}

function queries() {
  const p = data.plan;
  const items = [["Load (systems, flows, security services, REACH evidence)", p.load.map((l) => l.query).join("\n\n")],
    ["R1", p.r1], ["R1S/R2", p.open_to_chd], ["R2C", p.r2c], ["R3", p.r3], ["Mark the CDE", p.mark_cde], ["R4/R4R (the commit gate's own query)", p.path]];
  $("queries").innerHTML = items.map(([t, q]) => `<details><summary>${esc(t)}</summary><pre>${esc(q.trim())}</pre></details>`).join("");
}

async function main() {
  try {
    await init({ module_or_path: new URL("./vendor/relate-wasm-1.4.0/relate_bg.wasm", import.meta.url) });
    data = await (await fetch(new URL("./data/classes.json", import.meta.url))).json();
  } catch (e) {
    $("provenance").innerHTML = `<span class="bad">Could not start Relate in this browser: ${esc(e.message)}.</span> Open this page over http(s), not as a local file.`;
    return;
  }
  $("provenance").textContent = `Relate WebAssembly 1.4.0 loaded; ${data.states.length} states. Every class below is computed now, in this tab.`;
  $("tabs").innerHTML = data.states.map((s) => `<button class="tab" role="tab" data-id="${s.id}">${esc(s.title)}</button>`).join("");
  document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => show(t.dataset.id)));
  queries();
  show(data.states[0].id);
}
main();
