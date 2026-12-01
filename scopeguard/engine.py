"""Pre-rename alias: scopeguard.engine is scopemoat.engine, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.engine
    import runpy
    runpy.run_module("scopemoat.engine", run_name="__main__", alter_sys=True)
else:
    import scopemoat.engine as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
