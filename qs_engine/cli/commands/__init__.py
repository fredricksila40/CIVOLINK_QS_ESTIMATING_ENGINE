"""CLI command implementations.

Each module owns one domain's command group and exposes ``register(subparsers)``
plus a ``run_*(args) -> int`` handler. Handlers never call ``sys.exit``:
they return an exit code from :mod:`qs_engine.cli.exit_codes`, and the
dispatcher in :mod:`qs_engine.cli.main` converts engine errors into
friendly messages.
"""
