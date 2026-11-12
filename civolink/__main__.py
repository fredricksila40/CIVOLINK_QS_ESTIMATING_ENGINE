"""``python -m civolink`` — delegates to the qs_engine CLI dispatcher."""

import sys

from qs_engine.cli import main

if __name__ == "__main__":
    sys.exit(main())
