"""Pre-rename alias: scopeguard.store is scopemoat.store, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.store
    import runpy
    runpy.run_module("scopemoat.store", run_name="__main__", alter_sys=True)
else:
    import scopemoat.store as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
