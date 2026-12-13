"""python -m niagara_mcp (and the niagara-mcp command): run the MCP server on stdio.

Nothing here may print to stdout: stdout is the MCP transport. --help and --version are answered before the
server (and its config) is loaded, because no MCP client passes them.
"""

from __future__ import annotations

import sys

from . import __version__

HELP = f"""niagara-mcp {__version__}: MCP server for Niagara 4 JACEs and BACnet/IP controllers (stdio).

Run with no arguments to start the server; an MCP client such as Claude Desktop does that for you.
Related commands: niagara-mcp-setup (init / register / doctor), niagara-mcp-poller, niagara-mcp-sim,
niagara-mcp-report, niagara-mcp-bacnet, niagara-mcp-s223.

Files live in $NIAGARA_MCP_HOME, or the current / git clone folder if it has a config.yaml or data/ folder,
or else a per-user folder (niagara-mcp-setup doctor prints the one in use). NIAGARA_MCP_CONFIG names another
config file.
"""


def main() -> None:
    args = sys.argv[1:]
    if args and args[0] in ("-h", "--help"):
        print(HELP)
        return
    if args and args[0] in ("-V", "--version"):
        print(__version__)
        return
    from .server import main as serve

    serve()


if __name__ == "__main__":
    main()
