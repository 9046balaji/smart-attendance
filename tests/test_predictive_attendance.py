"""Test suite for Phase 4: Predictive Attendance Analytics & Early Warning System."""
from decimal import Decimal
from app.services.attendance.calculator import AttendanceCalculator


def test_predictive_attendance_perfect_history():
    calc = AttendanceCalculator(db=None)
    res = calc.predict_semester_end_attendance(
        current_attended=20,
        current_total=20,
        planned_future_sessions=40,
    )
    assert res["predicted_percentage"] == Decimal("100.00")
    assert res["at_risk_flag"] is False
    assert res["required_future_attended"] == 25  # 75% of 60 is 45; 45 - 20 = 25


def test_predictive_attendance_low_history_at_risk():
    calc = AttendanceCalculator(db=None)
    # Student attended 10/20 sessions (50%)
    res = calc.predict_semester_end_attendance(
        current_attended=10,
        current_total=20,
        planned_future_sessions=40,
    )
    # Projected: 10 + (0.5 * 40) = 30 / 60 = 50.00%
    assert res["predicted_percentage"] == Decimal("50.00")
    assert res["at_risk_flag"] is True
    # Target 75% of 60 = 45; 45 - 10 = 35 future sessions required
    assert res["required_future_attended"] == 35


def test_predictive_attendance_zero_total_handled():
    calc = AttendanceCalculator(db=None)
    res = calc.predict_semester_end_attendance(
        current_attended=0,
        current_total=0,
        planned_future_sessions=40,
    )
    assert res["predicted_percentage"] == Decimal("100.00")
    assert res["at_risk_flag"] is False
    assert res["required_future_attended"] == 0
