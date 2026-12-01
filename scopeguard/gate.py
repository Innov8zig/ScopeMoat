"""Pre-rename alias: scopeguard.gate is scopemoat.gate, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.gate
    import runpy
    runpy.run_module("scopemoat.gate", run_name="__main__", alter_sys=True)
else:
    import scopemoat.gate as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
