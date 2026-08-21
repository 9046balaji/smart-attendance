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
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.models.schemas_phase2 import (
    DefaulterRecord,
    DefaulterSubjectInfo,
    EligibilityResult,
    EligibilityStatus,
    SessionTypeBreakdown,
    StudentSectionRow,
    SubjectAttendanceSummary,
)
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

TWO_PLACES = Decimal("0.01")

# Fast TTL in-memory cache for attendance calculations (30s TTL)
_ATTENDANCE_CACHE: dict = {}

def clear_attendance_cache():
    """Clear in-memory attendance calculation cache."""
    _ATTENDANCE_CACHE.clear()



def _pct(attended: int, total: int) -> Decimal:
    """Compute percentage rounded to 2 decimal places using Decimal."""
    if total == 0:
        return Decimal("0.00")
    return (Decimal(attended * 100) / Decimal(total)).quantize(
        TWO_PLACES, rounding=ROUND_HALF_UP
    )


class AttendanceCalculator:
    """Stateless service for attendance percentage calculations.

    Instantiated per-request; receives an AsyncSession.
    OD-approved sessions count as attended in both numerator AND denominator.
    Condonation-approved sessions count as attended in numerator ONLY.
    Lateral-entry students: only sessions from enrollment_date onwards.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def _bulk_section_stats(
        self,
        dept_id: int,
        year: int,
        section: str,
        from_date: date | None = None,
        to_date: date | None = None,
        semester: int | None = None,
        student_ids: list[str] | None = None,
    ):
        """Return aggregated stats for students x subjects x session_type in one query."""
        params: dict = {
            "dept_id": dept_id,
            "year": year,
            "section": section,
            "from_date": from_date,
            "to_date": to_date,
        }
        student_filter = ""
        if student_ids:
            params["student_ids"] = student_ids
            student_filter = " AND s.id = ANY(:student_ids)"

        semester_filter = ""
        if semester and semester > 0:
            params["semester"] = semester
            semester_filter = " AND sub.semester = :semester"

        result = await self.db.execute(
            text(
                f"""
                SELECT
                    s.id AS student_id,
                    s.name AS student_name,
                    sess.subject_id,
                    sub.code AS subject_code,
                    sub.name AS subject_name,
                    sess.session_type,
                    COUNT(sess.id) AS total_sessions,
                    COUNT(ar.id) FILTER (
                        WHERE ar.status IN ('present', 'late', 'od_present')
                    ) AS attended_sessions
                FROM students s
                JOIN sessions sess
                    ON sess.department_id = :dept_id
                   AND sess.year = :year
                   AND sess.section = :section
                   AND sess.status IN ('completed', 'ongoing')
                   AND sess.subject_id IS NOT NULL
                   AND (:from_date IS NULL OR sess.session_date >= :from_date)
                   AND (:to_date IS NULL OR sess.session_date <= :to_date)
                   AND (
                        COALESCE(s.is_lateral_entry, FALSE) = FALSE
                        OR s.enrollment_date IS NULL
                        OR sess.session_date >= s.enrollment_date
                   )
                JOIN subjects sub ON sub.id = sess.subject_id
                LEFT JOIN attendance_records ar
                    ON ar.session_id = sess.id
                   AND ar.student_id = s.id
                WHERE s.department_id = :dept_id
                  AND s.year = :year
                  AND s.section = :section
                  AND s.is_active = TRUE
                  {student_filter}
                  {semester_filter}
                GROUP BY s.id, s.name, sess.subject_id, sub.code, sub.name, sess.session_type
                ORDER BY s.name, sub.code, sess.session_type
            """
            ),
            params,
        )
        return result.mappings().all()

    @staticmethod
    def _build_subject_summary_from_rows(
        student_id: str,
        subject_id: int,
        rows,
        condoned_sessions: int = 0,
    ) -> SubjectAttendanceSummary:
        l_total = l_attended = 0
        t_total = t_attended = 0
        p_total = p_attended = 0
        subject_code = ""
        subject_name = ""

        for r in rows:
            if r["student_id"] != student_id or r["subject_id"] != subject_id:
                continue
            subject_code = r["subject_code"] or ""
            subject_name = r["subject_name"] or ""
            stype = r["session_type"]
            total = int(r["total_sessions"] or 0)
            attended = int(r["attended_sessions"] or 0)
            if stype == "L":
                l_total, l_attended = total, attended
            elif stype == "T":
                t_total, t_attended = total, attended
            elif stype == "P":
                p_total, p_attended = total, attended

        total_sessions = l_total + t_total + p_total
        total_attended = l_attended + t_attended + p_attended
        raw_percentage = _pct(total_attended, total_sessions)
        effective_attended = total_attended + max(0, condoned_sessions)
        effective_percentage = _pct(effective_attended, total_sessions)

        if effective_percentage >= Decimal("75"):
            elig = EligibilityStatus.eligible
        elif effective_percentage >= Decimal("65") and condoned_sessions > 0:
            elig = EligibilityStatus.conditional
        else:
            elig = EligibilityStatus.barred

        return SubjectAttendanceSummary(
            subject_id=subject_id,
            subject_code=subject_code,
            subject_name=subject_name,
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
            at_risk=effective_percentage < Decimal("85"),
        )

    # ──────────────────────────────────────────────────────────────────────
    #  Single student x single subject
    # ──────────────────────────────────────────────────────────────────────

    async def get_student_subject_summary(
        self,
        student_id: str,
        subject_id: int,
        from_date: date | None = None,
        to_date: date | None = None,
        include_od: bool = True,
        include_condonation: bool = True,
    ) -> SubjectAttendanceSummary:
        """Return L/T/P breakdown with effective percentage, eligibility, at_risk."""
        stu = await self.db.execute(
            text("SELECT department_id, year, section FROM students WHERE id = :sid"),
            {"sid": student_id},
        )
        stu_row = stu.mappings().first()
        if not stu_row:
            return SubjectAttendanceSummary(
                subject_id=subject_id,
                subject_code="",
                subject_name="",
            )

        rows = await self._bulk_section_stats(
            dept_id=stu_row["department_id"],
            year=stu_row["year"],
            section=stu_row["section"],
            from_date=from_date,
            to_date=to_date,
            student_ids=[student_id],
        )

        # Condonation adjustments
        condoned_sessions = 0
        if include_condonation:
            cond_sql = text(
                """
                SELECT COALESCE(SUM(sessions_condoned), 0) AS condoned
                FROM condonation_requests
                WHERE student_id = :student_id
                  AND subject_id = :subject_id
                  AND hod_decision = 'approved'
            """
            )
            cond_result = await self.db.execute(
                cond_sql,
                {"student_id": student_id, "subject_id": subject_id},
            )
            cond_row = cond_result.mappings().first()
            if cond_row:
                condoned_sessions = int(cond_row["condoned"])

        summary = self._build_subject_summary_from_rows(
            student_id=student_id,
            subject_id=subject_id,
            rows=rows,
            condoned_sessions=condoned_sessions,
        )
        return summary

    # ──────────────────────────────────────────────────────────────────────
    #  Single student x all subjects
    # ──────────────────────────────────────────────────────────────────────

    async def get_student_full_summary(
        self,
        student_id: str,
        semester: int,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> list[SubjectAttendanceSummary]:
        """Return summaries for ALL subjects for a student in a semester."""
        stu = await self.db.execute(
            text(
                """
                SELECT s.department, s.department_id, s.year, s.section
                FROM students s WHERE s.id = :sid
            """
            ),
            {"sid": student_id},
        )
        stu_row = stu.mappings().first()
        if not stu_row:
            return []

        rows = await self._bulk_section_stats(
            dept_id=stu_row["department_id"],
            year=stu_row["year"],
            section=stu_row["section"],
            from_date=from_date,
            to_date=to_date,
            semester=semester,
            student_ids=[student_id],
        )
        subject_ids = sorted(
            {int(r["subject_id"]) for r in rows if r["student_id"] == student_id}
        )
        if not subject_ids:
            return []

        cond_result = await self.db.execute(
            text(
                """
                SELECT subject_id, COALESCE(SUM(sessions_condoned), 0) AS condoned
                FROM condonation_requests
                WHERE student_id = :student_id
                  AND hod_decision = 'approved'
                  AND subject_id = ANY(:subject_ids)
                GROUP BY subject_id
            """
            ),
            {"student_id": student_id, "subject_ids": subject_ids},
        )
        cond_map = {
            int(r["subject_id"]): int(r["condoned"] or 0)
            for r in cond_result.mappings().all()
        }

        summaries: list[SubjectAttendanceSummary] = []
        for sid in subject_ids:
            s = self._build_subject_summary_from_rows(
                student_id=student_id,
                subject_id=sid,
                rows=rows,
                condoned_sessions=cond_map.get(sid, 0),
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
        from_date: date | None = None,
        to_date: date | None = None,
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
            text(
                """
                SELECT id, name FROM students
                WHERE department_id = :dept_id
                  AND year = :year
                  AND section = :section
                  AND is_active = TRUE
                ORDER BY name
            """
            ),
            {"dept_id": dept_id, "year": year, "section": section},
        )
        students = students_result.mappings().all()
        if not students:
            # Fallback: match by department string
            students_result = await self.db.execute(
                text(
                    """
                    SELECT id, name FROM students
                    WHERE department = :dept_code
                      AND year = :year
                      AND section = :section
                      AND is_active = TRUE
                    ORDER BY name
                """
                ),
                {"dept_code": department_code, "year": year, "section": section},
            )
            students = students_result.mappings().all()

        student_ids = [s["id"] for s in students]
        bulk_rows = await self._bulk_section_stats(
            dept_id=dept_id,
            year=year,
            section=section,
            from_date=from_date,
            to_date=to_date,
            semester=semester,
            student_ids=student_ids,
        )

        cond_result = await self.db.execute(
            text(
                """
                SELECT student_id, subject_id, COALESCE(SUM(sessions_condoned), 0) AS condoned
                FROM condonation_requests
                WHERE hod_decision = 'approved'
                  AND student_id = ANY(:student_ids)
                GROUP BY student_id, subject_id
            """
            ),
            {"student_ids": student_ids},
        )
        cond_map = {
            (r["student_id"], int(r["subject_id"])): int(r["condoned"] or 0)
            for r in cond_result.mappings().all()
        }

        by_student_subject: dict[str, set[int]] = defaultdict(set)
        for r in bulk_rows:
            by_student_subject[r["student_id"]].add(int(r["subject_id"]))

        out_rows: list[StudentSectionRow] = []
        for stu in students:
            sid = stu["id"]
            subjects: list[SubjectAttendanceSummary] = []
            for subj_id in sorted(by_student_subject.get(sid, set())):
                summary = self._build_subject_summary_from_rows(
                    student_id=sid,
                    subject_id=subj_id,
                    rows=bulk_rows,
                    condoned_sessions=cond_map.get((sid, subj_id), 0),
                )
                if summary.total_sessions > 0:
                    subjects.append(summary)

            total_attended = sum(s.total_attended for s in subjects)
            total_sessions = sum(s.total_sessions for s in subjects)
            out_rows.append(
                StudentSectionRow(
                    student_id=sid,
                    student_name=stu["name"],
                    subjects=subjects,
                    overall_percentage=_pct(total_attended, total_sessions),
                )
            )

        return out_rows

    # ──────────────────────────────────────────────────────────────────────
    #  Defaulter list
    # ──────────────────────────────────────────────────────────────────────

    async def get_defaulter_list(
        self,
        department_code: str | None = None,
        year: int | None = None,
        section: str | None = None,
        threshold: float = 75.0,
        semester: int | None = None,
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

        sql = text(
            f"""
            SELECT s.id, s.name, s.section
            FROM students s
            LEFT JOIN departments d ON s.department_id = d.id
            WHERE {where}
            ORDER BY s.name
        """
        )
        result = await self.db.execute(sql, params)
        students = result.mappings().all()

        if not students:
            return []

        ids = [s["id"] for s in students]
        roster_rows = await self.db.execute(
            text(
                """
                SELECT id, department_id, year, section
                FROM students
                WHERE id = ANY(:ids)
            """
            ),
            {"ids": ids},
        )
        roster = roster_rows.mappings().all()

        grouped: dict[tuple[int, int, str], list[str]] = defaultdict(list)
        for r in roster:
            if r["department_id"] is None:
                continue
            grouped[(int(r["department_id"]), int(r["year"]), r["section"])].append(
                r["id"]
            )

        summaries_by_student: dict[str, list[SubjectAttendanceSummary]] = defaultdict(
            list
        )
        for (dept_id, gy, gsec), sids in grouped.items():
            bulk_rows = await self._bulk_section_stats(
                dept_id=dept_id,
                year=gy,
                section=gsec,
                semester=semester if semester else 0,
                student_ids=sids,
            )
            cond_result = await self.db.execute(
                text(
                    """
                    SELECT student_id, subject_id, COALESCE(SUM(sessions_condoned), 0) AS condoned
                    FROM condonation_requests
                    WHERE hod_decision = 'approved'
                      AND student_id = ANY(:student_ids)
                    GROUP BY student_id, subject_id
                """
                ),
                {"student_ids": sids},
            )
            cond_map = {
                (r["student_id"], int(r["subject_id"])): int(r["condoned"] or 0)
                for r in cond_result.mappings().all()
            }

            by_ss: dict[str, set[int]] = defaultdict(set)
            for r in bulk_rows:
                by_ss[r["student_id"]].add(int(r["subject_id"]))

            for sid in sids:
                for subj_id in sorted(by_ss.get(sid, set())):
                    s = self._build_subject_summary_from_rows(
                        student_id=sid,
                        subject_id=subj_id,
                        rows=bulk_rows,
                        condoned_sessions=cond_map.get((sid, subj_id), 0),
                    )
                    if s.total_sessions > 0:
                        summaries_by_student[sid].append(s)

        defaulters = []
        for stu in students:
            summaries = summaries_by_student.get(stu["id"], [])

            if not summaries:
                continue

            total_attended = sum(s.total_attended for s in summaries)
            total_sessions = sum(s.total_sessions for s in summaries)
            overall = _pct(total_attended, total_sessions)

            # Check if any subject below threshold
            below_subjects = []
            for s in summaries:
                if s.effective_percentage < Decimal(str(threshold)):
                    below_subjects.append(
                        DefaulterSubjectInfo(
                            subject_code=s.subject_code,
                            subject_name=s.subject_name,
                            percentage=s.effective_percentage,
                        )
                    )

            if below_subjects or overall < Decimal(str(threshold)):
                defaulters.append(
                    DefaulterRecord(
                        student_id=stu["id"],
                        student_name=stu["name"],
                        section=stu["section"] or "",
                        subjects=(
                            below_subjects
                            if below_subjects
                            else [
                                DefaulterSubjectInfo(
                                    subject_code=s.subject_code,
                                    subject_name=s.subject_name,
                                    percentage=s.effective_percentage,
                                )
                                for s in summaries
                            ]
                        ),
                        overall_percentage=overall,
                    )
                )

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
            text(
                """
                SELECT COALESCE(SUM(sessions_condoned), 0) AS condoned
                FROM condonation_requests
                WHERE student_id = :sid AND subject_id = :subj_id
                  AND hod_decision = 'approved'
            """
            ),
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
            needed = int(
                (Decimal("0.75") * summary.total_sessions).to_integral_value(
                    rounding=ROUND_HALF_UP
                )
            )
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

    def predict_semester_end_attendance(
        self,
        current_attended: int,
        current_total: int,
        planned_future_sessions: int = 40,
    ) -> dict:
        """
        Feature 4: Linear trend projection predicting student semester-end attendance.

        Projects current attendance rate over remaining planned semester sessions
        and flags students at risk of falling below the 75% R22 regulation threshold.

        Returns:
            dict containing:
                - predicted_percentage: Decimal (0-100)
                - at_risk_flag: bool (True if predicted < 75%)
                - required_future_attended: int (minimum future sessions student must attend to reach 75%)
        """
        if current_total == 0:
            return {
                "predicted_percentage": Decimal("100.00"),
                "at_risk_flag": False,
                "required_future_attended": 0,
            }

        # Current attendance rate
        current_rate = Decimal(current_attended) / Decimal(current_total)

        # Expected total sessions by end of semester
        end_total = current_total + planned_future_sessions
        # Projected total attended if current rate continues
        projected_attended = Decimal(current_attended) + (current_rate * Decimal(planned_future_sessions))

        predicted_pct = ((projected_attended / Decimal(end_total)) * Decimal(100)).quantize(
            TWO_PLACES, rounding=ROUND_HALF_UP
        )

        at_risk = predicted_pct < Decimal("75.00")

        # Calculate minimum future sessions required to reach 75% overall
        target_total_attended = (Decimal("0.75") * Decimal(end_total)).to_integral_value(rounding=ROUND_HALF_UP)
        required_future = max(0, int(target_total_attended - current_attended))

        return {
            "predicted_percentage": predicted_pct,
            "at_risk_flag": at_risk,
            "required_future_attended": required_future,
        }

