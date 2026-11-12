"""CIVOLINK QS CLI (unified subcommand interface).

Historically this was the single-module ``qs_engine/cli.py`` that
printed a read-only dashboard. It is now a package so every domain can
expose subcommands (``dashboard``, ``master-data``, ``qs``, ``reconcile``,
``security``) behind one dispatcher. The original surface is preserved:

* ``from qs_engine.cli import main`` still works;
* ``main([])`` still prints the dashboard and returns ``0``;
* ``python -m qs_engine.cli`` still runs the dashboard by default;
* ``_aggregate_verification`` / ``_format_dashboard`` keep their names
  for the tests that import them.
"""

from .dashboard import _aggregate_verification, _format_dashboard, run_dashboard
from .exit_codes import (
    EXIT_ERROR,
    EXIT_FAILED,
    EXIT_OK,
    EXIT_UNRESOLVED,
    EXIT_USAGE,
)
from .main import build_parser, main

__all__ = [
    "_aggregate_verification",
    "_format_dashboard",
    "build_parser",
    "EXIT_ERROR",
    "EXIT_FAILED",
    "EXIT_OK",
    "EXIT_UNRESOLVED",
    "EXIT_USAGE",
    "main",
    "run_dashboard",
]
