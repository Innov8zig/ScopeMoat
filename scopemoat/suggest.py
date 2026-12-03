"""Check candidate repairs with Relate.

  python -m scopemoat suggest STORE.rl --consumer SYSTEM --candidates A,B,...

For each candidate source the consumer could read from, build the change "consumer gets a new open link to the
candidate" (or, when the consumer can already open traffic to the candidate, reuse that and add nothing), and judge
it with the same evaluate path `check` uses, so Relate's reachability query runs for every candidate. One line per
candidate: verdict, systems entering scope, and Relate's new path; when no new Relate path drives the verdict, the
rule and reason the engine gives instead. Then the candidates that add no modeled scope.

suggest does not know which candidate actually serves the data the consumer needs. The operator confirms that the
candidate can answer the query. The store is opened read-only (as `check` does) and never written. If the store
changes during the run, only the ERROR is printed.

Exit codes: 0 at least one candidate adds no modeled scope, 1 none does, 3 usage or other errors.
"""
import os
import sys

from scopemoat import cli, store
from scopemoat.engine import PASS

USAGE = "usage: python -m scopemoat suggest STORE.rl --consumer SYSTEM --candidates A,B,..."


class UsageError(ValueError):
    pass


def parse(argv):
    store_path, consumer, candidates = None, None, None
    rest = list(argv)
    while rest:
        a = rest.pop(0)
        if a in ("--consumer", "--candidates"):
            if not rest:
                raise UsageError(f"{a} needs a value")
            v = rest.pop(0)
        elif a.startswith(("--consumer=", "--candidates=")):
            a, v = a.split("=", 1)
        elif a.startswith("-"):
            raise UsageError(f"unknown option {a}")
        elif store_path is None:
            store_path = a
            continue
        else:
            raise UsageError(f"unexpected argument {a}")
        if a == "--consumer":
            if consumer is not None:
                raise UsageError("--consumer given twice")
            consumer = v.strip()
        else:
            if candidates is not None:
                raise UsageError("--candidates given twice")
            candidates = [c.strip() for c in v.split(",")]
    if not store_path or not store_path.lower().endswith(".rl"):
        raise UsageError("give a Relate store (.rl)")
    if not consumer:
        raise UsageError("--consumer is required")
    if not candidates or any(not c for c in candidates):
        raise UsageError("--candidates needs a comma-separated list of system names")
    if len(set(candidates)) != len(candidates):
        raise UsageError("--candidates lists a system twice")
    if consumer in candidates:
        raise UsageError(f"the consumer {consumer} cannot be its own candidate")
    return store_path, consumer, candidates


def _open_direction(conn, consumer, candidate):
    """Where the baseline already lets the consumer open any traffic to the candidate: 'link' or 'zone', else None."""
    from scopemoat.rules_v5 import Model
    d, _ = Model.from_conn(conn).directions()
    cur = d.get((consumer, candidate))
    if cur and cur["seg"] == "none" and cur["op"] == "any":
        return cur["src"]
    return None


def judge(store_path, consumer, candidate):
    """(ops, how, result) for one candidate, evaluated exactly as `check` evaluates a change file."""
    conn, _ = cli.load_baseline(store_path)
    try:
        src = _open_direction(conn, consumer, candidate)
        if src:
            ops, how = [], f"existing open {'link' if src == 'link' else 'path (same zone)'}, adds nothing"
        else:
            ops = [{"op": "add", "rel": "CONNECTS_TO", "source": consumer, "target": candidate,
                    "segmentation": "none", "attachment": f"suggest: {consumer} reads from {candidate}"}]
            how = f"new open link {consumer} -- {candidate}"
        result = cli.evaluate(conn, ops, None)
    finally:
        conn.close()
    return ops, how, result


def _paths(result):
    rec = getattr(result, "reach", None) or {}
    rows = {r["system"]: r for r in (rec.get("candidate") or {}).get("rows", [])}
    return [" -> ".join(rows[n]["path"]) for n in sorted(rec.get("new") or {}) if n in rows]


def _rule_lines(r):
    """The engine's own rule and reason for every system the verdict rests on."""
    lines = []
    for items in (r.entered_scope, r.moved_to_cde, r.review):
        for name in sorted(items, key=lambda n: (items[n].rule, n)):
            f = items[name]
            reason = f.reason()
            lines.append(f"rule {f.rule}: {reason}" if name in reason else f"rule {f.rule}: {name}: {reason}")
    return lines


def run(store_path, consumer, candidates, out=print):
    conn, label = cli.load_baseline(store_path)
    try:
        known = {r["n"] for r in conn.execute("MATCH (s:System) RETURN s.name AS n")}
    finally:
        conn.close()
    unknown = [n for n in [consumer] + candidates if n not in known]
    if unknown:
        raise UsageError(f"unknown system(s) in {store_path}: {', '.join(unknown)}")
    out(f"Baseline: {store_path}  ({label})")
    out(f"Consumer: {consumer}")
    safe = []
    for cand in candidates:
        ops, how, r = judge(store_path, consumer, cand)
        entered = ", ".join(sorted(r.entered_scope)) or "none"
        parts = [f"{cand}: {r.verdict}", f"enters scope: {entered}"]
        if r.moved_to_cde:
            parts.append(f"moves into the CDE: {', '.join(sorted(r.moved_to_cde))}")
        if r.review:
            parts.append(f"review required: {', '.join(sorted(r.review))}")
        paths = _paths(r)
        rules = _rule_lines(r)
        if paths:
            parts.append(f"Relate path: {'; '.join(paths)}")
        elif r.verdict != PASS and rules:
            parts.append("; ".join(rules))
        elif r.verdict != PASS:
            parts.append("no rule finding (see Problem)")
        else:
            parts.append("Relate path: none new")
        parts.append(f"({how})")
        out("  ".join(parts))
        for p in r.problems:
            out(f"  Problem: {p}")
        if r.verdict == PASS:
            safe.append(cand)
    out(f"Adds no modeled scope: {', '.join(safe) if safe else 'none of the candidates'}")
    out("suggest does not know which candidate serves the data; confirm the candidate can answer the query.")
    return safe


def main(argv):
    try:
        store_path, consumer, candidates = parse(argv)
        sha = store.sha256(store_path) if os.path.isfile(store_path) else None
        lines = []
        safe = run(store_path, consumer, candidates, out=lines.append)
        if sha is None or store.sha256(store_path) != sha:
            print("ERROR: the store changed during suggest; no result is reported")
            return 3
    except UsageError as e:
        print(f"ERROR: {e}. {USAGE}")
        return 3
    except Exception as e:  # fail closed: never report a safe candidate on error
        print(f"ERROR: {type(e).__name__}: {e}")
        return 3
    for line in lines:
        print(line)
    return 0 if safe else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
