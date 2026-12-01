"""ScopeMoat MCP server (stdio, read-only): lets Claude Code or any MCP client ask ScopeMoat before it edits.

    python -m scopemoat.mcp [--database graph/brightline.rl] [--compose deploy/compose.yaml]

Register with Claude Code from the repository root:
    claude mcp add scopemoat -- .venv/bin/python -m scopemoat.mcp        (Windows: .\\.venv\\Scripts\\python.exe)

Tools
  check_compose(proposed_compose[, current_compose])
      The commit gate's own judge (scopemoat.gate.judge) on a proposed deploy/compose.yaml against the current one
      (default: the --compose file). Returns the verdict, the exit code the hook would use and the gate's report,
      including Relate's path to the CDE and the attachment that opened it.
  describe_system(name)
      What the Relate store records about one system: zone, card-data role, links with their segmentation and data
      flows, with the Cypher that produced each answer.
  query_graph(cypher[, params])
      A Cypher statement against the store opened by Relate in read-only mode (writes are rejected by Relate), at
      most 200 rows.

Read-only by construction: the store file is only ever opened with read_only=True, and what-if checks run on an
in-memory copy that is discarded after each call. Nothing here can change graph/brightline.rl, the compose file
or any other file. Verdicts come from the deterministic engine; the agent never decides scope.
Protocol: JSON-RPC 2.0 over stdin/stdout, one message per line (MCP stdio transport). Standard library only.
"""
import argparse
import json
import os
import sys

import relate

from scopemoat import gate, store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME, VERSION = "scopemoat", "0.1.0"
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_ROWS = 200

TOOLS = [
    {"name": "check_compose",
     "description": "Judge a proposed deploy/compose.yaml with ScopeMoat's commit gate before committing it. Returns "
                    "PASS (no modeled scope expansion), BLOCK (the known facts show PCI scope growing, with Relate's "
                    "path to the CDE) or REVIEW REQUIRED (evidence missing, with the facts to obtain).",
     "inputSchema": {"type": "object", "properties": {
         "proposed_compose": {"type": "string", "description": "Full text of the proposed deploy/compose.yaml"},
         "current_compose": {"type": "string", "description": "Full text of the current compose file (optional; "
                                                                "default: the server's --compose file)"}},
         "required": ["proposed_compose"], "additionalProperties": False}},
    {"name": "describe_system",
     "description": "What the Relate store records about one system: zone, card-data role, network links with "
                    "segmentation evidence, and data flows.",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"],
                     "additionalProperties": False}},
    {"name": "query_graph",
     "description": "Run a read-only Cypher query on the Relate store (Relate rejects writes). At most 200 rows.",
     "inputSchema": {"type": "object", "properties": {
         "cypher": {"type": "string"}, "params": {"type": "object"}},
         "required": ["cypher"], "additionalProperties": False}},
]


def _text(s, error=False):
    return {"content": [{"type": "text", "text": s}], "isError": error}


def _plain(v):
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return str(v)


class Server:
    def __init__(self, database, compose_path):
        self.database, self.compose_path = database, compose_path

    def check_compose(self, proposed_compose, current_compose=None):
        if current_compose is None:
            with open(self.compose_path, encoding="utf-8") as f:
                current_compose = f.read()
        lines = []
        conn, info = store.open_baseline(self.database)
        try:
            code, verdict, _ = gate.judge(conn, current_compose, proposed_compose, out=lines.append)
        finally:
            conn.close()
        head = (f"ScopeMoat check_compose: proposed compose vs current, baseline {os.path.relpath(self.database, ROOT)} "
                f"(sha256 {info['sha256'][:12]}; read-only)\nVerdict: {verdict} (hook exit code {code})\n")
        return _text(head + "\n".join(lines))

    def _read(self, cypher, params=None):
        src = relate.connect(self.database, read_only=True)
        try:
            rows = []
            for i, r in enumerate(src.execute(cypher, params or {})):
                if i >= MAX_ROWS:
                    return rows, True
                rows.append({k: _plain(r[k]) for k in r.keys()})
            return rows, False
        finally:
            src.close()

    def describe_system(self, name):
        qs = [("MATCH (s:System {name:$n}) RETURN s.zone AS zone, s.stores_pan AS stores_pan, "
               "s.processes_pan AS processes_pan", "system"),
              ("MATCH (s:System {name:$n})-[r:CONNECTS_TO]-(b:System) RETURN b.name AS other, b.zone AS zone, "
               "r.segmentation AS segmentation ORDER BY other", "links"),
              ("MATCH (a:System)-[f:SENDS]->(b:System) WHERE a.name = $n OR b.name = $n "
               "RETURN a.name AS src, b.name AS dst, f.data AS data ORDER BY src, dst", "flows")]
        out = []
        for q, label in qs:
            rows, _ = self._read(q, {"n": name})
            if label == "system" and not rows:
                return _text(f"No system named {name!r} in the store.", error=True)
            out.append(f"{label}: {q}\n" + json.dumps(rows, indent=1))
        return _text("\n\n".join(out))

    def query_graph(self, cypher, params=None):
        rows, truncated = self._read(cypher, params)
        return _text(json.dumps({"rows": rows, "truncated": truncated}, indent=1))

    def handle(self, msg):
        """Return the response for one JSON-RPC message (None for notifications)."""
        mid, method = msg.get("id"), msg.get("method")
        if mid is None:
            return None
        try:
            if method == "initialize":
                asked = (msg.get("params") or {}).get("protocolVersion")
                result = {"protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
                          "capabilities": {"tools": {"listChanged": False}},
                          "serverInfo": {"name": NAME, "version": VERSION},
                          "instructions": "Ask check_compose before committing a change to deploy/compose.yaml. "
                                          "ScopeMoat decides scope; do not override a BLOCK or REVIEW REQUIRED."}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                p = msg.get("params") or {}
                name, args = p.get("name"), p.get("arguments") or {}
                allowed = {t["name"]: set(t["inputSchema"]["properties"]) for t in TOOLS}
                if name not in allowed:
                    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name!r}"}}
                extra = set(args) - allowed[name]
                if extra:
                    return {"jsonrpc": "2.0", "id": mid,
                            "error": {"code": -32602, "message": f"unexpected argument(s) {sorted(extra)}"}}
                try:
                    result = getattr(self, name)(**args)
                except TypeError as e:
                    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": str(e)}}
                except Exception as e:  # a tool failure is reported to the agent, never a PASS
                    result = _text(f"ERROR: {type(e).__name__}: {e}", error=True)
            else:
                return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method {method!r}"}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": f"{type(e).__name__}: {e}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m scopemoat.mcp")
    ap.add_argument("--database", default=os.path.join(ROOT, "graph", "brightline.rl"))
    ap.add_argument("--compose", default=os.path.join(ROOT, "deploy", "compose.yaml"))
    args = ap.parse_args(argv)
    server = Server(os.path.abspath(args.database), os.path.abspath(args.compose))
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            resp = server.handle(msg) if isinstance(msg, dict) else {
                "jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
