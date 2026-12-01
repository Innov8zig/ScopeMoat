"""Pre-rename alias: scopeguard.picture is scopemoat.picture, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.picture
    import runpy
    runpy.run_module("scopemoat.picture", run_name="__main__", alter_sys=True)
else:
    import scopemoat.picture as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
