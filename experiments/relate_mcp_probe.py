"""Relate's own MCP server on the ScopeMoat store, read-only. Needs the Relate CLI on PATH. From the repo root:

    python -m experiments.relate_mcp_probe

Starts `relate serve --mcp stdio --database graph/brightline.rl --read-only`, then:
  1. initialize, 2. tools/list (prints every tool and its input schema),
  3. runs one read query through the query tool,
  4. tries one write (must be rejected),
  5. checks the store's sha256 is unchanged.
Prints PROBE: PASS (exit 0) or PROBE: FAIL (exit 1). Exit 3 when the Relate CLI is not installed.
"""
import hashlib, json, shutil, subprocess, sys, threading, queue

DB = "graph/brightline.rl"
READ = "MATCH (s:System) RETURN s.name AS system ORDER BY system LIMIT 5"
WRITE = "CREATE (:System {name: 'probe-should-be-rejected'})"


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:12]


exe = shutil.which("relate")
if not exe:
    print("relate CLI not on PATH; install it (README step 5) and open a new terminal")
    sys.exit(3)
before = sha(DB)
print("relate:", subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.strip(), "| store sha", before)

p = subprocess.Popen([exe, "serve", "--mcp", "stdio", "--database", DB, "--read-only"],
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     text=True, encoding="utf-8", bufsize=1)
out = queue.Queue()
threading.Thread(target=lambda: [out.put(l) for l in p.stdout], daemon=True).start()
nid = 0


def call(method, params=None, notify=False):
    global nid
    msg = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        msg["params"] = params
    if not notify:
        nid += 1
        msg["id"] = nid
    p.stdin.write(json.dumps(msg) + "\n"); p.stdin.flush()
    if notify:
        return None
    while True:
        try:
            line = out.get(timeout=20)
        except queue.Empty:
            err = p.stderr.read() if p.poll() is not None else ""
            sys.exit(f"no reply to {method} in 20 s; server exit {p.poll()}; stderr: {err[-500:]}")
        try:
            r = json.loads(line)
        except ValueError:
            print("  (non-JSON line)", line.strip()[:200]); continue
        if r.get("id") == nid:
            return r


ok = True
r = call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                        "clientInfo": {"name": "scopemoat-probe", "version": "1"}})
print("1 initialize:", json.dumps(r.get("result", r).get("serverInfo", r))[:200])
call("notifications/initialized", notify=True)

r = call("tools/list", {})
tools = r.get("result", {}).get("tools", [])
print(f"2 tools/list: {len(tools)} tools")
for t in tools:
    print("  -", t["name"], ":", (t.get("description") or "")[:100].replace("\n", " "))
    print("    input:", json.dumps(t.get("inputSchema", {}).get("properties", {}))[:300])

qt = next((t for t in tools if any(k in t["name"].lower() for k in ("query", "cypher", "execute", "run"))), None)
if not qt:
    print("3 no query-like tool found; stopping here"); ok = False
else:
    props = list(qt.get("inputSchema", {}).get("properties", {}))
    arg = next((a for a in props if a.lower() in ("query", "statement", "cypher", "q")), props[0] if props else "query")
    r = call("tools/call", {"name": qt["name"], "arguments": {arg: READ}})
    print(f"3 read via {qt['name']}({arg}):", json.dumps(r.get("result", r))[:600])
    ok &= "error" not in r and not r.get("result", {}).get("isError")
    r = call("tools/call", {"name": qt["name"], "arguments": {arg: WRITE}})
    rejected = "error" in r or r.get("result", {}).get("isError")
    print("4 write attempt:", "REJECTED" if rejected else "NOT REJECTED", json.dumps(r)[:400])
    ok &= bool(rejected)

p.terminate()
after = sha(DB)
print("5 store sha after:", after, "unchanged" if after == before else "CHANGED")
ok &= after == before
print("PROBE:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
