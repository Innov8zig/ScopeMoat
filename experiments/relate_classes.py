"""Moved to scopemoat/relate_scope.py: the commit gate now takes its confirmed scope from these Relate queries.
Kept as an alias so the parity check, the explorer build and older docs keep working."""
from scopemoat.relate_scope import *  # noqa: F401,F403
from scopemoat.relate_scope import LOAD, MARK_CDE, Unavailable, classes, inputs, known_scope, plan  # noqa: F401
