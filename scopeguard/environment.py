"""Pre-rename alias: scopeguard.environment is scopemoat.environment, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.environment
    import runpy
    runpy.run_module("scopemoat.environment", run_name="__main__", alter_sys=True)
else:
    import scopemoat.environment as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
