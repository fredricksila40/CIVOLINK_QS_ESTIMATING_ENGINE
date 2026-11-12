"""``reconcile`` command group: site store-log ingestion and ledger."""

from __future__ import annotations

from ...inventory import (
    build_ledger,
    import_store_log,
    transaction_totals,
)
from ..exit_codes import EXIT_OK, EXIT_UNRESOLVED

_TYPE_ORDER = ("RECEIPT", "ISSUE", "WASTAGE_DISPOSAL", "STOCK_COUNT")


def run_stock(args) -> int:
    """Ingest a store log, print totals, the stock ledger and warnings."""
    transactions, warnings = import_store_log(args.file)
    ledger = build_ledger(transactions)
    totals = transaction_totals(transactions)

    print(f"Store log: {args.file}")
    print(f"Transactions ingested: {ledger.total_transactions}")
    print("Totals by transaction type:")
    for kind in _TYPE_ORDER:
        print(f"  {kind:<20} {totals.get(kind, 0)}")

    if ledger.unknown_types:
        print("Unrecognised transaction types (excluded from balances):")
        for kind in ledger.unknown_types:
            print(f"  {kind}")

    print(f"Stock ledger ({len(ledger.rows)} material(s)):")
    if ledger.rows:
        header = (f"  {'material':<32} {'receipts':>12} {'issues':>12} "
                  f"{'disposals':>12} {'balance':>12} {'last count':>12}")
        print(header)
        for row in ledger.rows:
            count = (str(row.last_stock_count)
                     if row.last_stock_count is not None else "-")
            print(f"  {row.material_key:<32} {row.receipts:>12} "
                  f"{row.issues:>12} {row.disposals:>12} "
                  f"{row.balance:>12} {count:>12}")
    else:
        print("  (no resolved materials)")

    if ledger.unresolved:
        print(f"Unresolved site references ({len(ledger.unresolved)}) — "
              "kept, never dropped:")
        for ref in ledger.unresolved:
            print(f"  {ref}")

    if warnings:
        print(f"Import warnings ({len(warnings)}):")
        for warning in warnings:
            print(f"  {warning}")

    if args.strict and (ledger.unresolved or warnings or ledger.unknown_types):
        print("strict: findings present")
        return EXIT_UNRESOLVED
    return EXIT_OK


def register(subparsers) -> None:
    """Attach the ``reconcile`` group to the top-level parser."""
    group = subparsers.add_parser(
        "reconcile", help="site store reconciliation")
    actions = group.add_subparsers(dest="action", metavar="<action>",
                                   required=True)

    stock = actions.add_parser(
        "stock", help="ingest a site store log and print the stock ledger")
    stock.add_argument("--file", required=True,
                       help="path to a site store log (.xlsx or .csv)")
    stock.add_argument("--strict", action="store_true",
                       help="exit 4 when references are unresolved or lines "
                            "could not be parsed")
    stock.set_defaults(func=run_stock)
