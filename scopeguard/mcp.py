"""Pre-rename alias: scopeguard.mcp is scopemoat.mcp, the same module object (see scopeguard/__init__.py)."""
import sys

if __name__ == "__main__":  # python -m scopeguard.mcp
    import runpy
    runpy.run_module("scopemoat.mcp", run_name="__main__", alter_sys=True)
else:
    import scopemoat.mcp as _real
    sys.modules[__name__] = _real
    sys.modules["scopeguard"]._sync()
