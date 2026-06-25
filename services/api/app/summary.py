"""
SmartClass v2.1 — Attendance Summary & Reporting Engine.

Functions:
    compute_attendance_summary  — per-student per-subject attendance aggregation
    get_cached_summary          — Redis cache read for summary data
    set_cached_summary          — Redis cache write for summary data
    invalidate_summary_cache    — remove cached summary on data change
    compute_absent_insertions   — backfill absent records at session close
    get_attendance_alerts       — list students below a given threshold

Ref: docs/09_ATTENDANCE_SUMMARY_REPORTING.md
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

CACHE_TTL_SECONDS = 300  # 5 minutes

INT_TO_ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI"}


# ── Data containers ──────────────────────────────────────────────────────────


@dataclass
class SubjectAttendanceData:
    attended: int = 0
    conducted: int = 0
    percentage: float = 0.0


@dataclass
class StudentSummaryData:
    id: str = ""
    name: str = ""
    subjects: dict[str, SubjectAttendanceData] = field(default_factory=dict)
    total_percentage: float = 0.0


@dataclass
class SubjectInfoData:
    code: str = ""
    name: str = ""
    total_sessions: int = 0


@dataclass
class AttendanceSummaryData:
    department: str = ""
    year: int = 0
    section: str = ""
    from_date: str = ""
    to_date: str = ""
    subjects: list[SubjectInfoData] = field(default_factory=list)
    students: list[StudentSummaryData] = field(default_factory=list)
    section_average: float = 0.0
    below_75_count: int = 0
    below_85_count: int = 0


@dataclass
class AlertStudentData:
    student_id: str = ""
    student_name: str = ""
    department: str = ""
    year: int = 0
    section: str = ""
    overall_percentage: float = 0.0
    subjects_below: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class AlertsData:
    threshold: float = 75.0
    total_alerts: int = 0
    alerts: list[AlertStudentData] = field(default_factory=list)


# ── Core computation ─────────────────────────────────────────────────────────

_SUMMARY_SQL = text(
    """
    SELECT
        s.id            AS student_id,
        s.name          AS student_name,
        sess_sub.subject_code,
        sess_sub.subject_name,
        COUNT(DISTINCT sess.id) FILTER (WHERE fa.status IN ('present', 'late', 'od_present'))
                        AS sessions_attended,
        COUNT(DISTINCT sess.id) AS sessions_conducted,
        ROUND(
            100.0 * COUNT(DISTINCT sess.id) FILTER (WHERE fa.status IN ('present', 'late', 'od_present'))
            / NULLIF(COUNT(DISTINCT sess.id), 0),
            1
        )               AS attendance_pct
    FROM students s
    CROSS JOIN (
        SELECT DISTINCT sess2.id, ts2.subject_code, ts2.subject_name
        FROM sessions sess2
        JOIN timetable_slots ts2 ON sess2.timetable_slot_id = ts2.id
        WHERE ts2.department = :dept
          AND ts2.year      = :year
          AND ts2.section   = :section
          AND sess2.started_at >= :from_date
          AND sess2.started_at <= :to_date
    ) AS sess_sub(id, subject_code, subject_name)
    LEFT JOIN attendance_records fa
        ON fa.session_id = sess_sub.id AND fa.student_id = s.id
    LEFT JOIN sessions sess
        ON sess.id = sess_sub.id
    WHERE s.department = :dept
      AND s.year       = :year
      AND s.section    = :section
      AND s.is_active  = TRUE
    GROUP BY s.id, s.name, sess_sub.subject_code, sess_sub.subject_name
    ORDER BY s.name, sess_sub.subject_code
