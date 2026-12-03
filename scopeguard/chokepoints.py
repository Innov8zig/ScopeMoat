"""Pre-rename alias: scopeguard.chokepoints is scopemoat.chokepoints, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.chokepoints
    import runpy
    runpy.run_module("scopemoat.chokepoints", run_name="__main__", alter_sys=True)
else:
    import scopemoat.chokepoints as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
