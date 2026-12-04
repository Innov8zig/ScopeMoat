"""Arm B's only tool: one read-only Cypher query on a Relate store holding exactly the arm-A facts."""
import json
import os
import tempfile

import relate

from t5.facts import RELATE_LOAD

MAX_ROWS, MAX_CHARS = 50, 6000
TIMEOUT_S = 15

SPEC = {"name": "read_cypher",
        "description": "Run one read-only Cypher query on the Relate graph of the facts. Returns up to 50 rows as JSON.",
        "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}


class Store:
    def __init__(self, facts):
        self.dir = tempfile.mkdtemp(prefix="t5-")
        self.path = os.path.join(self.dir, "facts.rl")
        w = relate.connect(self.path)
        try:
            params = {"systems": facts["systems"], "flows": facts["flows"], "secures": facts["secures"], "rows": facts["rows"],
                      "removed": facts["removed"]}
            for q, k in zip(RELATE_LOAD, ("systems", "flows", "secures", "rows", "removed")):
                w.execute(q, {k: params[k]})
        finally:
            w.close()
        self.conn = relate.connect(self.path, read_only=True)  # Relate itself refuses writes
        self.conn.statement_timeout = TIMEOUT_S  # amendment 3: a path query that explodes is cancelled, not hung

    def query(self, q):
        try:
            rows = list(self.conn.execute(q))
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"[:400]
            if "timed out" in msg:
                msg += (f" (limit {TIMEOUT_S} s). Relate enumerates every matching path before LIMIT applies; "
                        "start from one named system, use a shorter range such as {1,4}, or ask about single hops.")
            return json.dumps({"error": msg})
        more = len(rows) > MAX_ROWS
        text = json.dumps({"rows": rows[:MAX_ROWS], "truncated": more}, default=str)
        return text[:MAX_CHARS] + ("...(cut)" if len(text) > MAX_CHARS else "")

    def close(self):
        self.conn.close()
