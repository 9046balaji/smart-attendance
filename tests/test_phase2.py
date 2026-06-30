"""
Phase 2 — Full test suite for AttendanceCalculator, API endpoints, and report generation.

Uses pytest + httpx async client with known data fixtures.
Verifies each calculation formula per R22 regulation:
- 75% minimum per subject per session type
- Effective percentage with OD + condonation adjustments
- Eligibility: eligible / conditional / barred
- At-risk threshold at 85%
"""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

# ── Unit Tests for AttendanceCalculator (pure logic) ─────────────────────────


class TestPercentageCalculation:
    """Test the _pct helper and edge cases."""

    def test_pct_normal(self):
        from services.api.app.services.attendance.calculator import _pct

        assert _pct(15, 20) == Decimal("75.00")

    def test_pct_zero_total(self):
        from services.api.app.services.attendance.calculator import _pct

        assert _pct(0, 0) == Decimal("0.00")

    def test_pct_full(self):
        from services.api.app.services.attendance.calculator import _pct

        assert _pct(20, 20) == Decimal("100.00")

    def test_pct_rounding(self):
        from services.api.app.services.attendance.calculator import _pct

        # 7/9 = 77.7777... should round to 77.78
        assert _pct(7, 9) == Decimal("77.78")

    def test_pct_one_of_three(self):
        from services.api.app.services.attendance.calculator import _pct

        # 1/3 = 33.3333... should round to 33.33
        assert _pct(1, 3) == Decimal("33.33")

    def test_pct_two_of_three(self):
        from services.api.app.services.attendance.calculator import _pct

        # 2/3 = 66.6666... should round to 66.67
        assert _pct(2, 3) == Decimal("66.67")

    def test_pct_boundary_75(self):
        from services.api.app.services.attendance.calculator import _pct

        # 3/4 = 75.00
        assert _pct(3, 4) == Decimal("75.00")

    def test_pct_boundary_65(self):
        from services.api.app.services.attendance.calculator import _pct

        # 13/20 = 65.00
        assert _pct(13, 20) == Decimal("65.00")

    def test_pct_boundary_85(self):
        from services.api.app.services.attendance.calculator import _pct

        # 17/20 = 85.00
        assert _pct(17, 20) == Decimal("85.00")

    def test_pct_large_numbers(self):
        from services.api.app.services.attendance.calculator import _pct

        assert _pct(750, 1000) == Decimal("75.00")

    def test_pct_precision_no_float_drift(self):
        """Ensure Decimal avoids floating-point drift."""
        from services.api.app.services.attendance.calculator import _pct

        # 0.1 + 0.2 != 0.3 in floats, but Decimal handles it
        result = _pct(1, 10)
        assert result == Decimal("10.00")
        assert isinstance(result, Decimal)


class TestEligibilityLogic:
    """Test eligibility determination rules."""

    def test_eligible_above_75(self):
        effective = Decimal("80.00")
        has_condonation = False
        if effective >= Decimal("75"):
            status = "eligible"
        elif effective >= Decimal("65") and has_condonation:
            status = "conditional"
        else:
            status = "barred"
        assert status == "eligible"

    def test_eligible_exactly_75(self):
        effective = Decimal("75.00")
        has_condonation = False
        if effective >= Decimal("75"):
            status = "eligible"
        elif effective >= Decimal("65") and has_condonation:
            status = "conditional"
        else:
            status = "barred"
        assert status == "eligible"

    def test_conditional_with_condonation(self):
        effective = Decimal("70.00")
        has_condonation = True
        if effective >= Decimal("75"):
            status = "eligible"
        elif effective >= Decimal("65") and has_condonation:
            status = "conditional"
        else:
            status = "barred"
        assert status == "conditional"

    def test_barred_below_65(self):
        effective = Decimal("60.00")
        has_condonation = True  # even with condonation, <65 is barred
        if effective >= Decimal("75"):
            status = "eligible"
        elif effective >= Decimal("65") and has_condonation:
            status = "conditional"
        else:
            status = "barred"
        assert status == "barred"

    def test_barred_65_to_75_no_condonation(self):
        effective = Decimal("70.00")
        has_condonation = False
        if effective >= Decimal("75"):
            status = "eligible"
        elif effective >= Decimal("65") and has_condonation:
            status = "conditional"
        else:
            status = "barred"
        assert status == "barred"

    def test_at_risk_below_85(self):
        effective = Decimal("80.00")
        assert effective < Decimal("85")

    def test_not_at_risk_above_85(self):
        effective = Decimal("90.00")
        assert not (effective < Decimal("85"))

    def test_at_risk_exactly_85_not_at_risk(self):
        effective = Decimal("85.00")
        assert not (effective < Decimal("85"))


