"""Pre-rename alias: scopeguard.compose is scopemoat.compose, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.compose
    import runpy
    runpy.run_module("scopemoat.compose", run_name="__main__", alter_sys=True)
else:
    import scopemoat.compose as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
