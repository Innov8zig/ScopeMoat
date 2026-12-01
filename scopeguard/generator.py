"""Pre-rename alias: scopeguard.generator is scopemoat.generator, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.generator
    import runpy
    runpy.run_module("scopemoat.generator", run_name="__main__", alter_sys=True)
else:
    import scopemoat.generator as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
