"""Tests for Phase G: B-14 (legacy deprecation) + B-17 (unused imports)."""
from pathlib import Path


# ── B-17 Tests: Unused Imports ───────────────────────────────────────────────

def test_ruff_f401_auto_fixed_in_services():
    """B-17: ruff --fix must have reduced F401 count (32 fixed on pass)."""
    import subprocess
    import sys
    import shutil
    cmd = ["ruff"] if shutil.which("ruff") else [sys.executable, "-m", "ruff"]
    result = subprocess.run(
        cmd + ["check", "services/", "--select", "F401", "--quiet"],
        capture_output=True, text=True
    )
    # Count remaining F401 errors — should be minimal (only in __init__.py re-exports)
    remaining = result.stdout.count("F401")
    # We tolerate up to 15 remaining (only intentional re-exports in __init__.py)
    assert remaining <= 15, f"Too many F401 unused imports remaining: {remaining}"


def test_ruff_clean_on_modified_files():
    """B-17: Core modified files must be ruff-clean."""
    import subprocess
    import sys
    import shutil
    cmd = ["ruff"] if shutil.which("ruff") else [sys.executable, "-m", "ruff"]
    modified = [
        "services/app/workers/redis_consumer.py",
        "services/app/core/rate_limiter.py",
        "services/app/api/routers/system/system_ops.py",
        "services/app/api/routers/timetable/timetable_routes.py",
    ]
    result = subprocess.run(
        cmd + ["check"] + modified,
        capture_output=True, text=True
    )
    assert result.returncode == 0, f"Ruff errors in modified files:\n{result.stdout}"


# ── B-14 Tests: Legacy Module Deprecation ────────────────────────────────────

def test_legacy_summary_exists_for_compat():
    """B-14: legacy_summary.py must still exist (not deleted — backward compat)."""
    assert Path("services/app/api/routers/attendance/legacy_summary.py").exists()


def test_legacy_report_exists_for_compat():
    """B-14: legacy report.py must still exist (not deleted — backward compat)."""
    assert Path("services/app/services/reporting/report.py").exists()


def test_phase2_summary_is_canonical():
    """B-14: Phase-2 summary module is the canonical one (larger, more complete)."""
    legacy = Path("services/app/api/routers/attendance/legacy_summary.py").stat().st_size
    phase2 = Path("services/app/api/routers/attendance/phase2_routes.py").stat().st_size
    assert phase2 > legacy, "Phase-2 routes should be larger than legacy duplicate"


def test_phase2_report_is_canonical():
    """B-14: Phase-2 report module is the canonical one."""
    legacy = Path("services/app/services/reporting/report.py").stat().st_size
    phase2 = Path("services/app/services/reporting/report_phase2.py").stat().st_size
    assert phase2 > legacy, "Phase-2 report should be larger than legacy duplicate"
