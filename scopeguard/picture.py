"""The decisive path as a picture, drawn only from the rows Relate's Cypher query returned (scopeguard/reach.py).

    python -m scopeguard check BASELINE CHANGE --picture FILE.md

writes a Mermaid flowchart (GitHub, VS Code and most Markdown viewers render it). Every node and edge comes from
a candidate row of the query: the path's systems, each hop's segmentation evidence, and the change id on the hop
the change opened. Nothing is recomputed here; with no new path the file says so.
"""
import hashlib
import os
import re

COLORS = {"change": "#d62728", "cde": "#ffd7d7", "start": "#fff3c4"}


def node_ids(text):
    """{system name: Mermaid id} parsed back from a diagram this module wrote (for tests and tooling)."""
    out = {}
    for m in re.finditer(r'^  (n\d+)\["([^"<]+)', text, re.M):
        out.setdefault(m.group(2), m.group(1))
    return out


def write(path, text, inputs=()):
    """Write a picture without ever replacing an existing file (or an input of this evaluation).
    Returns (ok, message)."""
    def key(x):
        return os.path.normcase(os.path.realpath(os.path.abspath(x)))
    full = os.path.abspath(path)
    if any(key(i) == key(full) for i in inputs if i):
        return False, f"{path} is an input of this evaluation; choose another file"
    try:
        with open(full, "x", encoding="utf-8", newline="\n") as f:
            f.write(text)
    except FileExistsError:
        return False, f"{path} already exists; ScopeGuard never overwrites a file (choose a new name)"
    except OSError as e:
        return False, f"{path}: {e}"
    return True, f"{path} (Mermaid, drawn from Relate's rows)"


def mermaid(result, ops=None, title=None):
    """Mermaid text for the new paths in result.reach, or None when the evaluation has no Relate record."""
    rec = getattr(result, "reach", None)
    if not rec:
        return None
    attach = {}
    from scopeguard import reach
    for op in ops or []:
        if op.get("op") == "add" and op.get("rel") == "CONNECTS_TO":
            attach[reach.change_id(op["source"], op["target"])] = op.get("attachment") or "added by the change"
    from scopeguard.cli import attribution
    rows = {r["system"]: r for r in (rec.get("candidate") or {}).get("rows", [])}
    lines = ["```mermaid", "flowchart LR"]
    if title:
        lines.insert(1, "---")
        lines.insert(2, 'title: "' + title.replace('"', "'") + '"')
        lines.insert(3, "---")
    if rec.get("error"):
        lines.append(f'  err["Relate could not answer: REVIEW REQUIRED"]')
    elif not rec.get("new"):
        lines.append('  none["Relate: no new path to the CDE"]')
    starts, cdes, change_edges, n_edges, notes = set(), set(), [], 0, []
    ids = {}

    def _id(name):  # one sequential id per exact system name in this diagram
        return ids.setdefault(name, f"n{len(ids)}")
    for name in sorted(rec.get("new") or {}):
        row = rows.get(name)
        if not row:
            continue
        path, ev, ch = row["path"], row["evidence"], row["changes"]
        starts.add(path[0])
        cdes.add(path[-1])
        for i, v in enumerate(path):
            tag = "<br/>enters scope" if i == 0 else "<br/>CDE" if i == len(path) - 1 else ""
            lines.append(f'  {_id(v)}["{v}{tag}"]')
        if not any(ch):  # the change is not on the path (for example it put the path's end into the CDE)
            for t in attribution(result, row, ops):
                notes.append(f"{name}: opened by {t}")
        for i, (a, b) in enumerate(zip(path, path[1:])):
            label = "open" if ev[i] == "none" else ev[i]
            if ch[i]:
                label = f"NEW, {label}: {attach.get(tuple(ch[i]), ' -- '.join(ch[i]))}"
                change_edges.append(n_edges)
            lines.append(f'  {_id(a)} -->|"{label}"| {_id(b)}')
            n_edges += 1
    for v in sorted(starts):
        lines.append(f"  style {_id(v)} fill:{COLORS['start']}")
    for v in sorted(cdes):
        lines.append(f"  style {_id(v)} fill:{COLORS['cde']},stroke:{COLORS['change']}")
    for i in change_edges:
        lines.append(f"  linkStyle {i} stroke:{COLORS['change']},stroke-width:3px")
    lines.append("```")
    lines.append("")
    for n in notes:
        lines.append(f"Opened by (not on the path): {n}")
    lines.append(f"Source: Relate Cypher rows for the candidate (revision {(rec.get('candidate') or {}).get('revision', 'n/a')}); "
                 "yellow = system that enters scope, red outline = CDE system, red edge = the link the change opened.")
    # one node line per system even if it appears on several paths
    seen, out = set(), []
    for l in lines:
        if re.match(r"  n\d+\[", l):
            if l in seen:
                continue
            seen.add(l)
        out.append(l)
    return "\n".join(out) + "\n"
