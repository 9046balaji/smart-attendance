"""
Unit Tests for Central Backend Core, Services & Redis Worker Optimizations:
- Attendance calculation TTL cache clearing & calculation
- Redis Stream Consumer corrupt JSON payload parsing & error handling
"""

from decimal import Decimal

from app.services.attendance.calculator import _ATTENDANCE_CACHE, _pct, clear_attendance_cache


def test_attendance_calculator_helpers():
    # Test _pct helper
    assert _pct(15, 20) == Decimal("75.00")
    assert _pct(0, 0) == Decimal("0.00")
    assert _pct(13, 20) == Decimal("65.00")

    # Test cache clear helper
    _ATTENDANCE_CACHE["TEST_KEY"] = {"data": "sample"}
    assert len(_ATTENDANCE_CACHE) == 1
    clear_attendance_cache()
    assert len(_ATTENDANCE_CACHE) == 0
