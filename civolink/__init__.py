"""CIVOLINK console package — the ``python -m civolink`` front door.

The engine's public Python package stays ``qs_engine`` (renaming it
would touch every import, test, PyInstaller spec and launcher). This
package is a deliberately thin shim that provides the unified command
name from the interface specification::

    python -m civolink dashboard
    python -m civolink qs calculate concrete --length 5 ...
    python -m civolink reconcile stock --file store.csv
    python -m civolink security verify-pin
    python -m civolink --help

Every command is parsed and executed by :func:`qs_engine.cli.main`;
this module adds no behaviour of its own. Run it from the repository
root (the project is not pip-installed).
"""

from qs_engine import __version__
from qs_engine.cli import main

__all__ = ["__version__", "main"]
