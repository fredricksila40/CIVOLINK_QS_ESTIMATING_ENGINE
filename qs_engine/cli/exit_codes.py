"""Exit codes shared by every CLI command.

``0`` success; ``1`` a check that evaluated to false (a rejected PIN);
``2`` usage error (argparse); ``3`` domain/engine error (typed
``QSEngineError``, missing file, unknown master-data key); ``4`` strict
mode reported findings (unresolved store references) so scripts can
distinguish "ran clean" from "ran with findings".
"""

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_ERROR = 3
EXIT_UNRESOLVED = 4
