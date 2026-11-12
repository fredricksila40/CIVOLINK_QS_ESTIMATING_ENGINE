"""Inventory domain coverage: façade identity + store-ledger arithmetic.

The ``qs_engine.inventory`` package is a domain façade over the
reconciliation importer/models plus the ledger view. These tests pin
both: the façade must re-export the real implementations (not copies),
and the ledger must keep the reconciliation invariants — exact Decimal
arithmetic, unresolved references retained, unknown types never allowed
to move a balance, and no invented stock count.
"""

from decimal import Decimal

from qs_engine.inventory import (
    ISSUE,
    RECEIPT,
    STOCK_COUNT,
    TRANSACTION_TYPES,
    WASTAGE_DISPOSAL,
    InventoryLedger,
    MaterialLedgerRow,
    StockTransaction,
    build_ledger,
    import_store_log,
    resolve_reference,
    transaction_totals,
)
from qs_engine.reconciliation import importer as reconciliation_importer
from qs_engine.reconciliation import models as reconciliation_models


def _txn(date, kind, ref, qty, unit="m3", resolved="river_sand"):
    return StockTransaction(
        date=date, transaction_type=kind, material_ref=ref,
        quantity=Decimal(qty), unit=unit, resolved_key=resolved)


# --- façade identity ------------------------------------------------------------

def test_façade_reexports_are_the_original_objects():
    assert import_store_log is reconciliation_importer.import_store_log
    assert transaction_totals is reconciliation_importer.transaction_totals
    assert resolve_reference is reconciliation_importer.resolve_reference
    assert StockTransaction is reconciliation_models.StockTransaction
    assert build_ledger.__module__ == "qs_engine.inventory.ledger"


def test_transaction_type_constants():
    assert (RECEIPT, ISSUE, WASTAGE_DISPOSAL, STOCK_COUNT) \
        == TRANSACTION_TYPES


# --- ledger arithmetic ----------------------------------------------------------

def test_ledger_balances_receipts_issues_and_disposals():
    ledger = build_ledger([
        _txn("2026-09-01", RECEIPT, "river_sand", "100"),
        _txn("2026-09-02", ISSUE, "river_sand", "60"),
        _txn("2026-09-03", WASTAGE_DISPOSAL, "river_sand", "5"),
    ])
    assert len(ledger.rows) == 1
    row = ledger.rows[0]
    assert row.material_key == "river_sand"
    assert row.receipts == Decimal("100")
    assert row.issues == Decimal("60")
    assert row.disposals == Decimal("5")
    assert row.balance == Decimal("35")
    assert row.transaction_count == 3
    assert row.last_stock_count is None  # never invented
    assert ledger.unresolved == ()
    assert ledger.total_transactions == 3


def test_ledger_groups_by_material_and_sorts_by_key():
    ledger = build_ledger([
        _txn("2026-09-01", ISSUE, "a", "1", resolved="river_sand"),
        _txn("2026-09-01", ISSUE, "b", "2", resolved="quarry_dust"),
        _txn("2026-09-01", ISSUE, "c", "3", resolved="ballast_20mm"),
    ])
    assert [row.material_key for row in ledger.rows] == [
        "ballast_20mm", "quarry_dust", "river_sand"]


def test_stock_count_is_a_level_and_latest_date_wins():
    ledger = build_ledger([
        _txn("2026-09-10", STOCK_COUNT, "river_sand", "40"),
        _txn("2026-09-05", STOCK_COUNT, "river_sand", "30"),
        _txn("2026-09-06", ISSUE, "river_sand", "12"),
    ])
    row = ledger.rows[0]
    assert row.last_stock_count == Decimal("40")
    # a count never enters the balance
    assert row.balance == Decimal("-12")


def test_unresolved_references_are_reported_not_ledgered():
    ledger = build_ledger([
        _txn("2026-09-01", RECEIPT, "river_sand", "10"),
        _txn("2026-09-02", ISSUE, "mystery_item", "3", resolved=None),
        _txn("2026-09-03", ISSUE, "another_unknown", "4", resolved=""),
    ])
    assert [row.material_key for row in ledger.rows] == ["river_sand"]
    assert ledger.unresolved == ("another_unknown", "mystery_item")
    assert ledger.total_transactions == 3


def test_unknown_transaction_type_never_moves_a_balance():
    ledger = build_ledger([
        _txn("2026-09-01", RECEIPT, "river_sand", "10"),
        _txn("2026-09-02", "ADJUSTMENT", "river_sand", "999"),
    ])
    row = ledger.rows[0]
    assert row.balance == Decimal("10")
    assert row.transaction_count == 2
    assert ledger.unknown_types == ("ADJUSTMENT",)


def test_mixed_units_are_surfaced():
    ledger = build_ledger([
        _txn("2026-09-01", RECEIPT, "river_sand", "10", unit="m3"),
        _txn("2026-09-02", RECEIPT, "river_sand", "5", unit="tonne"),
    ])
    assert ledger.rows[0].units == ("m3", "tonne")


def test_float_quantities_are_rejected_at_the_boundary():
    import pytest
    with pytest.raises(TypeError):
        StockTransaction("2026-09-01", ISSUE, "river_sand", 1.5)


def test_empty_log_yields_empty_ledger():
    ledger = build_ledger([])
    assert ledger == InventoryLedger()
    assert ledger.rows == ()
    assert ledger.total_transactions == 0


def test_ledger_totals_agree_with_transaction_totals():
    transactions = [
        _txn("2026-09-01", RECEIPT, "river_sand", "100"),
        _txn("2026-09-02", ISSUE, "river_sand", "60"),
    ]
    ledger = build_ledger(transactions)
    totals = transaction_totals(transactions)
    assert ledger.rows[0].receipts == totals[RECEIPT]
    assert ledger.rows[0].issues == totals[ISSUE]
