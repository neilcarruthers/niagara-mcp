"""Launcher for git-clone installs: `python vjace.py` starts the virtual JACE bench (docs/VIRTUAL_JACE.md)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # run from a checkout without pip install

from niagara_mcp.vjace.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
