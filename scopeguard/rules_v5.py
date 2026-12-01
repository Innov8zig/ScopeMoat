"""Pre-rename alias: scopeguard.rules_v5 is scopemoat.rules_v5, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.rules_v5
    import runpy
    runpy.run_module("scopemoat.rules_v5", run_name="__main__", alter_sys=True)
else:
    import scopemoat.rules_v5 as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