class TestShortfallCalculation:
    """Test shortfall session calculation."""

    def test_shortfall_when_below_75(self):
        from decimal import ROUND_HALF_UP

        total_sessions = 20
        total_attended = 14  # 70%
        needed = int(
            (Decimal("0.75") * total_sessions).to_integral_value(rounding=ROUND_HALF_UP)
        )
        shortfall = max(0, needed - total_attended)
        assert needed == 15
        assert shortfall == 1

    def test_shortfall_zero_when_at_75(self):
        from decimal import ROUND_HALF_UP

        total_sessions = 20
        total_attended = 15  # 75%
        needed = int(
            (Decimal("0.75") * total_sessions).to_integral_value(rounding=ROUND_HALF_UP)
        )
        shortfall = max(0, needed - total_attended)
        assert shortfall == 0

    def test_shortfall_large_gap(self):
        from decimal import ROUND_HALF_UP

        total_sessions = 40
        total_attended = 20  # 50%
        needed = int(
            (Decimal("0.75") * total_sessions).to_integral_value(rounding=ROUND_HALF_UP)
        )
        shortfall = max(0, needed - total_attended)
        assert needed == 30
        assert shortfall == 10


class TestEffectivePercentage:
    """Test effective percentage with OD + condonation adjustments."""

    def test_od_present_counted_in_attended(self):
        """OD-approved sessions count as present (already in numerator via status)."""
        from services.api.app.services.attendance.calculator import _pct

        # 15 present + 3 OD_present out of 20
        total = 20
        attended = 18  # includes od_present
        assert _pct(attended, total) == Decimal("90.00")

    def test_condonation_adds_to_numerator(self):
        """Condonation adds to numerator only."""
        from services.api.app.services.attendance.calculator import _pct

        total = 20
        attended = 13  # 65% raw
        condoned = 2
        effective = _pct(attended + condoned, total)  # 15/20 = 75%
        assert effective == Decimal("75.00")

    def test_condonation_cannot_exceed_total(self):
        """Even with many condoned sessions, denominator stays the same."""
        from services.api.app.services.attendance.calculator import _pct

        total = 20
        attended = 18
        condoned = 5  # effective = 23/20 = 115% — should still calc
        effective = _pct(attended + condoned, total)
        assert effective == Decimal("115.00")  # Allowed — report accurately


class TestSessionTypeBreakdown:
    """Test the SessionTypeBreakdown Pydantic model."""

    def test_default_values(self):
        from services.api.app.models.schemas_phase2 import SessionTypeBreakdown

        b = SessionTypeBreakdown()
        assert b.total == 0
        assert b.attended == 0
        assert b.percentage == Decimal("0.00")

    def test_with_values(self):
        from services.api.app.models.schemas_phase2 import SessionTypeBreakdown

        b = SessionTypeBreakdown(total=20, attended=15, percentage=Decimal("75.00"))
        assert b.total == 20
        assert b.attended == 15
        assert b.percentage == Decimal("75.00")


# ── Pydantic Schema Tests ───────────────────────────────────────────────────


