"""Pre-rename alias: scopeguard.suggest is scopemoat.suggest, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.suggest
    import runpy
    runpy.run_module("scopemoat.suggest", run_name="__main__", alter_sys=True)
else:
    import scopemoat.suggest as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
