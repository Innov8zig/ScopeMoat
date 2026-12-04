// Shared by scope.html and classes_parity.mjs: run the Cypher implementation of the scoping rules
// (experiments/relate_classes.py) in Relate's WebAssembly build. Every query string comes from the exported
// plan (explorer/data/classes.json), so this file holds no query text and no scoping logic of its own:
// it only feeds each query the previous query's answer, in the same order as the Python module.
export function computeScope(RelateDb, plan, inputs) {
  const db = new RelateDb();
  const run = (q, p) => {
    const env = JSON.parse(db.execute(q, p === undefined ? null : JSON.stringify(p)));
    if (env.error) throw new Error(`Relate: ${env.error}`);
    return env;
  };
  const names = (env) => env.rows.map((r) => r.system);
  const t0 = performance.now();
  const steps = [];
  for (const l of plan.load) run(l.query, { [l.param]: inputs[l.param] });
  const chd = names(run(plan.r1));
  steps.push({ rule: "R1", label: "card data systems (store or process PAN, or an endpoint of a PAN/SAD flow)", found: chd });
  const open = names(run(plan.open_to_chd, { chd: [...chd].sort() }));
  steps.push({ rule: "R1S/R2", label: "open link to a card data system: CDE", found: open });
  const cde = [...new Set([...chd, ...open])].sort();
  const r2c = names(run(plan.r2c, { cde }));
  steps.push({ rule: "R2C", label: "possible link to the CDE: other in scope", found: r2c });
  const scope0 = [...new Set([...cde, ...r2c])].sort();
  const r3 = names(run(plan.r3, { cde, scope: scope0 }));
  steps.push({ rule: "R3", label: "security services to the CDE: other in scope", found: r3 });
  const skip = [...new Set([...scope0, ...r3])].sort();
  run(plan.mark_cde, { cde });
  const pathQuery = plan.path.replace("%(max_hops)d", String(inputs.max_hops));
  const transit = run(pathQuery, { eligible: plan.eligible, policy: inputs.policy, skip }).rows;
  steps.push({ rule: "R4/R4R", label: "reaches the CDE through other systems: other in scope", found: transit.map((r) => r.system),
               paths: Object.fromEntries(transit.map((r) => [r.system, r.path])) });
  const ms = performance.now() - t0;
  const classes = {};
  for (const s of inputs.systems) {
    const n = s.name;
    classes[n] = cde.includes(n) ? "CDE" : (skip.includes(n) || transit.some((r) => r.system === n)) ? "other in scope" : null;
  }
  return { classes, steps, ms, db, run };
}

// Compare the in-scope classes Relate computed with the Python rules. Systems the Python rules hold as
// unresolved or out of scope must be outside Relate's in-scope set, and vice versa.
export function compare(relateClasses, python) {
  const diffs = [];
  for (const [n, p] of Object.entries(python)) {
    const pIn = p === "CDE" || p === "other in scope" ? p : null;
    if ((relateClasses[n] || null) !== pIn) diffs.push({ system: n, relate: relateClasses[n] || "not in scope on recorded facts", python: p });
  }
  return diffs;
}
