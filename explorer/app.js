import init, { RelateDb } from "./vendor/relate-wasm-1.4.0/relate.js";
import { loadState, runState, canon } from "./relate_core.js";

const ZONES = ["office", "marketing", "analytics", "store", "corp", "app", "dmz", "cde"];
const ZONE_LABEL = { office: "office", marketing: "marketing", analytics: "analytics", store: "stores", corp: "corporate IT",
                     app: "applications", dmz: "DMZ", cde: "CDE" };
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const engineHash = () => ((data.engine || "").match(/sha256 ([0-9a-f]{12})/) || [, "unknown"])[1];
const TAB = { proposal: "1. Proposed change", repair: "2. Agent's repair", review: "3. Missing evidence (segmented variant)" };

let data, current, live = null, liveClass = null;

function verdictClass(v) { return v.startsWith("BLOCK") ? "BLOCK" : v.startsWith("PASS") ? "PASS" : "REVIEW"; }

function layout(systems) {
  const pos = {};
  ZONES.forEach((z, i) => {
    const names = systems.filter((s) => s.zone === z).map((s) => s.name).sort();
    names.forEach((n, j) => { pos[n] = { x: 62 + i * 125, y: 70 + j * 54 + (8 - names.length) * 14 }; });
  });
  return pos;
}

function addedPairs(s) {
  const pairs = new Map();
  for (const e of s.states.candidate.evidence) if (e.change) pairs.set(e.change.join("|"), e.change);
  return [...pairs.values()];
}

function highlight(s) {
  if (s.new.length) {
    const rows = s.states.candidate.rows.filter((r) => s.new.includes(r.system));
    return { kind: "relate", paths: rows.map((r) => r.path) };
  }
  if (s.id === "review") {
    const line = s.output.find((l) => l.includes("[RD] bi-dashboards"));
    const m = line && line.match(/\(([a-z0-9-]+(?: -> [a-z0-9-]+)+)\)/);
    return { kind: "review", paths: m ? [m[1].split(" -> ")] : [] };
  }
  return { kind: "none", paths: [] };
}

function drawGraph(s) {
  const g = s.graph, pos = layout(g.systems), svg = $("graph");
  const hl = highlight(s);
  const onPath = new Set(hl.paths.flat());
  const cats = s.after;
  let out = "";
  ZONES.forEach((z, i) => {
    const x = 62 + i * 125;
    out += `<rect x="${x - 58}" y="16" width="116" height="494" rx="8" fill="${z === "cde" ? "#fdf1ec" : "#f4f5f7"}"/>`;
    out += `<text x="${x}" y="34" text-anchor="middle" style="font-weight:600;fill:#5b6470">${esc(ZONE_LABEL[z])}</text>`;
  });
  const seen = new Set();
  for (const l of g.links) {
    const a = pos[l.a], b = pos[l.b];
    if (!a || !b) continue;
    seen.add([l.a, l.b].sort().join("|"));
    const style = l.seg === "none" ? 'stroke="#9aa3ad"' : l.seg === "restricted" ? 'stroke="#9aa3ad" stroke-dasharray="5 4"'
      : 'stroke="#e4e7ec" stroke-dasharray="2 4"';
    out += `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" ${style} stroke-width="1.3"/>`;
  }
  for (const [a0, b0] of addedPairs(s)) {
    const a = pos[a0], b = pos[b0];
    if (a && b) out += `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="var(--add)" stroke-width="2.5" stroke-dasharray="7 5"/>`;
  }
  for (const p of hl.paths) {
    const pts = p.map((n) => pos[n]).filter(Boolean).map((q) => `${q.x},${q.y}`).join(" ");
    const color = hl.kind === "review" ? "var(--review)" : "var(--path)";
    out += `<polyline points="${pts}" fill="none" stroke="${color}" stroke-width="4.5" stroke-linejoin="round" opacity=".85" marker-end="url(#arr)"/>`;
  }
  for (const sys of g.systems) {
    const q = pos[sys.name]; if (!q) continue;
    const cat = cats[sys.name];
    const fill = cat === "CDE" ? "#fbe2d8" : cat ? "#fff4d6" : "#ffffff";
    const stroke = onPath.has(sys.name) ? (hl.kind === "review" ? "var(--review)" : "var(--path)") : cat === "CDE" ? "#c4553a" : "#8a939e";
    out += `<g class="sys" data-name="${esc(sys.name)}" style="cursor:pointer"><rect x="${q.x - 54}" y="${q.y - 14}" width="108" height="28" rx="6" fill="${fill}" stroke="${stroke}" stroke-width="${onPath.has(sys.name) ? 2.5 : 1}"/>` +
           `<text x="${q.x}" y="${q.y + 4}" text-anchor="middle">${esc(sys.name)}</text><title>${esc(sys.name)}: ${esc(sys.role || "")}; ${cat ? "in scope (" + cat + ")" : "out of scope"} after the change</title></g>`;
  }
  svg.innerHTML = `<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="${hl.kind === "review" ? "#b54708" : "#d92d20"}"/></marker></defs>` + out;
  svg.querySelectorAll("g.sys").forEach((el) => el.addEventListener("click", () => explore(el.dataset.name)));
  const pl = $("pathline");
  if (hl.kind === "relate") pl.innerHTML = hl.paths.map((p) => `<p><b style="color:var(--path)">Relate path:</b> ${esc(p.join(" -> "))} <span class="note">(new with this change; red dashed = the link it added)</span></p>`).join("");
  else if (hl.kind === "review") pl.innerHTML = `<p><b style="color:var(--review)">Route held for review:</b> ${esc(hl.paths[0]?.join(" -> ") || "")} <span class="note">(named by the engine's unknown-facts search in Python; on recorded facts Relate finds no path, and the forwarding facts on this route are not recorded)</span></p>`;
  else pl.innerHTML = `<p class="note">No new path to the CDE: Relate returns the same ${s.states.candidate.rows.length} systems before and after this change.</p>`;
}

