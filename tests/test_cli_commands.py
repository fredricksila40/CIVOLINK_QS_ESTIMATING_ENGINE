"""Unified CLI coverage: dispatcher, subcommands, exit codes, shim.

Runs the dispatcher in-process (fast, capture-friendly) and probes the
two ``python -m`` front doors in a subprocess, so the interface
contract is verified the way users actually invoke it.

Security tests monkeypatch ``USER_CONFIG_PATH`` into ``tmp_path``: no
PIN material is ever written to the repository's data directory.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from qs_engine.cli import EXIT_ERROR, EXIT_FAILED, EXIT_OK, EXIT_UNRESOLVED
from qs_engine.cli import main
from qs_engine.cli import _aggregate_verification
from qs_engine.core import security

ENGINE_ROOT = Path(__file__).parent.parent

CONCRETE_OVERRIDES = [
    "--override", "dry_factor=1.54",
    "--override", "cement_ratio=1",
    "--override", "sand_ratio=2",
    "--override", "aggregate_ratio=4",
    "--override", "wc_ratio=0.55",
    "--override", "cement_density_kg_per_m3=1440",
    "--override", "sand_density_kg_per_m3=1600",
    "--override", "aggregate_density_kg_per_m3=1500",
    "--override", "water_density_kg_per_L=1",
    "--override", "bag_mass_kg=50",
]


def _write_store_log(path: Path) -> Path:
    path.write_text(
        "Date,Transaction Type,Material,Quantity,Unit,Document Ref\n"
        "2026-09-01,RECEIPT,river_sand,100,m3,GRN-1\n"
        "2026-09-02,ISSUE,River Sand,60,m3,IV-1\n"
        "2026-09-03,ISSUE,unknown_widget,5,pcs,IV-2\n"
        "2026-09-04,WASTAGE_DISPOSAL,river_sand,5,m3,WD-1\n"
        "2026-09-05,STOCK_COUNT,river_sand,40,m3,SC-1\n"
        "2026-09-06,ADJUSTMENT,river_sand,1,m3,AJ-1\n",
        encoding="utf-8")
    return path


@pytest.fixture()
def isolated_config(tmp_path, monkeypatch):
    """Point the security config at a throwaway file."""
    target = tmp_path / "user_config.json"
    monkeypatch.setattr(security, "USER_CONFIG_PATH", target)
    return target


# --- dispatcher ----------------------------------------------------------------

def test_no_arguments_prints_dashboard(capsys):
    assert main([]) == EXIT_OK
    assert "CIVOLINK QS Estimating Engine" in capsys.readouterr().out


@pytest.mark.parametrize("flag", ["-d", "--dashboard"])
def test_legacy_dashboard_flags(flag, capsys):
    assert main([flag]) == EXIT_OK
    assert "CIVOLINK QS Estimating Engine" in capsys.readouterr().out


def test_explicit_dashboard_subcommand(capsys):
    assert main(["dashboard"]) == EXIT_OK
    assert "Dashboard" in capsys.readouterr().out


def test_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    assert exit_info.value.code == 0
    assert "reconcile" in capsys.readouterr().out


def test_unknown_command_is_usage_error(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["definitely-not-a-command"])
    assert exit_info.value.code == 2


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert "CIVOLINK QS" in capsys.readouterr().out


# --- master-data ---------------------------------------------------------------

def test_master_data_stats(capsys):
    assert main(["master-data", "stats"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "materials" in out and "TOTAL" in out


def test_master_data_list(capsys):
    assert main(["master-data", "list", "--domain", "materials",
                 "--limit", "3"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "portland_cement_42_5" in out
    assert "showing: 3" in out


def test_master_data_list_unknown_domain_fails_closed(capsys):
    assert main(["master-data", "list", "--domain", "nope"]) == EXIT_ERROR
    assert "error:" in capsys.readouterr().err


def test_aggregate_verification_still_importable():
    """The original single-module helper keeps its name for old callers."""
    from qs_engine.master_data.repository import MasterDataRepository
    counts = _aggregate_verification(MasterDataRepository())
    assert set(counts) == {"VERIFIED", "NEEDS_VERIFICATION", "PROVISIONAL"}
    assert sum(counts.values()) == 72


# --- qs calculate --------------------------------------------------------------

def test_qs_calculate_mix_with_verified_data(capsys):
    assert main(["qs", "calculate", "mix", "--designation", "C25/30",
                 "--volume", "10"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "cement bags (50 kg)" in out
    assert "10.50" in out  # 10 m3 + 5% wastage, quantized at 2 dp


def test_qs_calculate_mix_unknown_designation(capsys):
    assert main(["qs", "calculate", "mix", "--designation", "C99/99",
                 "--volume", "1"]) == EXIT_ERROR
    assert "Unknown mix designation" in capsys.readouterr().err


def test_qs_calculate_concrete_fails_closed_without_overrides(capsys):
    code = main(["qs", "calculate", "concrete", "--length", "5",
                 "--width", "4", "--thickness", "0.15",
                 "--class", "class_c25"])
    assert code == EXIT_ERROR
    assert "NEEDS_VERIFICATION" in capsys.readouterr().err


def test_qs_calculate_concrete_with_complete_overrides(capsys):
    code = main(["qs", "calculate", "concrete", "--length", "5",
                 "--width", "4", "--thickness", "0.15",
                 "--class", "class_c25", "--element", "slab"]
                + CONCRETE_OVERRIDES)
    assert code == EXIT_OK
    out = capsys.readouterr().out
    assert "wet volume" in out and "3.00 m3" in out
    assert "bags (ordering)" in out


def test_qs_calculate_concrete_partial_override_still_fails_closed(capsys):
    code = main(["qs", "calculate", "concrete", "--length", "5",
                 "--width", "4", "--thickness", "0.15",
                 "--class", "class_c25",
                 "--override", "dry_factor=1.54"])
    assert code == EXIT_ERROR
    assert "lacks verified values" in capsys.readouterr().err


def test_qs_override_rejects_unknown_field():
    with pytest.raises(SystemExit) as exit_info:
        main(["qs", "calculate", "concrete", "--length", "5",
              "--width", "4", "--thickness", "0.15",
              "--class", "class_c25", "--override", "nonsense=1"])
    assert exit_info.value.code == 2


def test_qs_override_rejects_float_syntax():
    with pytest.raises(SystemExit) as exit_info:
        main(["qs", "calculate", "concrete", "--length", "5",
              "--width", "4", "--thickness", "0.15",
              "--class", "class_c25", "--override", "dry_factor=1.54.1"])
    assert exit_info.value.code == 2


def test_qs_calculate_masonry_fails_closed_without_overrides(capsys):
    code = main(["qs", "calculate", "masonry", "--length", "10",
                 "--height", "3", "--unit-key", "concrete_block_200mm"])
    assert code == EXIT_ERROR
    assert "NEEDS_VERIFICATION" in capsys.readouterr().err


def test_qs_bare_invocation_is_usage_error():
    with pytest.raises(SystemExit) as exit_info:
        main(["qs"])
    assert exit_info.value.code == 2


# --- reconcile -----------------------------------------------------------------

def test_reconcile_stock_ingests_and_ledgers(tmp_path, capsys):
    log = _write_store_log(tmp_path / "store.csv")
    assert main(["reconcile", "stock", "--file", str(log)]) == EXIT_OK
    out = capsys.readouterr().out
    assert "Transactions ingested: 6" in out
    assert "river_sand" in out
    assert "unknown_widget" in out       # unresolved, never dropped
    assert "ADJUSTMENT" in out           # unknown type, excluded from balances


def test_reconcile_stock_strict_reports_findings(tmp_path, capsys):
    log = _write_store_log(tmp_path / "store.csv")
    code = main(["reconcile", "stock", "--file", str(log), "--strict"])
    assert code == EXIT_UNRESOLVED
    assert "strict: findings present" in capsys.readouterr().out


def test_reconcile_stock_missing_file_fails_closed(tmp_path, capsys):
    code = main(["reconcile", "stock",
                 "--file", str(tmp_path / "absent.csv")])
    assert code == EXIT_ERROR
    assert "Store log not found" in capsys.readouterr().err


# --- security ------------------------------------------------------------------

def test_security_status_prints_policy(isolated_config, capsys):
    assert main(["security", "status"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "PIN policy" in out
    assert "PBKDF2-HMAC-SHA256" in out
    assert not isolated_config.exists()  # status never writes


def test_verify_pin_without_configuration(isolated_config, capsys):
    assert main(["security", "verify-pin", "--pin", "123456"]) == EXIT_ERROR
    assert "no operational PIN configured" in capsys.readouterr().err


def test_verify_pin_accepts_correct_pin(isolated_config, capsys):
    from qs_engine.core.security import SessionContext
    SessionContext().set_operational_pin("123456")
    assert main(["security", "verify-pin", "--pin", "123456"]) == EXIT_OK
    assert "PIN verified" in capsys.readouterr().out


def test_verify_pin_rejects_wrong_pin(isolated_config, capsys):
    from qs_engine.core.security import SessionContext
    SessionContext().set_operational_pin("123456")
    assert main(["security", "verify-pin", "--pin", "654321"]) == EXIT_FAILED
    assert "PIN rejected" in capsys.readouterr().err


def test_verify_pin_lockout_after_threshold(isolated_config, capsys):
    from qs_engine.core.security import PIN_LOCKOUT_THRESHOLD, SessionContext
    SessionContext().set_operational_pin("123456")
    for _ in range(PIN_LOCKOUT_THRESHOLD):
        assert main(["security", "verify-pin", "--pin", "000000"]) \
            == EXIT_FAILED
    capsys.readouterr()
    assert main(["security", "verify-pin", "--pin", "123456"]) == EXIT_FAILED
    assert "locked out" in capsys.readouterr().err


def test_verify_pin_uses_environment_when_flag_absent(isolated_config,
                                                      monkeypatch, capsys):
    from qs_engine.core.security import SessionContext
    SessionContext().set_operational_pin("123456")
    monkeypatch.setenv("CIVOLINK_PIN", "123456")
    assert main(["security", "verify-pin"]) == EXIT_OK
    assert "PIN verified" in capsys.readouterr().out


# --- front doors ---------------------------------------------------------------

def test_civolink_shim_delegates_to_engine_cli():
    import civolink
    import qs_engine
    import qs_engine.cli as engine_cli
    assert civolink.main is engine_cli.main
    assert civolink.__version__ == qs_engine.__version__


def test_python_m_civolink_help():
    proc = subprocess.run(
        [sys.executable, "-m", "civolink", "--help"],
        cwd=str(ENGINE_ROOT), capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0
    for command in ("dashboard", "master-data", "qs", "reconcile",
                    "security"):
        assert command in proc.stdout


def test_python_m_qs_engine_cli_dashboard():
    proc = subprocess.run(
        [sys.executable, "-m", "qs_engine.cli"],
        cwd=str(ENGINE_ROOT), capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0
    assert "CIVOLINK QS Estimating Engine" in proc.stdout


def test_python_m_civolink_runs_dashboard_by_default():
    proc = subprocess.run(
        [sys.executable, "-m", "civolink"],
        cwd=str(ENGINE_ROOT), capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0
    assert "Dashboard" in proc.stdout
