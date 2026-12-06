"""Fault injection: can one failure or wrong answer from Relate turn into a wrong PASS or BLOCK?

For one `scopemoat check` run, every Relate query (connection.execute) is numbered. For each query k and each fault
mode, the run is repeated with only query k faulted (one fault per run):
  raise      the query raises (as a broken query or a lost connection would)
  empty      the query returns no rows
  drop_row   the first row is missing (a plausible, quietly wrong answer)
  dup_row    the first row is returned twice
  bad_field  every row loses its first field (a malformed answer)
  bad_value  one field of the first row holds a wrong value of the same kind (a name, flag, number or list);
             run once per field the query returns
A write query runs before its returned rows are replaced, so a fault on a write's rows often changes nothing.

Rules (a run that breaks either is a FAIL):
  1. A faulted run that ends in PASS or BLOCK must print exactly what the clean run printed.
  2. A faulted run that changes the output while ScopeMoat judges the change (after the store is open) must end in
     REVIEW REQUIRED. Changes while the store is being opened may end in ERROR (exit 3), which also refuses a commit.
Usage: python -m experiments.relate_faults [--heldout | --gate | CHANGE.json ...]
  default: `scopemoat check` on the 5 shipped changes and 2 generated PASS changes;
  --heldout: `scopemoat check` on experiments/relate_faults_heldout/*.json;
  --gate: the commit gate (`scopemoat gate`, what the pre-commit hook and the PR check run) on 3 staged commits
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
MODES = ("raise", "empty", "drop_row", "dup_row", "bad_field", "bad_value")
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
            if st["target"] == -1:  # clean run: note how many fields this query's rows carry
                rows = list(cur)
                st["fields"].append(len(rows[0]) if rows else 0)
                return rows
            return cur
        mode = st["mode"]
        if mode == "raise":
            raise RuntimeError(f"injected Relate failure on query {k}")
        rows = list(cur)
        if mode == "empty":
            return []
        if mode == "drop_row":
            return rows[1:]
        if mode == "dup_row":
            return rows[:1] + rows
        if mode.startswith("bad_value"):  # bad_value:i changes field i of the first row
            i = int(mode.split(":")[1]) if ":" in mode else 0
            out = [dict(r) for r in rows]
            if out and i < len(out[0]):
                k = list(out[0])[i]
                out[0][k] = _wrong(out[0][k], [r.get(k) for r in out[1:]])
            return out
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


def _wrong(v, others):
    """A plausible wrong value: another row's value when one differs, else a changed value of the same type."""
    for o in others:
        if o != v and type(o) is type(v):
            return o
    if isinstance(v, bool):
        return not v
    if isinstance(v, (int, float)):
        return v + 1
    if isinstance(v, str):
        return v + "-x"
    if isinstance(v, list):
        return v[:-1] if v else ["x"]
    if isinstance(v, dict):
        return {**v, "x": 1}
    return "x"


def run(change, target=-1, mode=None):
    state = {"n": 0, "target": target, "mode": mode, "log": [], "phase": [], "loaded": False, "fields": []}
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
                if os.path.isdir(change):  # a gate case: a Git repo with a staged compose change
                    cwd = os.getcwd()
                    os.chdir(change)
                    try:
                        code = cli.main(["gate"])
                    finally:
                        os.chdir(cwd)
                else:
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
    run.fields = state["fields"]
    return code, verdict, state["n"], state["log"], state["phase"], out


def run_matching(change, needle, mode, occurrence=0):
    """Fault the Relate query whose text contains `needle` (its `occurrence`-th match) in one run."""
    log = run(change)[3]
    hits = [i for i, q in enumerate(log) if needle in q]
    return run(change, hits[occurrence], mode)


def kind(verdict):
    return verdict.split(":")[0].strip() if verdict != "none" else "none"


