"""MAI command-line entry point (also the target of native hook commands)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mai.cli import main  # noqa: E402

raise SystemExit(main())
