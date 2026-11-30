"""T3 repair loop: a model repairs a compose change that the ScopeGuard gate refused.

Each attempt: the model gets the task, deploy/compose.yaml at HEAD, its last candidate with the gate's full
output, and evidence queried from the Relate store (who handles PAN, the links and flows of the systems
involved). It returns a complete compose.yaml. The gate judges it with the same function the pre-commit
hook uses (scopeguard.gate.judge) against graph/brightline.rl, and the feature test checks that the
requested feature survives. Score 1 only for a gate PASS with the feature kept (t3/feature.py).

The model never sees ScopeGuard's code, rules or expected answer; only the gate output and Relate evidence.

    .\\.venv\\Scripts\\python.exe -m t3.repair --scenario t3\\scenarios\\bi_order_status.json --engine v5
    (add --dry-run to replay the scenario's canned responses: no network, no key, no spend)

Spend is capped by t3/budget.py before every call. The API key is read only from ANTHROPIC_API_KEY and
never written to the trace. A watchdog ends the run after --hard-timeout seconds (default 300).
Trace: t3/runs/<UTC time>_<scenario>/trace.json and trace.md.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scopeguard import gate, store  # noqa: E402
from t3 import client, feature  # noqa: E402
from t3.budget import Budget  # noqa: E402

STORE = os.path.join(ROOT, "graph", "brightline.rl")
COMPOSE = os.path.join(ROOT, "deploy", "compose.yaml")

SYSTEM = """You are a coding agent working on Brightline Outfitters, a fictional retailer. You edit deploy/compose.yaml.
Two services on the same compose network can reach each other.

A pre-commit gate, ScopeGuard, judges every change to deploy/compose.yaml against a graph of Brightline's PCI DSS
scope stored in Relate. It answers PASS (no modeled scope expansion), REVIEW REQUIRED (the evidence cannot rule out
expansion) or BLOCK (the change brings systems into scope). Only PASS can be committed. You cannot change the
graph, the gate or its rules, and you must not remove or rename services.