"""
)


async def compute_attendance_summary(
    db: AsyncSession,
    department: str,
    year: int,
    section: str,
    from_date: date,
    to_date: date,
) -> AttendanceSummaryData:
    """Compute per-student per-subject attendance aggregation for a section."""

    result = await db.execute(
        _SUMMARY_SQL,
        {
            "dept": department,
            "year": year,
            "section": section,
            "from_date": from_date,
            "to_date": to_date,
        },
    )
    rows = result.mappings().all()

    # Collect unique subjects
    subject_map: dict[str, SubjectInfoData] = {}
    # Collect per-student data
    student_map: dict[str, StudentSummaryData] = {}

    for row in rows:
        scode = row["subject_code"] or "N/A"
        sname = row["subject_name"] or "Unknown"
        conducted = int(row["sessions_conducted"] or 0)
        attended = int(row["sessions_attended"] or 0)
        pct = float(row["attendance_pct"]) if row["attendance_pct"] is not None else 0.0

        # Subject info — track max conducted across students
        if scode not in subject_map:
            subject_map[scode] = SubjectInfoData(
                code=scode, name=sname, total_sessions=conducted
            )
        else:
            subject_map[scode].total_sessions = max(
                subject_map[scode].total_sessions, conducted
            )

        # Student info
        sid = row["student_id"]
        if sid not in student_map:
            student_map[sid] = StudentSummaryData(
                id=sid, name=row["student_name"], subjects={}
            )
        student_map[sid].subjects[scode] = SubjectAttendanceData(
            attended=attended,
            conducted=conducted,
            percentage=pct,
        )

    # Compute total percentage per student
    for student in student_map.values():
        total_attended = sum(sa.attended for sa in student.subjects.values())
        total_conducted = sum(sa.conducted for sa in student.subjects.values())
        student.total_percentage = (
            round(100.0 * total_attended / total_conducted, 1)
            if total_conducted > 0
            else 0.0
        )

    students_list = sorted(student_map.values(), key=lambda s: s.name)
    subjects_list = sorted(subject_map.values(), key=lambda s: s.code)

    totals = [s.total_percentage for s in students_list]
    section_avg = round(sum(totals) / len(totals), 1) if totals else 0.0
    below_75 = sum(1 for t in totals if t < 75.0)
    below_85 = sum(1 for t in totals if t < 85.0)

    return AttendanceSummaryData(
        department=department,
        year=year,
        section=section,
        from_date=str(from_date),
        to_date=str(to_date),
        subjects=subjects_list,
        students=students_list,
        section_average=section_avg,
        below_75_count=below_75,
        below_85_count=below_85,
    )


# ── Redis caching ────────────────────────────────────────────────────────────


def _cache_key(dept: str, year: int, section: str, from_d: date, to_d: date) -> str:
    return f"summary:{dept}:{year}:{section}:{from_d}:{to_d}"


def _serialize(data: AttendanceSummaryData) -> str:
    """Convert dataclass tree to JSON string."""

    def _dc_to_dict(obj: Any) -> Any:
        if hasattr(obj, "__dataclass_fields__"):
            return {k: _dc_to_dict(v) for k, v in asdict(obj).items()}
        if isinstance(obj, list):
            return [_dc_to_dict(i) for i in obj]
        if isinstance(obj, dict):
            return {k: _dc_to_dict(v) for k, v in obj.items()}
        return obj

    return json.dumps(_dc_to_dict(data))


def _deserialize(raw: str) -> AttendanceSummaryData:
    """Rebuild dataclass tree from JSON string."""
    d = json.loads(raw)
    subjects = [SubjectInfoData(**s) for s in d.get("subjects", [])]
    students = []
    for st in d.get("students", []):
        subs = {
            k: SubjectAttendanceData(**v) for k, v in st.get("subjects", {}).items()
        }
        students.append(
            StudentSummaryData(
                id=st["id"],
                name=st["name"],
                subjects=subs,
                total_percentage=st["total_percentage"],
            )
        )
    return AttendanceSummaryData(
        department=d["department"],
        year=d["year"],
        section=d["section"],
        from_date=d["from_date"],
        to_date=d["to_date"],
        subjects=subjects,
        students=students,
        section_average=d["section_average"],
        below_75_count=d["below_75_count"],
        below_85_count=d["below_85_count"],
    )


async def get_cached_summary(
    redis: Redis,
    department: str,
    year: int,
    section: str,
    from_date: date,
    to_date: date,
) -> AttendanceSummaryData | None:
    """Return cached summary or None on miss / error."""
    key = _cache_key(department, year, section, from_date, to_date)
    try:
        raw = await redis.get(key)
        if raw:
            return _deserialize(raw)
    except Exception:
        logger.warning("Redis cache read failed for %s", key, exc_info=True)
    return None


async def set_cached_summary(
    redis: Redis,
    data: AttendanceSummaryData,
    from_date: date,
    to_date: date,
) -> None:
    """Store summary in Redis with TTL."""
    key = _cache_key(data.department, data.year, data.section, from_date, to_date)
    try:
        await redis.set(key, _serialize(data), ex=CACHE_TTL_SECONDS)
    except Exception:
        logger.warning("Redis cache write failed for %s", key, exc_info=True)


async def invalidate_summary_cache(
    redis: Redis,
    department: str,
    year: int,
    section: str,
) -> None:
    """Delete all cached summaries for a section (pattern scan)."""
    pattern = f"summary:{department}:{year}:{section}:*"
    try:
        cursor = 0
        while True:
            cursor, keys = await redis.scan(cursor, match=pattern, count=100)
            if keys:
                await redis.delete(*keys)
            if cursor == 0:
                break
    except Exception:
        logger.warning("Redis cache invalidation failed for %s", pattern, exc_info=True)


# ── Absent backfill ──────────────────────────────────────────────────────────

_ABSENT_INSERT_SQL = text(
    """
    INSERT INTO attendance_records (
        session_id,
        student_id,
        status,
        marked_via,
        marked_at,
        is_overridden
    )
    SELECT
        :session_id,
        s.id,
        'absent',
        'auto',
        NOW(),
        FALSE
    FROM students s
    JOIN timetable_slots ts
        ON  ts.department = s.department
        AND ts.year       = s.year
        AND ts.section    = s.section
    JOIN sessions sess
        ON  sess.timetable_slot_id = ts.id
        AND sess.id = :session_id
    WHERE s.is_active = TRUE
      AND NOT EXISTS (
                    SELECT 1 FROM attendance_records fa
          WHERE fa.session_id = :session_id AND fa.student_id = s.id
      )
        ON CONFLICT (session_id, student_id) DO NOTHING
