"""Store ledger: per-material movement totals for site store logs.

The ledger is the inventory-side view of the stock-transaction log —
receipts in, issues out, wastage disposals out, and the resulting
running balance, grouped by the resolver's canonical material key.

Invariants inherited from the reconciliation domain:

* every quantity is an exact ``decimal.Decimal`` (floats are rejected
  at the ``StockTransaction`` boundary);
* an unresolved site reference is never dropped or silently merged —
  it is reported in ``InventoryLedger.unresolved``;
* no value is invented: a material with no stock count keeps
  ``last_stock_count = None``, never zero;
* a transaction type outside :data:`TRANSACTION_TYPES` never affects a
  balance — it is counted and reported in
  ``InventoryLedger.unknown_types`` so the log still fails closed.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, Optional, Tuple

from ..reconciliation.models import (
    ISSUE,
    RECEIPT,
    STOCK_COUNT,
    WASTAGE_DISPOSAL,
    StockTransaction,
)

_ZERO = Decimal("0")


@dataclass(frozen=True)
class MaterialLedgerRow:
    """One material's movement summary.

    ``balance = receipts - issues - disposals`` (stock counts are a
    level, not a flow, so they never enter the balance). ``units``
    lists every distinct non-empty unit recorded against the material;
    more than one entry means the site log mixed units for this key and
    the balance must be read per unit.
    """

    material_key: str
    receipts: Decimal
    issues: Decimal
    disposals: Decimal
    balance: Decimal
    last_stock_count: Optional[Decimal]
    transaction_count: int
    units: Tuple[str, ...] = ()


@dataclass(frozen=True)
class InventoryLedger:
    """Whole-log ledger result: resolved rows plus everything that could
    not be resolved, classified or unit-consistently aggregated."""

    rows: Tuple[MaterialLedgerRow, ...] = ()
    unresolved: Tuple[str, ...] = ()
    unknown_types: Tuple[str, ...] = ()
    total_transactions: int = 0


def build_ledger(
    transactions: Iterable[StockTransaction],
) -> InventoryLedger:
    """Aggregate store transactions into a per-material ledger.

    Transactions are grouped by ``resolved_key``. Lines with no
    resolved key are excluded from the rows and reported in
    ``unresolved`` (sorted, de-duplicated) so a site log that references
    unknown materials still surfaces in the output.
    """
    totals = {}
    counts = {}
    units = {}
    counts_by_key = {}
    unresolved = set()
    unknown_types = set()
    seen = 0

    for txn in transactions:
        seen += 1
        key = txn.resolved_key or ""
        if not key:
            unresolved.add(txn.material_ref)
            continue
        bucket = totals.setdefault(
            key, {"receipts": _ZERO, "issues": _ZERO, "disposals": _ZERO})
        counts[key] = counts.get(key, 0) + 1
        if txn.unit:
            units.setdefault(key, set()).add(txn.unit)

        kind = txn.transaction_type
        if kind == RECEIPT:
            bucket["receipts"] += txn.quantity
        elif kind == ISSUE:
            bucket["issues"] += txn.quantity
        elif kind == WASTAGE_DISPOSAL:
            bucket["disposals"] += txn.quantity
        elif kind == STOCK_COUNT:
            previous = counts_by_key.get(key)
            if previous is None or txn.date >= previous[0]:
                counts_by_key[key] = (txn.date, txn.quantity)
        else:
            unknown_types.add(kind)

    rows = []
    for key in sorted(totals):
        bucket = totals[key]
        count = counts_by_key.get(key)
        rows.append(MaterialLedgerRow(
            material_key=key,
            receipts=bucket["receipts"],
            issues=bucket["issues"],
            disposals=bucket["disposals"],
            balance=(bucket["receipts"] - bucket["issues"]
                     - bucket["disposals"]),
            last_stock_count=count[1] if count else None,
            transaction_count=counts[key],
            units=tuple(sorted(units.get(key, ()))),
        ))

    return InventoryLedger(
        rows=tuple(rows),
        unresolved=tuple(sorted(unresolved)),
        unknown_types=tuple(sorted(unknown_types)),
        total_transactions=seen,
    )
