"""Back-compat launcher for git-clone installs: `python bacnet_client.py` still works.

The code lives in the niagara_mcp package (pip install niagara-mcp gives the `niagara-mcp-bacnet` command).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # run from a checkout without pip install

from niagara_mcp.bacnet_client import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
