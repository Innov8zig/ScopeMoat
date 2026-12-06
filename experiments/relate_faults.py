"""Fault injection: can any failure or wrong answer from Relate turn into a PASS, or into anything but REVIEW?

For one `scopemoat check` run, every Relate query (connection.execute) is numbered. For each query k and each fault
mode, the run is repeated with only query k faulted:
  raise      the query raises (as a broken query or a lost connection would)
  empty      the query returns no rows
  drop_row   the first row is missing (a plausible, quietly wrong answer)
  bad_field  every row loses its first field (a malformed answer)
Each faulted run is sorted by the gate's verdict. A faulted run that ends in PASS where the clean run did not, or a
BLOCK whose systems differ from the clean run, is a silent wrong answer. Queries that only build the graph the gate
reads (loading graph/brightline.rl) are reported separately: a fault there corrupts the model both engines read.
Usage: python -m experiments.relate_faults [CHANGE.json ...]   (default: the shipped changes and two PASS changes)
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import relate  # noqa: E402

from scopemoat import cli, store  # noqa: E402

STORE = os.path.join(HERE, "graph", "brightline.rl")
MODES = ("raise", "empty", "drop_row", "bad_field")
_real_connect = relate.connect
_real_open = store.open_baseline


class _Conn:
    def __init__(self, real, state):
        self._real, self._state = real, state

    def execute(self, q, params=None):
        st = self._state
        k = st["n"]
        st["n"] += 1
        st["log"].append(" ".join(q.split())[:70])
        st["phase"].append("judge" if st["loaded"] else "load")
        cur = self._real.execute(q, params) if params is not None else self._real.execute(q)
        if k != st["target"]:
            return cur
        mode = st["mode"]
        if mode == "raise":
            raise RuntimeError(f"injected Relate failure on query {k}")
        rows = list(cur)
        if mode == "empty":
            return []
        if mode == "drop_row":
            return rows[1:]
        if mode == "bad_field":
            out = []
            for r in rows:
                d = dict(r)
                if d:
                    d.pop(next(iter(d)))
                out.append(d)
            return out
        return rows

    def __getattr__(self, name):
        return getattr(self._real, name)

    def __setattr__(self, name, value):  # autocommit and the like belong to the real connection
        if name.startswith("_"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._real, name, value)


def run(change, target=-1, mode=None):
    state = {"n": 0, "target": target, "mode": mode, "log": [], "phase": [], "loaded": False}
    relate.connect = lambda *a, **k: _Conn(_real_connect(*a, **k), state)

    def opened(*a, **k):
        out = _real_open(*a, **k)
        state["loaded"] = True
        return out
    store.open_baseline = opened
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            try:
                code = cli.main(["check", STORE, change])
            except SystemExit as e:
                code = e.code
            except Exception:
                code = "crash: " + traceback.format_exc().splitlines()[-1]
    finally:
        relate.connect = _real_connect
        store.open_baseline = _real_open
    out = buf.getvalue()
    verdict = next((ln[len("VERDICT:"):].strip() for ln in out.splitlines() if ln.startswith("VERDICT:")), "none")
    return code, verdict, state["n"], state["log"], state["phase"], out


def run_matching(change, needle, mode, occurrence=0):
    """Fault the Relate query whose text contains `needle` (its `occurrence`-th match) in one run."""
    log = run(change)[3]
    hits = [i for i, q in enumerate(log) if needle in q]
    return run(change, hits[occurrence], mode)


def kind(verdict):
    return verdict.split(":")[0].strip() if verdict != "none" else "none"


def sweep(change):
    """Fault every Relate query of one run in every mode. Returns (clean verdict, counts, failures)."""
    code0, v0, n, log, phase, out0 = run(change)
    counts, failures, shown = {}, [], set()
    print(f"\n== {os.path.basename(change)}: clean {kind(v0)} (exit {code0}), {n} Relate queries")
    for k in range(n):
        for mode in MODES:
            code, v, _, _, _, out = run(change, k, mode)
            outcome = kind(v) if isinstance(code, int) else "crash"
            counts[outcome] = counts.get(outcome, 0) + 1
            if outcome in ("PASS", "BLOCK", "none", "crash") and out != out0:
                failures.append(f"q{k} {mode} [{phase[k]}] {log[k]} -> {outcome}: {v}")
            elif phase[k] == "judge" and outcome not in ("REVIEW REQUIRED",) and out != out0:
                failures.append(f"q{k} {mode} [judge] {log[k]} -> {outcome} (a Relate fault while judging must be "
                                f"REVIEW or change nothing)")
            elif (outcome, phase[k]) not in shown and outcome == "ERROR":
                shown.add((outcome, phase[k]))
    print("   faulted runs: " + ", ".join(f"{o} {c}" for o, c in sorted(counts.items())))
    print(f"   ERROR only while opening the store: {('ERROR', 'judge') not in shown}")
    return v0, counts, failures


def changes_under_test():
    tmp = tempfile.mkdtemp()
    extra = []
    for i, (a, b, seg) in enumerate((("bi-dashboards", "ml-notebooks", "validated"),
                                      ("ml-notebooks", "data-warehouse", "validated"))):
        path = os.path.join(tmp, f"pass_{i}_{a}_{b}.json")
        with open(path, "w") as f:
            json.dump({"description": "out-of-scope link", "ops": [
                {"op": "add", "rel": "CONNECTS_TO", "source": a, "target": b, "segmentation": seg}]}, f)
        extra.append(path)
    shipped = sorted(os.path.join(HERE, "changes", f) for f in os.listdir(os.path.join(HERE, "changes"))
                     if f.endswith(".json") and f != "invalid_json.json")
    return shipped + extra


def main():
    changes = sys.argv[1:] or changes_under_test()
    total, bad = 0, []
    for ch in changes:
        v0, counts, failures = sweep(ch)
        total += sum(counts.values())
        for f in failures:
            print("   FAIL " + f)
        bad += failures
    print(f"\n{total} faulted runs over {len(changes)} changes")
    print("PASS: no injected Relate fault changed a PASS or BLOCK, and every failure while judging gave REVIEW REQUIRED"
          if not bad else f"FAIL: {len(bad)} faulted run(s) broke the rule")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