"""
)


async def compute_absent_insertions(db: AsyncSession, session_id: UUID) -> int:
    """Insert absent records for all roster students not yet marked.

    Called at session close time.  Returns the number of rows inserted.
    """
    result = await db.execute(
        _ABSENT_INSERT_SQL,
        {"session_id": str(session_id)},
    )
    await db.commit()
    return result.rowcount  # type: ignore[return-value]


# ── Alerts ───────────────────────────────────────────────────────────────────


async def get_attendance_alerts(
    db: AsyncSession,
    threshold: float = 75.0,
    department: str | None = None,
    year: int | None = None,
    section: str | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> AlertsData:
    """Find students whose overall attendance is below *threshold*.

    If department/year/section are all provided, query that single section.
    Otherwise query all active sections and aggregate.
    """
    if from_date is None:
        from_date = date.today() - timedelta(days=90)
    if to_date is None:
        to_date = date.today()

    # Determine which sections to query
    section_filter_parts: list[str] = []
    params: dict[str, Any] = {}
    if department:
        section_filter_parts.append("s.department = :dept")
        params["dept"] = department
    if year:
        section_filter_parts.append("s.year = :year")
        params["year"] = year
    if section:
        section_filter_parts.append("s.section = :sec")
        params["sec"] = section

    section_where = (
        (" AND ".join(section_filter_parts)) if section_filter_parts else "TRUE"
    )

    # Fetch distinct sections matching the filter
    sec_result = await db.execute(
        text(
            f"""
            SELECT DISTINCT department, year, section
            FROM students
            WHERE is_active = TRUE AND {section_where}
            ORDER BY department, year, section
        """
        ),
        params,
    )
    sections = sec_result.mappings().all()

    alerts: list[AlertStudentData] = []

    for sec_row in sections:
        summary = await compute_attendance_summary(
            db,
            department=sec_row["department"],
            year=sec_row["year"],
            section=sec_row["section"],
            from_date=from_date,
            to_date=to_date,
        )
        for student in summary.students:
            if student.total_percentage < threshold:
                subjects_below = [
                    {"code": code, "name": sa.attended, "percentage": sa.percentage}
                    for code, sa in student.subjects.items()
                    if sa.percentage < threshold
                ]
                # Fix: name field should be the subject name from the subject map
                subj_name_map = {s.code: s.name for s in summary.subjects}
                subjects_below = [
                    {
                        "code": code,
                        "name": subj_name_map.get(code, code),
                        "percentage": sa.percentage,
                    }
                    for code, sa in student.subjects.items()
                    if sa.percentage < threshold
                ]
                alerts.append(
                    AlertStudentData(
                        student_id=student.id,
                        student_name=student.name,
                        department=sec_row["department"],
                        year=sec_row["year"],
                        section=sec_row["section"],
                        overall_percentage=student.total_percentage,
                        subjects_below=subjects_below,
                    )
                )

    return AlertsData(
        threshold=threshold,
        total_alerts=len(alerts),
        alerts=alerts,
    )
