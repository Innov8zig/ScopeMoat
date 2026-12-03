"""Pinned transit-search benchmark: python perf/bench.py [N ...]   (default: 5 6 7 20)

Fixture: perf/forwarding_clique.py N (one CDE system s0; s1 with a restricted link to s0; a flat, fully connected
zone s2..sN; every link records that both ends forward traffic; an outside system x; the change attaches x to s3).
Expected result for every N: x enters scope through the restricted hop, path x -> s3 -> s2 -> s1 -> s0, verdict
BLOCK, when the search is small enough to run; REVIEW REQUIRED from the search-size guard when it is not.

Timing method: each run is `python -m scopemoat check FIXTURE CHANGE` in a fresh process, launched from a fresh
wrapper process so the peak-memory figure (ru_maxrss of the child, Linux and macOS; not reported on Windows) belongs to that run alone;
wall clock from launch to exit; 3 runs per N, median wall time and the largest peak memory reported; each run is
capped at 120 s and, on Linux, 5 GB of address space. Results depend on the machine; the README records the one used.
"""
import json
import os
import statistics
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from forwarding_clique import build  # noqa: E402

WRAPPER = r"""
import subprocess, sys, time, json
try:
    import resource  # Linux and macOS only
except ImportError:
    resource = None
t = time.perf_counter()
try:
    p = subprocess.run(sys.argv[1:], capture_output=True, text=True, timeout=120)
    code, out = p.returncode, p.stdout + p.stderr
except subprocess.TimeoutExpired:
    code, out = "timeout", ""
wall = time.perf_counter() - t
if resource is None:
    rss_mb = None  # no ru_maxrss on Windows; peak memory is not reported there
else:
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    rss_mb = rss / 1024 / (1024 if sys.platform == "darwin" else 1)
verdict = next((l.strip() for l in out.splitlines() if l.startswith("VERDICT")), "(no verdict)")
path = next((l.split("(")[0].strip() for l in out.splitlines() if l.startswith("Relate path:")), "")
guard = "candidate paths" in out
print(json.dumps({"code": code, "wall": wall, "rss_mb": rss_mb, "verdict": verdict, "path": path, "guard": guard}))
"""


def run_once(fx, ch):
    cmd = [sys.executable, "-m", "scopemoat", "check", fx, ch]
    if sys.platform.startswith("linux"):
        cmd = ["bash", "-c", "ulimit -v 5000000; exec \"$0\" \"$@\""] + cmd
    p = subprocess.run([sys.executable, "-c", WRAPPER, *cmd], capture_output=True, text=True, cwd=ROOT, timeout=150)
    lines = p.stdout.strip().splitlines()
    if not lines:
        sys.exit(f"benchmark wrapper produced no result (exit {p.returncode}):\n{p.stderr.strip()}")
    return json.loads(lines[-1])


def main(ns):
    tmp = tempfile.mkdtemp(prefix="scopemoat-bench-")
    print(f"python {sys.version.split()[0]} on {sys.platform}; 3 runs per N; median wall, max peak memory")
    for n in ns:
        g, c = build(n)
        fx, ch = os.path.join(tmp, f"clique{n}.json"), os.path.join(tmp, f"clique{n}_change.json")
        json.dump(g, open(fx, "w")), json.dump(c, open(ch, "w"))
        runs = [run_once(fx, ch) for _ in range(3)]
        wall = statistics.median(r["wall"] for r in runs)
        rss_vals = [r["rss_mb"] for r in runs if r["rss_mb"] is not None]
        peak = f"{max(rss_vals):7.0f} MB" if rss_vals else "    n/a (Windows)"
        r = runs[0]
        how = "guard: query not run" if r["guard"] else r["path"]
        print(f"N={n:>2}: exit {r['code']}, {wall:6.2f} s, peak {peak}, {r['verdict'][:60]} | {how}")


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]] or [5, 6, 7, 20])