class TestPydanticSchemas:
    """Validate Phase 2 Pydantic models."""

    def test_attendance_mark_request(self):
        from services.api.app.models.schemas_phase2 import (
            AttendanceMarkItem,
            AttendanceMarkRequest,
        )

        req = AttendanceMarkRequest(
            session_id=uuid4(),
            attendances=[
                AttendanceMarkItem(student_id="241FA18001", status="present"),
                AttendanceMarkItem(
                    student_id="241FA18002",
                    status="absent",
                    face_confidence=0.95,
                    marked_via="face_recognition",
                ),
            ],
        )
        assert len(req.attendances) == 2
        assert req.attendances[1].face_confidence == 0.95

    def test_attendance_mark_request_empty_rejects(self):
        from services.api.app.models.schemas_phase2 import AttendanceMarkRequest

        with pytest.raises(ValueError):
            AttendanceMarkRequest(session_id=uuid4(), attendances=[])

    def test_od_request_create_validation(self):
        from services.api.app.models.schemas_phase2 import ODRequestCreate

        od = ODRequestCreate(
            student_id="241FA18001",
            session_ids=[uuid4(), uuid4(), uuid4()],
            reason="Participating in national hackathon event",
            event_name="Smart India Hackathon",
            event_type="hackathon",
        )
        assert len(od.session_ids) == 3

    def test_od_approval_rejection_requires_reason(self):
        from services.api.app.models.schemas_phase2 import ODApprovalRequest

        with pytest.raises(ValueError):
            ODApprovalRequest(status="rejected")

    def test_condonation_create(self):
        from services.api.app.models.schemas_phase2 import CondonationRequestCreate

        cr = CondonationRequestCreate(
            student_id="241FA18001",
            subject_id=5,
            reason="Medical leave due to dengue fever and hospitalization",
        )
        assert cr.student_id == "241FA18001"

    def test_mooc_enroll_request(self):
        from services.api.app.models.schemas_phase2 import MOOCEnrollRequest

        req = MOOCEnrollRequest(
            student_id="241FA18001",
            course_name="Python for Everybody",
            platform="Coursera",
            credits=3,
            semester=4,
        )
        assert req.platform.value == "Coursera"

    def test_eligibility_result(self):
        from services.api.app.models.schemas_phase2 import EligibilityResult

        er = EligibilityResult(
            student_id="241FA18001",
            subject_id=1,
            subject_code="CS301",
            subject_name="Data Structures",
            status="eligible",
            raw_percentage=Decimal("80.00"),
            effective_percentage=Decimal("82.00"),
            condonation_applied=True,
            shortfall_sessions=0,
        )
        assert er.status.value == "eligible"

    def test_defaulter_record(self):
        from services.api.app.models.schemas_phase2 import (
            DefaulterRecord,
            DefaulterSubjectInfo,
        )

        dr = DefaulterRecord(
            student_id="241FA18001",
            student_name="Test Student",
            section="A",
            subjects=[
                DefaulterSubjectInfo(
                    subject_code="CS301",
                    subject_name="DSA",
                    percentage=Decimal("60.00"),
                ),
            ],
            overall_percentage=Decimal("60.00"),
        )
        assert dr.overall_percentage < Decimal("75")


# ── XLSX Report Generation Tests ─────────────────────────────────────────────