def sweep(change):
    """Fault every Relate query of one run in every mode. Returns (clean verdict, tallies, failures)."""
    code0, v0, n, log, phase, out0 = run(change)
    fields = list(run.fields)
    tally = {"runs": 0, "unchanged": 0, "to_review": 0, "to_error_load": 0, "to_error_judge": 0, "changed_pass_block": 0}
    failures = []
    print(f"\n== {os.path.basename(change)}: clean {kind(v0)} (exit {code0}), {n} Relate queries")
    for k in range(n):
        modes = [m for m in MODES if m != "bad_value"] + [f"bad_value:{i}" for i in range(max(1, fields[k]))]
        for mode in modes:
            code, v, _, _, _, out = run(change, k, mode)
            outcome = kind(v) if isinstance(code, int) else "crash"
            tally["runs"] += 1
            if out == out0:
                tally["unchanged"] += 1
            elif outcome in ("PASS", "BLOCK", "none", "crash"):
                tally["changed_pass_block"] += 1
                failures.append(f"q{k} {mode} [{phase[k]}] {log[k]} -> {outcome}: {v}")
            elif outcome == "REVIEW REQUIRED":
                tally["to_review"] += 1
            elif phase[k] == "load":
                tally["to_error_load"] += 1
            else:
                tally["to_error_judge"] += 1
                failures.append(f"q{k} {mode} [judge] {log[k]} -> {outcome} (a Relate fault while judging must be "
                                f"REVIEW REQUIRED or change nothing)")
    print("   " + ", ".join(f"{k} {v}" for k, v in tally.items()))
    return v0, tally, failures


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


def gate_cases():
    """Commit-gate cases, as `git commit` runs them: a repo holding the store and compose.yaml at HEAD, with a
    staged compose change. The demo proposal (BLOCK), its recorded repair, and a commit that leaves compose alone."""
    import shutil
    import subprocess
    trace = json.load(open(os.path.join(HERE, "t3", "runs", "20261130T025027Z_bi_order_status", "trace.json")))
    proposal = trace["steps"][0]["compose"].replace("ScopeGuard", "ScopeMoat")
    repair = [s for s in trace["steps"] if s.get("by") == "model" and s.get("compose")][-1]["compose"].replace(
        "ScopeGuard", "ScopeMoat")
    cases = []
    for name, staged in (("gate_demo_proposal", proposal), ("gate_recorded_repair", repair), ("gate_no_compose_change", None)):
        d = os.path.join(tempfile.mkdtemp(), name)
        os.makedirs(os.path.join(d, "graph"))
        os.makedirs(os.path.join(d, "deploy"))
        shutil.copy(STORE, os.path.join(d, "graph", "brightline.rl"))
        shutil.copy(os.path.join(HERE, "deploy", "compose.yaml"), os.path.join(d, "deploy", "compose.yaml"))
        git = lambda *a: subprocess.run(["git", "-c", "user.name=f", "-c", "user.email=f@f", *a], cwd=d,
                                        capture_output=True, check=True)
        git("init", "-q")
        git("add", "-A")
        git("commit", "-q", "-m", "baseline")
        if staged is None:
            with open(os.path.join(d, "note.txt"), "w") as f:
                f.write("x")
            git("add", "note.txt")
        else:
            with open(os.path.join(d, "deploy", "compose.yaml"), "w", newline="\n") as f:
                f.write(staged)
            git("add", "deploy/compose.yaml")
        cases.append(d)
    return cases


def heldout():
    d = os.path.join(HERE, "experiments", "relate_faults_heldout")
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".json"))


def main():
    args = sys.argv[1:]
    changes = heldout() if args == ["--heldout"] else gate_cases() if args == ["--gate"] else (args or changes_under_test())
    total, bad = {}, []
    for ch in changes:
        v0, tally, failures = sweep(ch)
        for k, v in tally.items():
            total[k] = total.get(k, 0) + v
        for f in failures:
            print("   FAIL " + f)
        bad += failures
    print(f"\n{len(changes)} changes, {len(MODES)} fault modes (bad_value once per field): " + ", ".join(f"{k} {v}" for k, v in total.items()))
    print("PASS: no fault produced a PASS or BLOCK that differs from the clean run, and every fault that changed the "
          "output while judging gave REVIEW REQUIRED" if not bad else f"FAIL: {len(bad)} faulted run(s) broke the rules")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
