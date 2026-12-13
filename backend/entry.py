"""Frozen entry point for the packaged backend.

PyInstaller calls this; it dispatches to either the CLI (index/search/ask/doctor)
or the HTTP server, so one exe can do both.
"""

from __future__ import annotations

import sys

from app.cli import main as cli_main
from app.server import main as server_main

CLI_COMMANDS = {"index", "search", "ask", "doctor"}


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in CLI_COMMANDS:
        return cli_main(args)
    return server_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
