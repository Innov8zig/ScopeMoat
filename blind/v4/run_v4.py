"""Score prototype v4 against the frozen blind-review expectations, and run the v4 checks.

    .\\.venv\\Scripts\\python.exe blind\\v4\\run_v4.py

Patches the engine in memory only. Writes blind/v4/results.md and results.csv (S, M, B from the v4 fixtures),
and blind/v4/results_store/ (B from the committed store, unchanged). Exit 0 only if every v4 check passes.
"""
import contextlib, io, os, runpy, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import proto_v4  # noqa: E402
proto_v4.install()
import scopeguard.engine as E  # noqa: E402


def score(out, b_path):
    os.makedirs(out, exist_ok=True)
    os.environ["SCORE_OUT"] = out
    g = runpy.run_path(os.path.join(ROOT, "blind", "score.py"), run_name="v4")
    g["compute_scope"], g["evaluate"] = E.compute_scope, E.evaluate
    g["BASELINES"].update({"S": os.path.join(HERE, "fixtures", "S.json"), "M": os.path.join(HERE, "fixtures", "M.json"), "B": b_path})
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = g["main"]()
    return code, [l for l in buf.getvalue().splitlines() if l.startswith("Part")]


code1, l1 = score(HERE, os.path.join(HERE, "fixtures", "B.json"))
print("Frozen 17 cases, v4 fixtures (S, M, B):"); print("\n".join("  " + l for l in l1))
code2, l2 = score(os.path.join(HERE, "results_store"), os.path.join(ROOT, "graph", "brightline.rl"))
print("Frozen 17 cases, B from the committed store:"); print("\n".join("  " + l for l in l2))
print()
chk = subprocess.run([sys.executable, os.path.join(HERE, "checks_v4.py"), "--patch", os.path.join(HERE, "proto_v4.py")],
                     capture_output=True, text=True)
print(chk.stdout.strip().splitlines()[-1])
print("Prototype only; the engine is unchanged.")
sys.exit(0 if code1 == 0 and code2 == 0 and chk.returncode == 0 else 1)
