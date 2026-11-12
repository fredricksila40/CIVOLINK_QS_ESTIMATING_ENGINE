"""Inventory & store-management domain (construction store ledger).

One entry point for everything a storekeeper works with: site store-log
ingestion, material reference resolution, per-material stock ledgers,
transaction totals and the reconciliation models that describe them.

The domain's code lives where the engine already keeps it — ingestion
and totals in :mod:`qs_engine.reconciliation.importer`, models in
:mod:`qs_engine.reconciliation.models`, the workbook reader in
:mod:`qs_engine.adapters.excel.store_log` (openpyxl is confined to
``adapters/`` by the import-boundary suite). This package re-exports
that surface under the inventory name and adds the ledger view
(:func:`build_ledger`), so callers never have to know which module owns
which concern::

    from qs_engine.inventory import import_store_log, build_ledger

    transactions, warnings = import_store_log("site_store_log.csv")
    ledger = build_ledger(transactions)

Invariants (inherited, never relaxed): exact ``Decimal`` quantities,
floats rejected at the boundary, unresolved site references reported
rather than dropped, and no value ever invented to fill a gap.
"""

from ..reconciliation.importer import (
    import_store_log,
    resolve_reference,
    transaction_totals,
)
from ..reconciliation.models import (
    ISSUE,
    RECEIPT,
    STOCK_COUNT,
    TRANSACTION_TYPES,
    WASTAGE_DISPOSAL,
    MaterialVarianceRow,
    StockTransaction,
    StoreReconciliationSummary,
)
from .ledger import InventoryLedger, MaterialLedgerRow, build_ledger

__all__ = [
    "build_ledger",
    "import_store_log",
    "InventoryLedger",
    "ISSUE",
    "MaterialLedgerRow",
    "MaterialVarianceRow",
    "RECEIPT",
    "resolve_reference",
    "StockTransaction",
    "STOCK_COUNT",
    "StoreReconciliationSummary",
    "transaction_totals",
    "TRANSACTION_TYPES",
    "WASTAGE_DISPOSAL",
]