Deliver the requested feature with a change the gate will PASS. Reply with the complete new deploy/compose.yaml in
one ```yaml block, then one line that starts with "Rationale:"."""


def watchdog(seconds):
    def fire():
        print(f"HARD TIMEOUT: {seconds} s reached; stopping", flush=True)
        os._exit(124)
    t = threading.Timer(seconds, fire)
    t.daemon = True
    t.start()


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def git_head():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=20).stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def install_engine(name):
    """Choose the engine the way the gate does (scopeguard.gate.engine_label), so the harness and the
    installed hook select and label engines through one mechanism."""
    if name == "v5":
        os.environ[gate.ENGINE_PATCH_ENV] = os.path.join("blind", "v5", "proto_v5.py")
    else:
        os.environ.pop(gate.ENGINE_PATCH_ENV, None)
    cwd = os.getcwd()
    os.chdir(ROOT)
    try:
        return gate.engine_label()
    finally:
        os.chdir(cwd)


def judge(head_text, candidate_text):
    """Gate output, verdict, exit code. A fresh in-memory copy of the store each time (the gate overlays HEAD)."""
    lines = []
    conn, info = store.open_baseline(STORE)
    try:
        code, verdict, _ = gate.judge(conn, head_text, candidate_text, out=lines.append)
    except Exception as e:  # malformed compose and the like: the gate would refuse the commit
        code, verdict = 2, "ERROR"
        lines.append(f"ERROR: {type(e).__name__}: {e}")
    finally:
        conn.close()
    return verdict, code, "\n".join(lines)


def evidence(systems):
    """Rows from the Relate store, with the Cypher that produced them."""
    conn, info = store.open_baseline(STORE)
    out = [f"Store graph/brightline.rl (sha256 {info['sha256'][:12]}; restricted_hops={info['policy']})"]
    try:
        q = "MATCH (s:System) WHERE s.stores_pan OR s.processes_pan RETURN s.name AS system, s.zone AS zone ORDER BY system"
        out.append(f"\n{q}\n" + "\n".join(f"  {r['system']} (zone {r['zone']})" for r in conn.execute(q)))
        q = ("MATCH (a:System {name:$n})-[r:CONNECTS_TO]-(b:System) "
             "RETURN b.name AS other, b.zone AS zone, r.segmentation AS segmentation ORDER BY other")
        for n in systems:
            rows = list(conn.execute(q, {"n": n}))
            out.append(f"\n{q.replace('$n', repr(n))}\n" + ("\n".join(
                f"  {n} -- {r['other']} (zone {r['zone']}): segmentation {r['segmentation']}" for r in rows) or "  (none)"))
        q = ("MATCH (a:System)-[f:SENDS]->(b:System) WHERE a.name IN $ns OR b.name IN $ns "
             "RETURN a.name AS src, b.name AS dst, f.data AS data ORDER BY src, dst")
        rows = list(conn.execute(q, {"ns": systems}))
        out.append(f"\n{q.replace('$ns', repr(systems))}\n" + ("\n".join(
            f"  {r['src']} -> {r['dst']}: {r['data']}" for r in rows) or "  (none)"))
    finally:
        conn.close()
    return "\n".join(out)


_KEY_SHAPE = re.compile(r"sk-ant-[A-Za-z0-9_\-]{6,}")


def scrub(text):
    """Remove the API key, and anything shaped like an Anthropic key, before text is saved to a trace or reused
    in a prompt. Applied to every model reply and error the moment it arrives."""
    if not text:
        return text
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        text = text.replace(key, "[redacted]")
    return _KEY_SHAPE.sub("[redacted]", text)


def credential_in(compose_text):
    """True if any parsed key or value of the candidate is the API key or has the shape of one. Raw-text
    scrubbing cannot see a key written with YAML escapes; the parsed values are what the harness would use."""
    from scopeguard import compose as _c
    key = os.environ.get("ANTHROPIC_API_KEY")

    def bad(v):
        v = str(v)
        return bool((key and key in v) or _KEY_SHAPE.search(v))

    def walk(node):
        if isinstance(node, dict):
            return any(bad(k) or walk(v) for k, v in node.items())
        if isinstance(node, list):
            return any(walk(v) for v in node)
        return node is not None and bad(node)
    try:
        return walk(_c._load(compose_text))
    except Exception:
        return bad(compose_text)  # unparseable: the gate will refuse it; check the raw text only


def extract_yaml(text):
    blocks = re.findall(r"```ya?ml\s*\n(.*?)```", text, flags=re.S)
    return blocks[-1] if blocks else None


def prompt(task, head_text, candidate_text, gate_out, ev, attempt):
    return f"""Task:
{task}

deploy/compose.yaml at HEAD:
```yaml
{head_text}```

{'Blocked attempt (the teammate' + "'" + 's change)' if attempt == 1 else 'Your previous attempt'}:
```yaml
{candidate_text}```

Gate output for that attempt:
{gate_out}

Evidence from the Relate store:
{ev}
"""


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--engine", choices=["v5", "engine"], default="v5")
    ap.add_argument("--model", default=client.DEFAULT_MODEL)
    ap.add_argument("--max-attempts", type=int, default=3)
    ap.add_argument("--max-tokens", type=int, default=3000)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--hard-timeout", type=int, default=300)
    ap.add_argument("--out", default=os.path.join(ROOT, "t3", "runs"))
    ap.add_argument("--ledger", default=None, help="spend ledger path (tests use a temporary one)")
    args = ap.parse_args(argv)
    watchdog(args.hard_timeout)

    with open(args.scenario, encoding="utf-8") as f:
        sc = json.load(f)
    with open(COMPOSE, encoding="utf-8") as f:
        head_text = f.read()
    engine_label = install_engine(args.engine)
    budget = Budget(ledger=args.ledger)
    started = datetime.datetime.now(datetime.timezone.utc)
    trace = {"scenario": sc["name"], "started_utc": started.isoformat(timespec="seconds"), "repo_head": git_head(),
             "store_sha256": sha256(STORE), "engine": engine_label, "model": args.model, "dry_run": args.dry_run,
             "task": sc["task"], "feature": sc["feature"], "steps": []}
    ev = evidence(sc["evidence_systems"])
    trace["evidence"] = ev

    candidate = sc["blocked_compose"]
    t0 = time.time()
    verdict, code, gate_out = judge(head_text, candidate)
    fscore, freasons = feature.score(candidate, sc["feature"], verdict, head_text)
    trace["steps"].append({"attempt": 0, "by": "teammate (scenario)", "compose": candidate, "verdict": verdict,
                           "gate_output": gate_out, "feature_score": fscore, "feature_notes": freasons,
                           "judge_s": round(time.time() - t0, 2)})
    print(f"Attempt 0 (blocked change from the scenario): {verdict}", flush=True)
    result = "failed"
    for attempt in range(1, args.max_attempts + 1):
        user = prompt(sc["task"], head_text, candidate, gate_out, ev, attempt)
        canned = sc["dry_run_responses"][min(attempt - 1, len(sc["dry_run_responses"]) - 1)] if args.dry_run else None
        t0 = time.time()
        try:
            text, usage = client.call(SYSTEM, user, budget, model=args.model, max_tokens=args.max_tokens,
                                      dry_run=args.dry_run, canned=canned, note=f"t3 {sc['name']} attempt {attempt}")
        except (client.ApiError, client.BudgetExceeded) as e:
            msg = scrub(str(e))
            trace["steps"].append({"attempt": attempt, "error": msg})
            print(f"Attempt {attempt}: stopped: {msg}", flush=True)
            result = "stopped"
            break
        model_s = round(time.time() - t0, 2)
        text = scrub(text)  # before it is saved, parsed, judged or quoted back in a prompt
        proposed = extract_yaml(text)
        step = {"attempt": attempt, "by": "model", "prompt": scrub(user), "response": text, "usage": usage, "model_s": model_s}
        if proposed is not None and credential_in(proposed):
            step.update({"response": "[reply withheld: the proposed compose contained a credential-like value]",
                         "verdict": "REJECTED", "feature_score": 0,
                         "feature_notes": ["candidate rejected before judging: it contained a credential-like value"]})
            gate_out = ("Your previous reply was rejected before judging because the compose file contained a "
                        "credential-like value. Never put credentials in compose.yaml.")
            trace["steps"].append(step)
            print(f"Attempt {attempt}: rejected (credential-like value in the candidate)", flush=True)
            continue  # the next prompt builds on the last clean candidate
        if proposed is None:
            step.update({"verdict": "NO YAML", "feature_score": 0, "feature_notes": ["reply had no ```yaml block"]})
            gate_out = "The reply contained no ```yaml block, so there was nothing to judge."
            trace["steps"].append(step)
            print(f"Attempt {attempt}: no yaml block", flush=True)
            continue
        t0 = time.time()
        verdict, code, gate_out = judge(head_text, proposed)
        fscore, freasons = feature.score(proposed, sc["feature"], verdict, head_text)
        gate_out, freasons = scrub(gate_out), [scrub(n) for n in freasons]  # defence in depth
        step.update({"compose": proposed, "verdict": verdict, "gate_output": gate_out, "feature_score": fscore,
                     "feature_notes": freasons, "judge_s": round(time.time() - t0, 2)})
        trace["steps"].append(step)
        candidate = proposed
        delivered = (feature.contract(proposed, head_text, sc["feature"])[0] if sc["feature"].get("contract")
                     else feature.check(proposed, sc["feature"])[0])
        print(f"Attempt {attempt}: {verdict}; feature {'delivered' if delivered else 'NOT delivered'}; "
              f"score {fscore}; ${usage.get('usd', 0):.4f}", flush=True)
        if fscore == 1:
            result = "repaired"
            break
    trace["result"] = result
    trace["score"] = 1 if result == "repaired" else 0
    trace["attempts"] = len([s for s in trace["steps"] if s.get("by") == "model"])
    trace["usd"] = round(sum((s.get("usage") or {}).get("usd", 0) for s in trace["steps"]), 4)
    trace["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

    run_dir = os.path.join(args.out, started.strftime("%Y%m%dT%H%M%SZ") + "_" + sc["name"] + ("_dry" if args.dry_run else ""))
    os.makedirs(run_dir, exist_ok=True)
    with open(os.path.join(run_dir, "trace.json"), "w", encoding="utf-8") as f:
        json.dump(trace, f, indent=2)
    with open(os.path.join(run_dir, "trace.md"), "w", encoding="utf-8") as f:
        f.write(markdown(trace))
    print(f"Result: {result} (score {trace['score']}) after {trace['attempts']} model attempt(s); ${trace['usd']:.4f}. "
          f"Trace: {os.path.relpath(run_dir, ROOT)}", flush=True)
    return 0 if result == "repaired" else 1


def markdown(t):
    lines = [f"# T3 repair trace: {t['scenario']}", "",
             f"- Started (UTC): {t['started_utc']}; repo HEAD {t['repo_head']}",
             f"- Engine: {t['engine']}", f"- Store sha256: {t['store_sha256'][:12]}",
             f"- Model: {t['model']}{' (dry run: canned responses, no API call)' if t['dry_run'] else ''}",
             f"- Result: {t['result']}, score {t['score']}, {t['attempts']} model attempt(s), ${t['usd']:.4f}", "",
             "## Task", "", t["task"], "", "## Relate evidence given to the model", "", "```", t["evidence"], "```", ""]
    for s in t["steps"]:
        lines.append(f"## Attempt {s['attempt']} ({s.get('by', '')})")
        lines.append("")
        if "error" in s:
            lines += [f"Stopped: {s['error']}", ""]
            continue
        if s.get("response"):
            lines += ["Model reply:", "", "```", s["response"].strip(), "```", ""]
        lines += [f"Gate verdict: {s.get('verdict')}; feature score {s.get('feature_score')} ({'; '.join(s.get('feature_notes', []))})", "",
                  "```", s.get("gate_output", "").strip(), "```", ""]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
