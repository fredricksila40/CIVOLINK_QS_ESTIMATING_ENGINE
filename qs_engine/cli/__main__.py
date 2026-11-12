"""``python -m qs_engine.cli`` — unified CLI entry point.

Equivalent to ``python -m civolink`` (the console shim delegates here).
Running it with no arguments prints the read-only dashboard.
"""

import sys

from .main import main

if __name__ == "__main__":
    sys.exit(main())
