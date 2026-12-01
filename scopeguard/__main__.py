"""python -m scopeguard ...: the pre-rename entry point (hooks installed before the rename call it). Runs ScopeMoat."""
import sys
from scopemoat.cli import main
sys.exit(main())
