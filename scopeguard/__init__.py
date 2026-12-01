"""scopeguard: the pre-rename name of ScopeMoat, kept so code and hooks written before the rename keep working.

There is one implementation, in scopemoat/. Each module here replaces itself with the scopemoat module of the same
name, so `import scopeguard.engine` returns the very module object `scopemoat.engine`, not a copy. Code that patches
the engine through the old name (the frozen prototypes in blind/) therefore patches the engine ScopeMoat runs.
`python -m scopeguard ...` runs the ScopeMoat command line. New code imports scopemoat.
"""
import sys

_NEW = "scopemoat"


def _sync():
    """Give every scopemoat module loaded so far its pre-rename name too, as a registry entry and as an attribute
    of this package. Code from before the rename also looks modules up by name (sys.modules["scopeguard.rules_v5"]
    in blind/v5/checks_v5.py), which no import statement of its own ever triggers. Called by every alias module."""
    pkg = sys.modules[__name__]
    for name, mod in list(sys.modules.items()):
        if mod is not None and name.startswith(_NEW + ".") and name.count(".") == 1:
            short = name[len(_NEW) + 1:]
            if short == "__main__":
                continue
            sys.modules.setdefault(f"{__name__}.{short}", mod)
            if getattr(pkg, short, None) is None:
                setattr(pkg, short, mod)