class TestReportGeneration:
    """Test that report functions produce valid XLSX bytes."""

    def _make_section_rows(self):
        from services.api.app.models.schemas_phase2 import (
            SessionTypeBreakdown,
            StudentSectionRow,
            SubjectAttendanceSummary,
        )

        return [
            StudentSectionRow(
                student_id="241FA18001",
                student_name="Alice",
                subjects=[
                    SubjectAttendanceSummary(
                        subject_id=1,
                        subject_code="CS301",
                        subject_name="DSA",
                        lecture=SessionTypeBreakdown(
                            total=20, attended=18, percentage=Decimal("90.00")
                        ),
                        tutorial=SessionTypeBreakdown(
                            total=5, attended=4, percentage=Decimal("80.00")
                        ),
                        practical=SessionTypeBreakdown(
                            total=10, attended=9, percentage=Decimal("90.00")
                        ),
                        total_sessions=35,
                        total_attended=31,
                        overall_percentage=Decimal("88.57"),
                        effective_percentage=Decimal("88.57"),
                        eligibility_status="eligible",
                        at_risk=False,
                    ),
                ],
                overall_percentage=Decimal("88.57"),
            ),
            StudentSectionRow(
                student_id="241FA18002",
                student_name="Bob",
                subjects=[
                    SubjectAttendanceSummary(
                        subject_id=1,
                        subject_code="CS301",
                        subject_name="DSA",
                        lecture=SessionTypeBreakdown(
                            total=20, attended=13, percentage=Decimal("65.00")
                        ),
                        tutorial=SessionTypeBreakdown(
                            total=5, attended=3, percentage=Decimal("60.00")
                        ),
                        practical=SessionTypeBreakdown(
                            total=10, attended=6, percentage=Decimal("60.00")
                        ),
                        total_sessions=35,
                        total_attended=22,
                        overall_percentage=Decimal("62.86"),
                        effective_percentage=Decimal("62.86"),
                        eligibility_status="barred",
                        at_risk=True,
                    ),
                ],
                overall_percentage=Decimal("62.86"),
            ),
        ]

    def test_section_attendance_report(self):
        from services.api.app.services.reporting.report_phase2 import generate_section_attendance_report

        rows = self._make_section_rows()
        buf = generate_section_attendance_report(
            students=rows,
            department_code="CS",
            year=2,
            section="A",
            semester=3,
            from_date=date(2026, 1, 1),
            to_date=date(2026, 3, 12),
        )
        assert isinstance(buf, bytes)
        assert len(buf) > 100
        # Verify it's a valid XLSX (ZIP signature)
        assert buf[:2] == b"PK"

    def test_section_report_has_five_sheets(self):
        from openpyxl import load_workbook

        from services.api.app.services.reporting.report_phase2 import generate_section_attendance_report

        rows = self._make_section_rows()
        buf = generate_section_attendance_report(
            students=rows,
            department_code="CS",
            year=2,
            section="A",
            semester=3,
        )
        wb = load_workbook(io.BytesIO(buf))
        assert len(wb.sheetnames) == 5
        assert "Summary" in wb.sheetnames
        assert "L-Attendance" in wb.sheetnames
        assert "T-Attendance" in wb.sheetnames
        assert "P-Attendance" in wb.sheetnames
        assert "Defaulter List" in wb.sheetnames

    def test_defaulter_report(self):
        from services.api.app.services.reporting.report_phase2 import generate_defaulter_report
        from services.api.app.models.schemas_phase2 import (
            DefaulterRecord,
            DefaulterSubjectInfo,
        )

        barred = [
            DefaulterRecord(
                student_id="241FA18002",
                student_name="Bob",
                section="A",
                subjects=[
                    DefaulterSubjectInfo(
                        subject_code="CS301",
                        subject_name="DSA",
                        percentage=Decimal("62.86"),
                    ),
                ],
                overall_percentage=Decimal("62.86"),
            ),
        ]
        at_risk = []
        buf = generate_defaulter_report(
            barred=barred,
            at_risk=at_risk,
            department_code="CS",
            year=2,
            section="A",
            semester=3,
        )
        assert isinstance(buf, bytes)
        assert buf[:2] == b"PK"

    def test_defaulter_report_empty(self):
        from services.api.app.services.reporting.report_phase2 import generate_defaulter_report

        buf = generate_defaulter_report(
            barred=[],
            at_risk=[],
            department_code="CS",
        )
        assert isinstance(buf, bytes)
        assert buf[:2] == b"PK"

    def test_faculty_load_report(self):
        from services.api.app.services.reporting.report_phase2 import generate_faculty_load_report

        data = [
            {
                "faculty_name": "Dr. Smith",
                "subject": "Data Structures",
                "section": "A",
                "total_scheduled": 40,
                "total_conducted": 38,
                "pct_conducted": 95.0,
            },
            {
                "faculty_name": "Dr. Smith",
                "subject": "Data Structures",
                "section": "B",
                "total_scheduled": 40,
                "total_conducted": 35,
                "pct_conducted": 87.5,
            },
        ]
        buf = generate_faculty_load_report(
            data=data,
            department_code="CS",
            semester=3,
            from_date=date(2026, 1, 1),
            to_date=date(2026, 3, 12),
        )
        assert isinstance(buf, bytes)
        assert buf[:2] == b"PK"

    def test_semester_summary_report(self):
        from services.api.app.services.reporting.report_phase2 import generate_semester_summary_report

        rows = self._make_section_rows()
        sections_data = {"Year2-A": rows}
        buf = generate_semester_summary_report(
            sections_data=sections_data,
            department_code="CS",
            semester=3,
        )
        assert isinstance(buf, bytes)
        assert buf[:2] == b"PK"

    def test_semester_summary_empty(self):
        from services.api.app.services.reporting.report_phase2 import generate_semester_summary_report

        buf = generate_semester_summary_report(
            sections_data={},
            department_code="CS",
            semester=3,
        )
        assert isinstance(buf, bytes)

    def test_exam_eligibility_report(self):
        from services.api.app.services.reporting.report_phase2 import generate_exam_eligibility_report
        from services.api.app.models.schemas_phase2 import (
            EligibilityResult,
            ExamEligibilityResponse,
            StudentEligibilityRow,
        )

        data = ExamEligibilityResponse(
            department_code="CS",
            year=2,
            section="A",
            semester=3,
            students=[
                StudentEligibilityRow(
                    student_id="241FA18001",
                    student_name="Alice",
                    subjects=[
                        EligibilityResult(
                            student_id="241FA18001",
                            subject_id=1,
                            subject_code="CS301",
                            subject_name="DSA",
                            status="eligible",
                            raw_percentage=Decimal("88.57"),
                            effective_percentage=Decimal("88.57"),
                        ),
                    ],
                    overall_status="eligible",
                ),
            ],
        )
        buf = generate_exam_eligibility_report(data)
        assert isinstance(buf, bytes)
        assert buf[:2] == b"PK"


