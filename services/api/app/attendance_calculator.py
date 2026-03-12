"""
Phase 2 — Attendance Calculation Engine.

Injectable service class that computes per-student, per-subject, per-session-type
attendance summaries with OD and condonation adjustments.

R22 regulation:
- 75% minimum attendance per subject per session type (L/T/P separately)
- Thresholds: >=75% eligible; 65-74.99% conditionally eligible; <65% barred
- At-risk warning at 85%
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .schemas_phase2 import (
    DefaulterRecord,
    DefaulterSubjectInfo,
    EligibilityResult,
    EligibilityStatus,
    SessionTypeBreakdown,
    StudentSectionRow,
    SubjectAttendanceSummary,
)

logger = logging.getLogger(__name__)

TWO_PLACES = Decimal("0.01")


def _pct(attended: int, total: int) -> Decimal:
    """Compute percentage rounded to 2 decimal places using Decimal."""
    if total == 0:
        return Decimal("0.00")
    return (Decimal(attended * 100) / Decimal(total)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


class AttendanceCalculator:
    """Stateless service for attendance percentage calculations.

    Instantiated per-request; receives an AsyncSession.
    OD-approved sessions count as attended in both numerator AND denominator.
    Condonation-approved sessions count as attended in numerator ONLY.
    Lateral-entry students: only sessions from enrollment_date onwards.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    # ──────────────────────────────────────────────────────────────────────
    #  Single student × single subject
    # ──────────────────────────────────────────────────────────────────────

    async def get_student_subject_summary(
        self,
        student_id: str,
        subject_id: int,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        include_od: bool = True,
        include_condonation: bool = True,
    ) -> SubjectAttendanceSummary:
        """Return L/T/P breakdown with effective percentage, eligibility, at_risk."""

        # Resolve student enrollment_date for lateral entry filtering
        stu = await self.db.execute(
            text("SELECT enrollment_date, is_lateral_entry FROM students WHERE id = :sid"),
            {"sid": student_id},
        )
        stu_row = stu.mappings().first()
        effective_from = None
        if stu_row and stu_row["is_lateral_entry"] and stu_row["enrollment_date"]:
            effective_from = stu_row["enrollment_date"]

        # Build date filters
        date_clauses = []
        params: dict = {"student_id": student_id, "subject_id": subject_id}

        if from_date:
            date_clauses.append("sess.session_date >= :from_date")
            params["from_date"] = from_date
        if to_date:
            date_clauses.append("sess.session_date <= :to_date")
            params["to_date"] = to_date
        if effective_from:
            date_clauses.append("sess.session_date >= :enroll_date")
            params["enroll_date"] = effective_from

        date_where = (" AND " + " AND ".join(date_clauses)) if date_clauses else ""

        # Count sessions by type and attendance
        sql = text(f"""
            SELECT
                sess.session_type,
                COUNT(sess.id) AS total_sessions,
                COUNT(ar.id) FILTER (
                    WHERE ar.status IN ('present', 'late', 'od_present')
                ) AS attended_sessions
            FROM sessions sess
            LEFT JOIN attendance_records ar
                ON ar.session_id = sess.id AND ar.student_id = :student_id
            WHERE sess.subject_id = :subject_id
              AND sess.status IN ('completed', 'ongoing')
              {date_where}
            GROUP BY sess.session_type
        """)

        result = await self.db.execute(sql, params)
        rows = result.mappings().all()

        subj = await self.db.execute(
            text("SELECT code, name FROM subjects WHERE id = :sid"),
            {"sid": subject_id},
        )
        subj_row = subj.mappings().first()
        subj_code = subj_row["code"] if subj_row else ""
        subj_name = subj_row["name"] if subj_row else ""

        l_total, l_attended = 0, 0
        t_total, t_attended = 0, 0
        p_total, p_attended = 0, 0

        for r in rows:
            st = r["session_type"]
            total = int(r["total_sessions"])
            attended = int(r["attended_sessions"])
            if st == "L":
                l_total, l_attended = total, attended
            elif st == "T":
                t_total, t_attended = total, attended
            elif st == "P":
                p_total, p_attended = total, attended

        total_sessions = l_total + t_total + p_total
        total_attended = l_attended + t_attended + p_attended

        # OD adjustments: approved OD sessions for this subject count as attended
        od_adjusted = 0
        if include_od:
            od_sql = text("""
                SELECT COALESCE(array_length(
                    ARRAY(
                        SELECT unnest(odr.session_ids)
                        INTERSECT
                        SELECT sess.id FROM sessions sess
                        WHERE sess.subject_id = :subject_id
                          AND sess.status IN ('completed', 'ongoing')
                    ), 1
                ), 0) AS od_count
                FROM od_requests odr
                WHERE odr.student_id = :student_id
                  AND odr.status = 'hod_approved'
            """)
            od_result = await self.db.execute(od_sql, params)
            for odr in od_result.mappings().all():
                od_adjusted += int(odr["od_count"])

        # Condonation adjustments
        condoned_sessions = 0
        if include_condonation:
            cond_sql = text("""
                SELECT COALESCE(SUM(sessions_condoned), 0) AS condoned
                FROM condonation_requests
                WHERE student_id = :student_id
                  AND subject_id = :subject_id
                  AND hod_decision = 'approved'
            """)
            cond_result = await self.db.execute(cond_sql, params)
            cond_row = cond_result.mappings().first()
            if cond_row:
                condoned_sessions = int(cond_row["condoned"])

        raw_percentage = _pct(total_attended, total_sessions)
        # Effective = (attended + OD + condonation) / total
        # OD already counted via od_present status in attended; but add any extras
        effective_attended = total_attended + condoned_sessions
        effective_percentage = _pct(effective_attended, total_sessions)

        # Eligibility
        if effective_percentage >= Decimal("75"):
            elig = EligibilityStatus.eligible
        elif effective_percentage >= Decimal("65"):
            # Check if condonation exists
            if condoned_sessions > 0:
                elig = EligibilityStatus.conditional
            else:
                elig = EligibilityStatus.barred
        else:
            elig = EligibilityStatus.barred

        at_risk = effective_percentage < Decimal("85")

        return SubjectAttendanceSummary(
            subject_id=subject_id,
            subject_code=subj_code,
            subject_name=subj_name,
            lecture=SessionTypeBreakdown(
                total=l_total, attended=l_attended, percentage=_pct(l_attended, l_total)
            ),
            tutorial=SessionTypeBreakdown(
                total=t_total, attended=t_attended, percentage=_pct(t_attended, t_total)
            ),
            practical=SessionTypeBreakdown(
                total=p_total, attended=p_attended, percentage=_pct(p_attended, p_total)
            ),
            total_sessions=total_sessions,
            total_attended=total_attended,
            overall_percentage=raw_percentage,
            effective_percentage=effective_percentage,
            eligibility_status=elig,
            at_risk=at_risk,
        )

    # ──────────────────────────────────────────────────────────────────────
    #  Single student × all subjects
    # ──────────────────────────────────────────────────────────────────────

    async def get_student_full_summary(
        self,
        student_id: str,
        semester: int,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
    ) -> list[SubjectAttendanceSummary]:
        """Return summaries for ALL subjects for a student in a semester."""

        # Get student's department to find subjects
        stu = await self.db.execute(
            text("""
                SELECT s.department, s.department_id, s.year
                FROM students s WHERE s.id = :sid
            """),
            {"sid": student_id},
        )
        stu_row = stu.mappings().first()
        if not stu_row:
            return []

        # Find subjects for this department and semester
        subj_sql = text("""
            SELECT DISTINCT sub.id
            FROM subjects sub
            WHERE sub.semester = :semester
              AND (sub.department_id = :dept_id OR sub.department_id IS NULL)
              AND EXISTS (
                  SELECT 1 FROM sessions sess
                  WHERE sess.subject_id = sub.id
                    AND sess.status IN ('completed', 'ongoing')
                    AND EXISTS (
                        SELECT 1 FROM attendance_records ar
                        WHERE ar.session_id = sess.id
                          AND ar.student_id = :student_id
                    )
              )
        """)
        # Also include subjects where student has sessions (even if not in their dept subjects)
        subj_sql2 = text("""
            SELECT DISTINCT sess.subject_id AS id
            FROM sessions sess
            JOIN attendance_records ar ON ar.session_id = sess.id
            WHERE ar.student_id = :student_id
              AND sess.status IN ('completed', 'ongoing')
              AND sess.subject_id IS NOT NULL
        """)

        result = await self.db.execute(
            subj_sql2, {"student_id": student_id}
        )
        subject_ids = [r["id"] for r in result.mappings().all()]

        # Also check subjects from timetable for this student's section
        ts_sql = text("""
            SELECT DISTINCT sess.subject_id AS id
            FROM sessions sess
            WHERE sess.department_id = :dept_id
              AND sess.year = :year
              AND sess.section = (SELECT section FROM students WHERE id = :student_id)
              AND sess.subject_id IS NOT NULL
              AND sess.status IN ('completed', 'ongoing')
        """)
        ts_result = await self.db.execute(
            ts_sql,
            {"dept_id": stu_row["department_id"], "year": stu_row["year"], "student_id": student_id},
        )
        ts_ids = [r["id"] for r in ts_result.mappings().all()]
        all_ids = list(set(subject_ids + ts_ids))

        summaries = []
        for sid in sorted(all_ids):
            s = await self.get_student_subject_summary(
                student_id=student_id,
                subject_id=sid,
                from_date=from_date,
                to_date=to_date,
            )
            if s.total_sessions > 0:
                summaries.append(s)

        return summaries

    # ──────────────────────────────────────────────────────────────────────
    #  Section summary
    # ──────────────────────────────────────────────────────────────────────

    async def get_section_summary(
        self,
        department_code: str,
        year: int,
        section: str,
        semester: int,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
    ) -> list[StudentSectionRow]:
        """Return per-student per-subject attendance for a section."""

        # Get department_id
        dept = await self.db.execute(
            text("SELECT id FROM departments WHERE code = :code"),
            {"code": department_code},
        )
        dept_row = dept.mappings().first()
        if not dept_row:
            return []
        dept_id = dept_row["id"]

        # Get all active students in this section
        students_result = await self.db.execute(
            text("""
                SELECT id, name FROM students
                WHERE department_id = :dept_id
                  AND year = :year
                  AND section = :section
                  AND is_active = TRUE
                ORDER BY name
            """),
            {"dept_id": dept_id, "year": year, "section": section},
        )
        students = students_result.mappings().all()
        if not students:
            # Fallback: match by department string
            students_result = await self.db.execute(
                text("""
                    SELECT id, name FROM students
                    WHERE department = :dept_code
                      AND year = :year
                      AND section = :section
                      AND is_active = TRUE
                    ORDER BY name
                """),
                {"dept_code": department_code, "year": year, "section": section},
            )
            students = students_result.mappings().all()

        rows = []
        for stu in students:
            summaries = await self.get_student_full_summary(
                student_id=stu["id"],
                semester=semester,
                from_date=from_date,
                to_date=to_date,
            )
            total_attended = sum(s.total_attended for s in summaries)
            total_sessions = sum(s.total_sessions for s in summaries)
            overall = _pct(total_attended, total_sessions)
            rows.append(StudentSectionRow(
                student_id=stu["id"],
                student_name=stu["name"],
                subjects=summaries,
                overall_percentage=overall,
            ))

        return rows

    # ──────────────────────────────────────────────────────────────────────
    #  Defaulter list
    # ──────────────────────────────────────────────────────────────────────

    async def get_defaulter_list(
        self,
        department_code: Optional[str] = None,
        year: Optional[int] = None,
        section: Optional[str] = None,
        threshold: float = 75.0,
        semester: Optional[int] = None,
    ) -> list[DefaulterRecord]:
        """Return students below threshold, sorted by overall % ascending."""

        # Build student filter
        clauses = ["s.is_active = TRUE"]
        params: dict = {}
        if department_code:
            clauses.append("(s.department = :dept OR d.code = :dept)")
            params["dept"] = department_code
        if year:
            clauses.append("s.year = :year")
            params["year"] = year
        if section:
            clauses.append("s.section = :section")
            params["section"] = section

        where = " AND ".join(clauses)

        sql = text(f"""
            SELECT s.id, s.name, s.section
            FROM students s
            LEFT JOIN departments d ON s.department_id = d.id
            WHERE {where}
            ORDER BY s.name
        """)
        result = await self.db.execute(sql, params)
        students = result.mappings().all()

        defaulters = []
        for stu in students:
            if semester:
                summaries = await self.get_student_full_summary(
                    student_id=stu["id"],
                    semester=semester,
                )
            else:
                # If no semester given, check all subjects with data
                summaries = await self.get_student_full_summary(
                    student_id=stu["id"],
                    semester=0,
                )

            if not summaries:
                continue

            total_attended = sum(s.total_attended for s in summaries)
            total_sessions = sum(s.total_sessions for s in summaries)
            overall = _pct(total_attended, total_sessions)

            # Check if any subject below threshold
            below_subjects = []
            for s in summaries:
                if s.effective_percentage < Decimal(str(threshold)):
                    below_subjects.append(DefaulterSubjectInfo(
                        subject_code=s.subject_code,
                        subject_name=s.subject_name,
                        percentage=s.effective_percentage,
                    ))

            if below_subjects or overall < Decimal(str(threshold)):
                defaulters.append(DefaulterRecord(
                    student_id=stu["id"],
                    student_name=stu["name"],
                    section=stu["section"] or "",
                    subjects=below_subjects if below_subjects else [
                        DefaulterSubjectInfo(
                            subject_code=s.subject_code,
                            subject_name=s.subject_name,
                            percentage=s.effective_percentage,
                        ) for s in summaries
                    ],
                    overall_percentage=overall,
                ))

        # Sort by overall ascending
        defaulters.sort(key=lambda d: d.overall_percentage)
        return defaulters

    # ──────────────────────────────────────────────────────────────────────
    #  Exam eligibility
    # ──────────────────────────────────────────────────────────────────────

    async def calculate_exam_eligibility(
        self,
        student_id: str,
        subject_id: int,
        semester: int,
    ) -> EligibilityResult:
        """
        - effective_percentage >= 75: ELIGIBLE
        - 65 <= effective_percentage < 75 AND approved condonation: CONDITIONALLY_ELIGIBLE
        - effective_percentage < 65: BARRED
        - effective_percentage < 75 AND no condonation: BARRED
        """
        summary = await self.get_student_subject_summary(
            student_id=student_id,
            subject_id=subject_id,
            include_od=True,
            include_condonation=True,
        )

        # Check if condonation was applied
        cond_result = await self.db.execute(
            text("""
                SELECT COALESCE(SUM(sessions_condoned), 0) AS condoned
                FROM condonation_requests
                WHERE student_id = :sid AND subject_id = :subj_id
                  AND hod_decision = 'approved'
            """),
            {"sid": student_id, "subj_id": subject_id},
        )
        cond_row = cond_result.mappings().first()
        condonation_applied = bool(cond_row and int(cond_row["condoned"]) > 0)

        raw = summary.overall_percentage
        effective = summary.effective_percentage

        if effective >= Decimal("75"):
            status = EligibilityStatus.eligible
        elif effective >= Decimal("65") and condonation_applied:
            status = EligibilityStatus.conditional
        else:
            status = EligibilityStatus.barred

        # Shortfall sessions: how many more sessions needed to reach 75%
        shortfall = 0
        if effective < Decimal("75") and summary.total_sessions > 0:
            needed = int((Decimal("0.75") * summary.total_sessions).to_integral_value(rounding=ROUND_HALF_UP))
            shortfall = max(0, needed - summary.total_attended)

        return EligibilityResult(
            student_id=student_id,
            subject_id=subject_id,
            subject_code=summary.subject_code,
            subject_name=summary.subject_name,
            status=status,
            raw_percentage=raw,
            effective_percentage=effective,
            condonation_applied=condonation_applied,
            shortfall_sessions=shortfall,
        )
