"""``master-data`` command group: verification statistics and records."""

from __future__ import annotations

from ...master_data.repository import MasterDataRepository
from ..dashboard import _aggregate_verification
from ..exit_codes import EXIT_OK

_STATUS_ORDER = ("VERIFIED", "NEEDS_VERIFICATION", "PROVISIONAL")


def _counts(records) -> dict:
    counts = {status: 0 for status in _STATUS_ORDER}
    for record in records:
        status = record.get("verification_status", "NEEDS_VERIFICATION")
        if status in counts:
            counts[status] += 1
    return counts


def run_stats(args) -> int:
    """Print verification counts per domain plus the overall total."""
    repo = MasterDataRepository()
    rows = []
    totals = {status: 0 for status in _STATUS_ORDER}
    for domain in repo.domains():
        counts = _counts(repo.list(domain))
        for status in _STATUS_ORDER:
            totals[status] += counts[status]
        rows.append((domain, counts))

    width = max([len(name) for name, _ in rows] or [0])
    print("Master-data verification status")
    print(f"  {'domain':<{width}}  VERIFIED  NEEDS  PROVISIONAL  total")
    for domain, counts in rows:
        total = sum(counts.values())
        print(f"  {domain:<{width}}  {counts['VERIFIED']:>8}  "
              f"{counts['NEEDS_VERIFICATION']:>5}  "
              f"{counts['PROVISIONAL']:>11}  {total:>5}")
    grand = sum(totals.values())
    print(f"  {'TOTAL':<{width}}  {totals['VERIFIED']:>8}  "
          f"{totals['NEEDS_VERIFICATION']:>5}  "
          f"{totals['PROVISIONAL']:>11}  {grand:>5}")
    print("  Status: read-only; unverified records are never invented.")
    return EXIT_OK


def run_list(args) -> int:
    """Print records from one domain, optionally filtered by status."""
    repo = MasterDataRepository()
    records = repo.list(args.domain)
    if args.status:
        records = [r for r in records
                   if r.get("verification_status") == args.status]
    shown = records[:args.limit] if args.limit else records
    version = repo.table_version(args.domain)
    print(f"domain: {args.domain}  table_version: {version or '(none)'}  "
          f"records: {len(records)}"
          + (f"  showing: {len(shown)}" if shown != records else ""))
    for record in shown:
        status = record.get("verification_status", "NEEDS_VERIFICATION")
        name = str(record.get("name", "") or "")
        print(f"  {record.get('key', ''):<32} {status:<20} {name}")
    if not shown:
        print("  (no records matched)")
    return EXIT_OK


def register(subparsers) -> None:
    """Attach the ``master-data`` group to the top-level parser."""
    group = subparsers.add_parser(
        "master-data",
        help="master-data verification status and record listing")
    commands = group.add_subparsers(dest="action", metavar="<action>",
                                    required=True)

    stats = commands.add_parser(
        "stats", help="verification counts per master-data domain")
    stats.set_defaults(func=run_stats)

    listing = commands.add_parser("list", help="list records in a domain")
    listing.add_argument("--domain", required=True,
                         help="master-data domain, e.g. materials")
    listing.add_argument("--status", choices=_STATUS_ORDER, default=None,
                         help="only records with this verification status")
    listing.add_argument("--limit", type=int, default=20,
                         help="maximum rows to print (0 = all; default 20)")
    listing.set_defaults(func=run_list)