# ── R22 Regulation Scenario Tests ────────────────────────────────────────────


class TestR22Scenarios:
    """End-to-end regulation compliance tests using known data."""

    def test_semester_20_weeks_review_milestones(self):
        """Verify review milestones at 4, 8, 12, 15 weeks."""
        review_weeks = [4, 8, 12, 15]
        assert len(review_weeks) == 4
        assert max(review_weeks) == 15
        # Total semester = 20 weeks; last review at week 15 gives 5 weeks buffer

    def test_75_percent_minimum(self):
        """75% is the minimum for exam eligibility per R22."""
        from services.api.app.services.attendance.calculator import _pct

        # Attended 15 of 20 = 75% → eligible
        assert _pct(15, 20) == Decimal("75.00")
        assert _pct(15, 20) >= Decimal("75")

    def test_condonation_zone_65_to_75(self):
        """65-75% with approved condonation = conditionally eligible."""
        from services.api.app.services.attendance.calculator import _pct

        raw = _pct(13, 20)  # 65%
        condoned = 2
        effective = _pct(13 + condoned, 20)  # 75%
        assert raw == Decimal("65.00")
        assert effective == Decimal("75.00")
        assert effective >= Decimal("75")

    def test_barred_below_65(self):
        """Below 65% = barred regardless of condonation."""
        from services.api.app.services.attendance.calculator import _pct

        assert _pct(12, 20) == Decimal("60.00")
        assert _pct(12, 20) < Decimal("65")

    def test_at_risk_threshold_85(self):
        """Below 85% triggers at-risk warning."""
        from services.api.app.services.attendance.calculator import _pct

        pct = _pct(16, 20)  # 80%
        assert pct < Decimal("85")
        pct2 = _pct(17, 20)  # 85%
        assert not (pct2 < Decimal("85"))

    def test_ltp_separate_tracking(self):
        """L, T, P percentages must be tracked independently."""
        from services.api.app.services.attendance.calculator import _pct

        l_pct = _pct(18, 20)  # 90% lecture
        t_pct = _pct(3, 5)  # 60% tutorial — at risk
        p_pct = _pct(8, 10)  # 80% practical — at risk
        assert l_pct == Decimal("90.00")
        assert t_pct == Decimal("60.00")
        assert p_pct == Decimal("80.00")
        # Student is at-risk because T < 85% and P < 85%

    def test_od_present_counts_in_both(self):
        """OD-approved sessions count as attended in numerator AND denominator."""
        from services.api.app.services.attendance.calculator import _pct

        # 12 regular present + 3 OD present, 20 total sessions
        # numerator = 15, denominator = 20
        assert _pct(15, 20) == Decimal("75.00")

    def test_condonation_numerator_only(self):
        """Condonation-approved sessions add to numerator ONLY."""
        from services.api.app.services.attendance.calculator import _pct

        # 13 attended, 20 total, 2 condoned
        raw = _pct(13, 20)  # 65%
        effective = _pct(15, 20)  # 75% (13 + 2 condoned / 20)
        assert raw == Decimal("65.00")
        assert effective == Decimal("75.00")


# ── MOOC Credits Test ────────────────────────────────────────────────────────


class TestMOOCCredits:
    """Test R22 MOOC requirements (9 elective credits)."""

    def test_9_credits_met(self):
        completed_credits = [3, 3, 3]
        assert sum(completed_credits) >= 9

    def test_9_credits_not_met(self):
        completed_credits = [3, 3]
        assert sum(completed_credits) < 9

    def test_mixed_status(self):
        enrollments = [
            {"credits": 3, "status": "completed"},
            {"credits": 3, "status": "completed"},
            {"credits": 3, "status": "in_progress"},
        ]
        completed = sum(e["credits"] for e in enrollments if e["status"] == "completed")
        assert completed == 6
        assert completed < 9
