"""``security`` command group: PIN policy status and Tier-1 verification.

The PIN is never echoed back, never logged, and never written to a
file by this command. Prefer the interactive prompt or the
``CIVOLINK_PIN`` environment variable over ``--pin``: arguments are
visible to other processes in the same session.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from ...core.errors import ValidationError
from ...core.security import (
    PBKDF2_ITERATIONS,
    PIN_LOCKOUT_SECONDS,
    PIN_LOCKOUT_THRESHOLD,
    PIN_MAX_LEN,
    PIN_MIN_LEN,
    SessionContext,
)
from ..exit_codes import EXIT_ERROR, EXIT_FAILED, EXIT_OK, EXIT_USAGE

_STATUS_FIELDS = (
    ("role", "active role"),
    ("is_admin", "admin session"),
    ("is_super_admin", "owner (super-admin) session"),
    ("pin_configured", "operational PIN configured"),
    ("master_key_configured", "master recovery key configured"),
    ("failed_attempts", "failed PIN attempts"),
    ("lockout_remaining_seconds", "lockout remaining (s)"),
    ("support_email", "support email"),
)


def run_status(args) -> int:
    """Print the current session's security status and the PIN policy."""
    context = SessionContext()
    status = context.get_admin_status()
    print("Security status")
    width = max(len(label) for _, label in _STATUS_FIELDS)
    for key, label in _STATUS_FIELDS:
        value = status.get(key, "")
        if isinstance(value, bool):
            value = "yes" if value else "no"
        print(f"  {label:<{width}}  {value}")
    print("PIN policy")
    print(f"  {'length (digits)':<{width}}  {PIN_MIN_LEN}-{PIN_MAX_LEN}")
    print(f"  {'lockout threshold':<{width}}  {PIN_LOCKOUT_THRESHOLD} "
          "consecutive failures")
    print(f"  {'lockout duration':<{width}}  {PIN_LOCKOUT_SECONDS} seconds")
    print(f"  {'hashing':<{width}}  PBKDF2-HMAC-SHA256, "
          f"{PBKDF2_ITERATIONS} iterations")
    return EXIT_OK


def _read_pin(args) -> str:
    """Resolve the PIN from --pin, the environment, or a hidden prompt."""
    if args.pin:
        return args.pin
    from_env = os.environ.get("CIVOLINK_PIN")
    if from_env:
        return from_env
    try:
        return getpass.getpass("Operational PIN: ")
    except (EOFError, KeyboardInterrupt):
        print("error: no PIN supplied", file=sys.stderr)
        raise SystemExit(EXIT_USAGE) from None


def run_verify_pin(args) -> int:
    """Verify the operational (Tier 1) PIN against the stored hash."""
    context = SessionContext()
    try:
        status = context.get_admin_status()
    except ValidationError as exc:
        # get_admin_status() raises while the lockout window is open —
        # a locked session is a failed verification, not a domain error.
        print(f"PIN rejected: {exc}", file=sys.stderr)
        return EXIT_FAILED
    if not status.get("pin_configured"):
        print("error: no operational PIN configured", file=sys.stderr)
        return EXIT_ERROR
    pin = _read_pin(args)
    try:
        context.verify_operational_pin(pin)
    except ValidationError as exc:
        print(f"PIN rejected: {exc}", file=sys.stderr)
        return EXIT_FAILED
    print("PIN verified — Tier 1 (OPERATIONAL_ADMIN) for this session.")
    return EXIT_OK


def register(subparsers) -> None:
    """Attach the ``security`` group to the top-level parser."""
    group = subparsers.add_parser(
        "security", help="PIN policy status and PIN verification")
    actions = group.add_subparsers(dest="action", metavar="<action>",
                                   required=True)

    status = actions.add_parser(
        "status", help="show session security status and PIN policy")
    status.set_defaults(func=run_status)

    verify = actions.add_parser(
        "verify-pin", help="verify the operational (Tier 1) PIN")
    verify.add_argument("--pin", default="", metavar="DIGITS",
                        help="PIN to verify (prefer the prompt or "
                             "CIVOLINK_PIN; argv is world-readable)")
    verify.set_defaults(func=run_verify_pin)
