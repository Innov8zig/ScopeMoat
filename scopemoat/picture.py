"""The decisive path as a picture, drawn only from the rows Relate's Cypher query returned (scopemoat/reach.py).

    python -m scopemoat check BASELINE CHANGE --picture FILE.md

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
        return False, f"{path} already exists; ScopeMoat never overwrites a file (choose a new name)"
    except OSError as e:
        return False, f"{path}: {e}"
    return True, f"{path} (Mermaid, drawn from Relate's rows)"


def mermaid(result, ops=None, title=None):
    """Mermaid text for the new paths in result.reach, or None when the evaluation has no Relate record."""
    rec = getattr(result, "reach", None)
    if not rec:
        return None
    attach = {}
    from scopemoat import reach
    for op in ops or []:
        if op.get("op") == "add" and op.get("rel") == "CONNECTS_TO":
            attach[reach.change_id(op["source"], op["target"])] = op.get("attachment") or "added by the change"
    from scopemoat.cli import attribution
    rows = {r["system"]: r for r in (rec.get("candidate") or {}).get("rows", [])}
    lines = ["```mermaid", "flowchart LR"]
    if title:
        lines.insert(1, "---")
        lines.insert(2, 'title: "' + title.replace('"', "'") + '"')
        lines.insert(3, "---")
    if rec.get("error"):
        lines.append(f'  err["Relate could not answer: REVIEW REQUIRED"]')
    elif not rec.get("new"):
        direct = sorted(n for n, f in (getattr(result, "entered_scope", None) or {}).items()
                        if getattr(f, "category", None) == "CDE")
        if direct:
            lines.append(f'  none["Relate\'s in-scope classes put {", ".join(direct)} in the CDE by a direct link, no new path through other systems"]')
        else:
            lines.append('  none["Relate: no new path to the CDE"]')
    # collect every returned path first: one declaration per system (roles merged), one edge per hop
    roles, edges, notes, ids = {}, {}, [], {}

    def _id(name):  # one sequential id per exact system name in this diagram
        return ids.setdefault(name, f"n{len(ids)}")
    for name in sorted(rec.get("new") or {}):
        row = rows.get(name)
        if not row:
            continue
        path, ev, ch = row["path"], row["evidence"], row["changes"]
        for i, v in enumerate(path):
            _id(v)
            r = roles.setdefault(v, set())
            if i == 0:
                r.add("start")
            if i == len(path) - 1:
                r.add("cde")
        for t in attribution(result, row, ops):
            # a new hop on the path is drawn as a red edge; every other cause (the change put a system on the path
            # into the CDE, or the cause is not traced) is written under the diagram, even when the path also has
            # a new hop
            if not any(ch) or "which puts" in t or t.startswith("cause not traced"):
                notes.append(f"{name}: opened by {t}")
        for i, (a, b) in enumerate(zip(path, path[1:])):
            label = "open" if ev[i] == "none" else ev[i]
            if ch[i]:
                label = f"NEW, {label}: {attach.get(tuple(ch[i]), ' -- '.join(ch[i]))}"
            edges.setdefault((a, b), (label, bool(ch[i])))
    for v in ids:
        tag = "<br/>CDE" if "cde" in roles[v] else "<br/>enters scope" if "start" in roles[v] else ""
        lines.append(f'  {ids[v]}["{v}{tag}"]')
    change_edges = []
    for n, ((a, b), (label, is_change)) in enumerate(edges.items()):
        lines.append(f'  {ids[a]} -->|"{label}"| {ids[b]}')
        if is_change:
            change_edges.append(n)
    for v in ids:
        if "cde" in roles[v]:
            lines.append(f"  style {ids[v]} fill:{COLORS['cde']},stroke:{COLORS['change']}")
        elif "start" in roles[v]:
            lines.append(f"  style {ids[v]} fill:{COLORS['start']}")
    for i in change_edges:
        lines.append(f"  linkStyle {i} stroke:{COLORS['change']},stroke-width:3px")
    lines.append("```")
    lines.append("")
    for n in notes:
        lines.append(f"Opened by (not on the path): {n}")
    lines.append(f"Source: Relate Cypher rows for the candidate (revision {(rec.get('candidate') or {}).get('revision', 'n/a')}); "
                 "yellow = system that enters scope, red outline = CDE system, red edge = the link the change opened.")
    return "\n".join(lines) + "\n"