function show(id) {
  current = data.scenarios.find((s) => s.id === id);
  live = null; liveClass = null;
  document.querySelectorAll(".tab").forEach((t) => t.setAttribute("aria-selected", t.dataset.id === id));
  const v = current.output.find((l) => l.startsWith("VERDICT:")) || current.verdict;
  $("verdict").innerHTML = `${esc(v.replace(/^VERDICT:\s*/, ""))}`;
  $("verdict").style.color = { BLOCK: "var(--block)", PASS: "var(--pass)", REVIEW: "var(--review)" }[verdictClass(current.verdict)];
  $("output").textContent = current.output.filter((l) => !l.startsWith("Coverage:")).join("\n");
  $("cmd").textContent = `Recorded from: ${current.command} (engine ${engineHash()}).`;
  $("query").textContent = current.states.candidate.query;
  $("params").textContent = "params: " + JSON.stringify(current.states.candidate.params);
  $("runout").innerHTML = ""; $("cyout").innerHTML = ""; $("sysout").textContent = "Click a system in the picture."; $("sysTitle").textContent = "Explore a system";
  drawGraph(current);
  runBoth();
}

function rowsTable(rows, newSet) {
  if (!rows.length) return '<p class="note">No rows: on recorded facts, no system outside the directly scoped set reaches the CDE through other systems.</p>';
  return "<table><tr><th>system</th><th>path</th><th>evidence</th></tr>" + rows.map((r) =>
    `<tr class="${newSet && newSet.has(r.system) ? "new" : ""}"><td>${esc(r.system)}</td><td>${esc(r.path.join(" -> "))}</td><td>${esc(r.evidence.join(", "))}</td></tr>`).join("") + "</table>";
}

function runBoth() {
  const s = current, res = {};
  for (const name of ["baseline", "candidate"]) {
    const r = runState(RelateDb, s.states[name]);
    res[name] = { ...r, same: canon(r.rows) === canon(s.states[name].rows) };
  }
  live = res.candidate;
  const before = new Set(res.baseline.rows.map((r) => r.system));
  const fresh = new Set(res.candidate.rows.map((r) => r.system).filter((n) => !before.has(n)));
  const okAll = res.baseline.same && res.candidate.same;
  $("runout").innerHTML =
    `<p>${okAll ? '<span class="ok">Identical to the engine.</span>' : '<span class="bad">Different from the engine.</span>'} ` +
    `Baseline: ${res.baseline.rows.length} rows in ${res.baseline.ms.toFixed(1)} ms; with the change: ${res.candidate.rows.length} rows in ${res.candidate.ms.toFixed(1)} ms. ` +
    `New with this change: ${fresh.size ? [...fresh].map(esc).join(", ") : "none"}.</p>` +
    `<div class="label">With the change (new rows shaded)</div>` + rowsTable(res.candidate.rows, fresh) +
    `<details><summary class="note">Baseline rows</summary>${rowsTable(res.baseline.rows)}</details>`;
}

