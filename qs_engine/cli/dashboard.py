"""Read-only dashboard command (the original CLI surface).

Prints take-off line counts and master-data verification status
aggregated across every domain — no display, no network, no writes.
"""

from __future__ import annotations

from ..master_data.repository import MasterDataRepository
from ..ui.session import TakeoffSession


def _aggregate_verification(repo: MasterDataRepository) -> dict[str, int]:
    """Count verification_status across EVERY master-data domain.

    Returns a dict with keys: VERIFIED, NEEDS_VERIFICATION, PROVISIONAL.
    Domains come from repository.domains() so new tables are counted
    automatically — the dashboard never under-reports unverified data.
    """
    counts: dict[str, int] = {
        "VERIFIED": 0,
        "NEEDS_VERIFICATION": 0,
        "PROVISIONAL": 0,
    }
    for domain in repo.domains():
        records = repo.list(domain)
        for rec in records:
            vs = rec.get("verification_status", "NEEDS_VERIFICATION")
            if vs in counts:
                counts[vs] += 1
    return counts


def _format_dashboard(session: TakeoffSession, repo: MasterDataRepository) -> str:
    """Build a read-only dashboard summary string."""
    verification = _aggregate_verification(repo)
    total_records = verification["VERIFIED"] + verification["NEEDS_VERIFICATION"] + verification["PROVISIONAL"]
    lines = [
        "=" * 50,
        "CIVOLINK QS Estimating Engine — Dashboard",
        "=" * 50,
        f"Take-off lines: {session.summary_counts()['lines']}",
        "",
        "Master-data verification status:",
        f"  VERIFIED:   {verification['VERIFIED']}",
        f"  NEEDS_VERIFICATION: {verification['NEEDS_VERIFICATION']}",
        f"  PROVISIONAL: {verification['PROVISIONAL']}",
        f"  Total records: {total_records}",
        "",
        "Status: read-only; no unverified figures invented.",
        "=" * 50,
    ]
    return "\n".join(lines)


def run_dashboard() -> int:
    """Print the dashboard summary and return a success exit code."""
    repo = MasterDataRepository()
    session = TakeoffSession()
    print(_format_dashboard(session, repo))
    return 0
