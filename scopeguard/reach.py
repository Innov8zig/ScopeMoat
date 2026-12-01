"""Pre-rename alias: scopeguard.reach is scopemoat.reach, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.reach
    import runpy
    runpy.run_module("scopemoat.reach", run_name="__main__", alter_sys=True)
else:
    import scopemoat.reach as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