function ensureLive() { if (!live) live = loadState(RelateDb, current.states.candidate); return live; }

function explore(name) {
  const { run } = ensureLive();
  const out = run("MATCH (s:System {name: $n})-[r:REACH]->(t:System) RETURN t.name AS to, r.seg AS seg, r.relay AS forwards, r.change AS change ORDER BY to", { n: name });
  const inn = run("MATCH (t:System)-[r:REACH]->(s:System {name: $n}) RETURN count(r) AS n", { n: name }).rows[0].n;
  const sys = current.graph.systems.find((x) => x.name === name) || {};
  const cat = current.after[name];
  $("sysTitle").textContent = name;
  $("sysout").innerHTML = `<p>${esc(sys.role || "")}; zone ${esc(sys.zone)}; ${cat ? "in scope (" + esc(cat) + ")" : "out of scope"} after the change. ${inn} systems have REACH evidence toward ${esc(name)}.</p>` +
    (out.rows.length ? `<table><tr><th>REACH from ${esc(name)} to</th><th>segmentation (validated = blocked)</th><th>forwards traffic on</th></tr>` + out.rows.map((r) =>
      `<tr class="${r.change ? "new" : ""}"><td>${esc(r.to)}</td><td>${esc(r.seg)}</td><td>${esc(r.forwards)}</td></tr>`).join("") + "</table>" : "<p>No outgoing reach evidence.</p>") +
    `<p class="note">Answered by Relate in this tab. Shaded rows were added by the change; the gate's query only follows segmentation none or restricted.</p>`;
}

function runCypher() {
  const classes = $("cygraph").value === "classes";
  if (classes && !liveClass) liveClass = loadState(RelateDb, current.states.candidate, "class_graph");
  const { db } = classes ? liveClass : ensureLive();
  let env;
  try { env = JSON.parse(db.execute($("cypher").value, null)); } catch (e) { $("cyout").innerHTML = `<p class="bad">${esc(e.message)}</p>`; if (classes) liveClass = null; else live = null; return; }
  if (env.error) { $("cyout").innerHTML = `<p class="bad">${esc(env.error)}</p>`; return; }
  const cols = env.columns;
  $("cyout").innerHTML = `<p class="note">${env.rows.length} rows, ${env.elapsed_ms.toFixed(1)} ms</p><table><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr>` +
    env.rows.slice(0, 200).map((r) => `<tr>${cols.map((c) => `<td>${esc(JSON.stringify(r[c]))}</td>`).join("")}</tr>`).join("") + "</table>";
}

async function main() {
  try {
    await init({ module_or_path: new URL("./vendor/relate-wasm-1.4.0/relate_bg.wasm", import.meta.url) });
    data = await (await fetch(new URL("./data/scenarios.json", import.meta.url))).json();
  } catch (e) {
    $("provenance").innerHTML = `<span class="bad">Could not start Relate in this browser: ${esc(e.message)}.</span> Open this page over http(s) (for example GitHub Pages, or <code>python -m http.server</code> in the repo and visit /explorer/), not as a local file.`;
    return;
  }
  $("provenance").textContent = `Relate WebAssembly 1.4.0 loaded. Scenarios exported from the engine with rules sha256 ${engineHash()} (python -m explorer.build_export --check confirms they match the engine at any checkout); store sha256 ${data.store_sha256.slice(0, 12)}; engine ${data.engine}.`;
  $("tabs").innerHTML = data.scenarios.map((s) => `<button class="tab" role="tab" data-id="${s.id}">${esc(TAB[s.id] || s.title)}<span class="tag ${verdictClass(s.verdict)}">${esc(verdictClass(s.verdict))}</span></button>`).join("");
  document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => show(t.dataset.id)));
  $("run").disabled = false; $("cy").disabled = false;
  $("run").addEventListener("click", runBoth);
  $("cy").addEventListener("click", runCypher);
  show("proposal");
}
main();
