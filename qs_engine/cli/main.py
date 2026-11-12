"""CIVOLINK QS CLI: unified subcommand dispatcher.

One dispatcher serves every front door (``python -m civolink``,
``python -m qs_engine.cli``, ``python -m qs_engine --cli``)::

    civolink                              # read-only dashboard (no args)
    civolink dashboard                    # the same dashboard
    civolink master-data stats            # verification counts per domain
    civolink master-data list --domain materials
    civolink qs calculate concrete --length 5 --width 4 --thickness 0.15 \\
                                   --class class_c25
    civolink qs calculate masonry --length 10 --height 3 \\
                                  --unit-key concrete_block_200mm
    civolink reconcile stock --file site_store_log.csv [--strict]
    civolink security status
    civolink security verify-pin          # hidden prompt (or CIVOLINK_PIN)

Dispatch only: heavy imports live inside the command modules, engine
failures are caught here and reported as a message plus exit code 3,
and no handler ever calls :func:`sys.exit`.
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from .. import __version__
from ..core.errors import QSEngineError
from .commands import master_data, qs, reconcile, security
from .dashboard import run_dashboard
from .exit_codes import EXIT_ERROR, EXIT_OK

#: First-token aliases kept from the original single-command CLI.
_LEGACY_DASHBOARD_FLAGS = ("-d", "--dashboard")


def build_parser() -> argparse.ArgumentParser:
    """Build the full ``civolink`` argument parser (pure; no side effects)."""
    parser = argparse.ArgumentParser(
        prog="civolink",
        description="CIVOLINK QS Estimating Engine — unified command line.",
        epilog="Running without arguments prints the read-only dashboard.")
    parser.add_argument("-V", "--version", action="version",
                        version=f"CIVOLINK QS {__version__}")
    subparsers = parser.add_subparsers(dest="command", metavar="<command>",
                                       required=True)

    dashboard = subparsers.add_parser(
        "dashboard", help="read-only dashboard summary (default command)")
    dashboard.set_defaults(func=lambda args: run_dashboard())

    master_data.register(subparsers)
    qs.register(subparsers)
    reconcile.register(subparsers)
    security.register(subparsers)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Run the CLI and return a process exit code.

    ``argv=None`` reads ``sys.argv[1:]``. An empty argument list keeps
    the historical behaviour of the original CLI: print the dashboard.
    """
    if argv is None:
        argv = sys.argv[1:]
    argv = list(argv)

    if not argv:
        return run_dashboard()
    if argv[0] in _LEGACY_DASHBOARD_FLAGS:
        argv = ["dashboard", *argv[1:]]

    parser = build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "func", None)
    if handler is None:
        parser.print_help()
        return EXIT_OK
    try:
        return handler(args)
    except QSEngineError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
