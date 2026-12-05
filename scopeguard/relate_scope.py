"""Pre-rename alias: scopeguard.relate_scope is scopemoat.relate_scope, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.relate_scope
    import runpy
    runpy.run_module("scopemoat.relate_scope", run_name="__main__", alter_sys=True)
else:
    import scopemoat.relate_scope as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
