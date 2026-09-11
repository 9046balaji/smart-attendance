"""
Phase 2 — Attendance Recording, Calculation, OD/Condonation, and Summary API routes.

Endpoints:
    POST /api/v1/attendance/mark           — mark attendance for a session
    POST /api/v1/attendance/mark-bulk      — bulk mark present/absent
    PATCH /api/v1/attendance/{id}/override  — override a record
    GET  /api/v1/attendance/summary/student/{student_id}
    GET  /api/v1/attendance/summary/section
    GET  /api/v1/attendance/defaulters
    GET  /api/v1/attendance/exam-eligibility

    POST /api/v1/od-requests               — create OD request
    PATCH /api/v1/od-requests/{id}/approve  — approve/reject OD
    GET  /api/v1/od-requests               — list OD requests

    POST /api/v1/condonation-requests
    PATCH /api/v1/condonation-requests/{id}/decide
    GET  /api/v1/condonation-requests
"""

from __future__ import annotations

import asyncio
import io
import logging
from collections.abc import Mapping
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from pydantic import BaseModel

from app.core.database import get_db
from app.core.rate_limiter import limiter
from app.core.security import get_current_user, require_role, write_audit_log
from app.models.schemas_phase2 import (
    AttendanceBulkMarkRequest,
    AttendanceMarkRequest,
    AttendanceMarkResponse,
    AttendanceOverrideRequest,
    AttendanceRecordOut,
    CondonationDecision,
    CondonationDecisionRequest,
    CondonationRequestCreate,
    CondonationRequestOut,
    CondonationReviewRequest,
    DefaulterListResponse,
    EligibilityResult,
    EligibilityStatus,
    ExamEligibilityResponse,
    ODApprovalRequest,
    ODRequestCreate,
    ODRequestOut,
    ODReviewRequest,
    ODStatus,
    SectionSummaryResponse,
    StudentEligibilityRow,
    StudentFullSummaryResponse,
)
from app.services.attendance.calculator import AttendanceCalculator
# Deferred: importing this report module executes its module-level openpyxl
# style constants (Font/PatternFill/...), which pulls in openpyxl -- ~31 MB
# and 0.4s -- in every uvicorn worker at startup, for an endpoint most
# workers never serve. The call sites already run inside asyncio.to_thread,
# so the first import happens off the event loop too.
from app.core.lazy import lazy_callable

_RP2 = "app.services.reporting.report_phase2"
generate_defaulter_report = lazy_callable(_RP2, "generate_defaulter_report")
generate_faculty_load_report = lazy_callable(_RP2, "generate_faculty_load_report")
generate_section_attendance_report = lazy_callable(
    _RP2, "generate_section_attendance_report"
)
generate_semester_summary_report = lazy_callable(
    _RP2, "generate_semester_summary_report"
)
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Phase 2 — Attendance Engine"])


def _now():
    return datetime.now(timezone.utc)


def _serialize_od_request(row: Mapping[str, Any]) -> ODRequestOut:
    data = dict(row)
    submitted_at = data.get("applied_on") or data.get("created_at")
    status = str(data.get("status") or "pending")

    approval_history = [
        {
            "step": "Submitted",
            "role_label": "Student / Faculty Initiator",
            "status": "complete",
            "actor_id": str(data.get("student_id") or "") or None,
            "timestamp": submitted_at,
            "comment": None,
        },
        {
            "step": "Under Review",
            "role_label": "Faculty Reviewer",
            "status": "pending" if status == "pending" else "complete",
            "actor_id": str(data.get("faculty_approved_by") or "") or None,
            "timestamp": (
                data.get("resolved_at") if status == "faculty_approved" else None
            ),
            # TODO(api): capture dedicated faculty-stage note and timestamp columns.
            "comment": None,
        },
        {
            "step": "Approved" if status != "rejected" else "Rejected",
            "role_label": "HOD/Admin Decision",
            "status": (
                "rejected"
                if status == "rejected"
                else "complete" if status in {"hod_approved", "approved"} else "pending"
            ),
            "actor_id": str(data.get("hod_approved_by") or "") or None,
            "timestamp": (
                data.get("resolved_at")
                if status in {"hod_approved", "approved", "rejected"}
                else None
            ),
            "comment": data.get("rejection_reason"),
        },
    ]

    data["approval_history"] = approval_history
    return ODRequestOut(**data)


def _serialize_condonation_request(row: Mapping[str, Any]) -> CondonationRequestOut:
    data = dict(row)
    submitted_at = data.get("applied_on") or data.get("created_at")
    decision = str(data.get("hod_decision") or "pending")
    data.setdefault("reason", "Condonation request submitted.")
    if "applied_on" not in data or not data["applied_on"]:
        data["applied_on"] = submitted_at or _now()

    approval_history = [
        {
            "step": "Submitted",
            "role_label": "Student Initiator",
            "status": "complete",
            "actor_id": str(data.get("student_id") or "") or None,
            "timestamp": submitted_at,
            "comment": None,
        },
        {
            "step": "Under Review",
            "role_label": "Faculty/HOD Review",
            "status": "pending" if decision == "pending" else "complete",
            "actor_id": str(data.get("hod_id") or "") or None,
            "timestamp": data.get("resolved_at") if decision != "pending" else None,
            # TODO(api): add review-stage timestamps/comments for multi-step condonation flow.
            "comment": None,
        },
        {
            "step": "Rejected" if decision == "rejected" else "Approved",
            "role_label": "Final Decision",
            "status": (
                "rejected"
                if decision == "rejected"
                else "complete" if decision == "approved" else "pending"
            ),
            "actor_id": str(data.get("hod_id") or "") or None,
            "timestamp": data.get("resolved_at") if decision != "pending" else None,
            "comment": data.get("hod_remarks"),
        },
    ]

    data["approval_history"] = approval_history
    return CondonationRequestOut(**data)


# ═══════════════════════════════════════════════════════════════════════════════
#  ATTENDANCE MARKING
# ═══════════════════════════════════════════════════════════════════════════════


@router.post("/attendance/mark", response_model=AttendanceMarkResponse)
async def mark_attendance(
    request: Request,
    body: AttendanceMarkRequest,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Mark attendance for a session. Faculty must be assigned or admin."""
    session_id = body.session_id

    # Validate session exists and is not cancelled
    sess = await db.execute(
        text("SELECT id, status, faculty_id FROM sessions WHERE id = :sid"),
        {"sid": session_id},
    )
    sess_row = sess.mappings().first()
    if not sess_row:
        raise HTTPException(404, f"Session {session_id} not found")
    if sess_row["status"] == "cancelled":
        raise HTTPException(400, "Cannot mark attendance for a cancelled session")

    # Faculty can only mark their own sessions (admin/superadmin bypass)
    if current_user["role"] == "faculty":
        if sess_row["faculty_id"] and str(sess_row["faculty_id"]) != str(
            current_user["id"]
        ):
            raise HTTPException(403, "You are not assigned to this session")

    marked = 0
    updated = 0
    errors = []

    for item in body.attendances:
        # Verify student exists
        stu = await db.execute(
            text("SELECT id FROM students WHERE id = :sid AND is_active = TRUE"),
            {"sid": item.student_id},
        )
        if not stu.mappings().first():
            errors.append(
                {
                    "student_id": item.student_id,
                    "error": "Student not found or inactive",
                }
            )
            continue

        # Upsert attendance record
        result = await db.execute(
            text(
                """
                INSERT INTO attendance_records
                    (session_id, student_id, status, marked_by, marked_at,
                     face_confidence, marked_via)
                VALUES
                    (:session_id, :student_id, :status, :marked_by, :marked_at,
                     :face_confidence, :marked_via)
                ON CONFLICT (session_id, student_id)
                DO UPDATE SET
                    status = EXCLUDED.status,
                    marked_by = EXCLUDED.marked_by,
                    marked_at = EXCLUDED.marked_at,
                    face_confidence = COALESCE(EXCLUDED.face_confidence, attendance_records.face_confidence),
                    marked_via = EXCLUDED.marked_via,
                    updated_at = NOW()
                RETURNING (xmax = 0) AS was_insert
            """
            ),
            {
                "session_id": session_id,
                "student_id": item.student_id,
                "status": item.status.value,
                "marked_by": current_user["id"],
                "marked_at": _now(),
                "face_confidence": item.face_confidence,
                "marked_via": item.marked_via.value,
            },
        )
        row = result.mappings().first()
        if row and row["was_insert"]:
            marked += 1
        else:
            updated += 1

    # Update session status to completed
    await db.execute(
        text(
            "UPDATE sessions SET status = 'completed' WHERE id = :sid AND status != 'cancelled'"
        ),
        {"sid": session_id},
    )
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "attendance_mark",
        "attendance_records",
        details={"session_id": session_id, "marked": marked, "updated": updated},
        request=request,
    )
    await db.commit()

    return AttendanceMarkResponse(marked=marked, updated=updated, errors=errors)


@router.post("/attendance/mark-bulk", response_model=AttendanceMarkResponse)
async def mark_attendance_bulk(
    request: Request,
    body: AttendanceBulkMarkRequest,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Bulk mark: listed students as present, all others in section as absent."""
    session_id = body.session_id

    sess = await db.execute(
        text(
            """
            SELECT id, status, department_id, year, section
            FROM sessions WHERE id = :sid
        """
        ),
        {"sid": session_id},
    )
    sess_row = sess.mappings().first()
    if not sess_row:
        raise HTTPException(404, f"Session {session_id} not found")
    if sess_row["status"] == "cancelled":
        raise HTTPException(400, "Cannot mark attendance for a cancelled session")

    # Get all students in the section
    all_students = await db.execute(
        text(
            """
            SELECT s.id FROM students s
            WHERE s.department_id = :dept_id
              AND s.year = :year
              AND s.section = :section
              AND s.is_active = TRUE
        """
        ),
        {
            "dept_id": sess_row["department_id"],
            "year": sess_row["year"],
            "section": sess_row["section"],
        },
    )
    all_ids = {r["id"] for r in all_students.mappings().all()}

    # Fallback if department_id based lookup returns nothing
    if not all_ids:
        all_students = await db.execute(
            text(
                """
                SELECT s.id FROM students s
                LEFT JOIN departments d ON s.department_id = d.id
                WHERE (s.department = (
                    SELECT code FROM departments WHERE id = :dept_id
                ) OR d.id = :dept_id)
                  AND s.year = :year
                  AND s.section = :section
                  AND s.is_active = TRUE
            """
            ),
            {
                "dept_id": sess_row["department_id"],
                "year": sess_row["year"],
                "section": sess_row["section"],
            },
        )
        all_ids = {r["id"] for r in all_students.mappings().all()}

    present_set = set(body.present_student_ids)
    marked = 0
    updated = 0
    errors = []

    for sid in all_ids:
        status = "present" if sid in present_set else "absent"
        result = await db.execute(
            text(
                """
                INSERT INTO attendance_records
                    (session_id, student_id, status, marked_by, marked_at, marked_via)
                VALUES
                    (:session_id, :student_id, :status, :marked_by, :marked_at, :marked_via)
                ON CONFLICT (session_id, student_id)
                DO UPDATE SET
                    status = EXCLUDED.status,
                    marked_by = EXCLUDED.marked_by,
                    marked_at = EXCLUDED.marked_at,
                    marked_via = EXCLUDED.marked_via,
                    updated_at = NOW()
                RETURNING (xmax = 0) AS was_insert
            """
            ),
            {
                "session_id": session_id,
                "student_id": sid,
                "status": status,
                "marked_by": current_user["id"],
                "marked_at": _now(),
                "marked_via": body.marked_via.value,
            },
        )
        row = result.mappings().first()
        if row and row["was_insert"]:
            marked += 1
        else:
            updated += 1

    # Flag unknown student IDs
    unknown = present_set - all_ids
    for uid in unknown:
        errors.append({"student_id": uid, "error": "Not in section roster"})

    await db.execute(
        text(
            "UPDATE sessions SET status = 'completed' WHERE id = :sid AND status != 'cancelled'"
        ),
        {"sid": session_id},
    )
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "attendance_mark_bulk",
        "attendance_records",
        details={"session_id": session_id, "marked": marked, "updated": updated},
        request=request,
    )
    await db.commit()

    return AttendanceMarkResponse(marked=marked, updated=updated, errors=errors)


@router.patch("/attendance/{record_id}/override", response_model=AttendanceRecordOut)
async def override_attendance(
    record_id: int,
    body: AttendanceOverrideRequest,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Override a single attendance record. Sets is_overridden=true."""
    rec = await db.execute(
        text("SELECT * FROM attendance_records WHERE id = :rid"),
        {"rid": record_id},
    )
    rec_row = rec.mappings().first()
    if not rec_row:
        raise HTTPException(404, f"Attendance record {record_id} not found")

    await db.execute(
        text(
            """
            UPDATE attendance_records
            SET status = :status,
                override_reason = :reason,
                is_overridden = TRUE,
                marked_by = :marked_by,
                marked_at = :marked_at,
                updated_at = NOW()
            WHERE id = :rid
        """
        ),
        {
            "rid": record_id,
            "status": body.status.value,
            "reason": body.override_reason,
            "marked_by": current_user["id"],
            "marked_at": _now(),
        },
    )
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "attendance_override",
        "attendance_records",
        resource_id=str(record_id),
        details={
            "old_status": rec_row["status"],
            "new_status": body.status.value,
            "reason": body.override_reason,
        },
        request=request,
    )
    await db.commit()

    updated = await db.execute(
        text("SELECT * FROM attendance_records WHERE id = :rid"),
        {"rid": record_id},
    )
    row = updated.mappings().first()
    return AttendanceRecordOut(**dict(row))


# ═══════════════════════════════════════════════════════════════════════════════
#  ATTENDANCE SUMMARIES
# ═══════════════════════════════════════════════════════════════════════════════


@router.get(
    "/attendance/summary/student/{student_id}",
    response_model=StudentFullSummaryResponse,
)
@limiter.limit("60/minute")
async def get_student_summary(
    request: Request,
    student_id: str,
    semester: int = Query(..., ge=1, le=8),
    from_date: date | None = None,
    to_date: date | None = None,
    include_od: bool = Query(True),
    include_condonation: bool = Query(True),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Full subject-wise breakdown with L/T/P and eligibility per subject."""
    # Verify student exists
    stu = await db.execute(
        text("SELECT id, name FROM students WHERE id = :sid"),
        {"sid": student_id},
    )
    stu_row = stu.mappings().first()
    if not stu_row:
        raise HTTPException(404, f"Student {student_id} not found")

    calc = AttendanceCalculator(db)
    summaries = await calc.get_student_full_summary(
        student_id=student_id,
        semester=semester,
        from_date=from_date,
        to_date=to_date,
    )

    total_attended = sum(s.total_attended for s in summaries)
    total_sessions = sum(s.total_sessions for s in summaries)
    overall = Decimal("0.00")
    if total_sessions > 0:
        overall = (Decimal(total_attended * 100) / Decimal(total_sessions)).quantize(
            Decimal("0.01")
        )

    at_risk = any(s.at_risk for s in summaries)

    return StudentFullSummaryResponse(
        student_id=student_id,
        student_name=stu_row["name"],
        semester=semester,
        subjects=summaries,
        overall_percentage=overall,
        overall_at_risk=at_risk,
    )


@router.get("/attendance/summary/section", response_model=SectionSummaryResponse)
@limiter.limit("60/minute")
async def get_section_summary(
    request: Request,
    department_code: str = Query(...),
    year: int = Query(..., ge=1, le=4),
    section: str = Query(...),
    semester: int = Query(..., ge=1, le=8),
    from_date: date | None = None,
    to_date: date | None = None,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Full section x subject matrix."""
    calc = AttendanceCalculator(db)
    rows = await calc.get_section_summary(
        department_code=department_code,
        year=year,
        section=section,
        semester=semester,
        from_date=from_date,
        to_date=to_date,
    )

    totals = [r.overall_percentage for r in rows]
    avg = Decimal("0.00")
    if totals:
        avg = (sum(totals) / len(totals)).quantize(Decimal("0.01"))
    below_75 = sum(1 for t in totals if t < Decimal("75"))
    below_85 = sum(1 for t in totals if t < Decimal("85"))

    return SectionSummaryResponse(
        department_code=department_code,
        year=year,
        section=section,
        semester=semester,
        from_date=from_date,
        to_date=to_date,
        students=rows,
        section_average=avg,
        below_75_count=below_75,
        below_85_count=below_85,
    )


@router.get("/attendance/defaulters", response_model=DefaulterListResponse)
@limiter.limit("60/minute")
async def get_defaulters(
    request: Request,
    department_code: str | None = None,
    year: int | None = None,
    section: str | None = None,
    semester: int | None = None,
    threshold: float = Query(75.0, ge=0, le=100),
    export_format: str = Query("json", pattern="^(json|xlsx)$"),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Defaulter list grouped by barred (<75%) and at-risk (75-85%)."""
    calc = AttendanceCalculator(db)
    defaulters = await calc.get_defaulter_list(
        department_code=department_code,
        year=year,
        section=section,
        threshold=threshold,
        semester=semester,
    )

    barred = [d for d in defaulters if d.overall_percentage < Decimal("75")]
    at_risk = [
        d for d in defaulters if Decimal("75") <= d.overall_percentage < Decimal("85")
    ]

    if export_format == "xlsx":
        buf = await asyncio.to_thread(
            generate_defaulter_report,
            barred=barred,
            at_risk=at_risk,
            department_code=department_code or "ALL",
            year=year,
            section=section,
            semester=semester,
        )
        return StreamingResponse(
            io.BytesIO(buf),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=defaulter_list.xlsx"},
        )

    return DefaulterListResponse(
        threshold=Decimal(str(threshold)),
        total_defaulters=len(defaulters),
        barred=barred,
        at_risk=at_risk,
    )


@router.get("/attendance/exam-eligibility", response_model=ExamEligibilityResponse)
@limiter.limit("60/minute")
async def get_exam_eligibility(
    request: Request,
    department_code: str = Query(...),
    year: int = Query(..., ge=1, le=4),
    section: str = Query(...),
    semester: int = Query(..., ge=1, le=8),
    export_format: str = Query("json", pattern="^(json|xlsx)$"),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Per-student per-subject exam eligibility: eligible/conditional/barred."""
    dept = await db.execute(
        text("SELECT id FROM departments WHERE code = :code"),
        {"code": department_code},
    )
    dept_row = dept.mappings().first()
    if not dept_row:
        return ExamEligibilityResponse(
            department_code=department_code,
            year=year,
            section=section,
            semester=semester,
            students=[],
        )

    dept_id = dept_row["id"]

    students_result = await db.execute(
        text(
            """
            SELECT id, name
            FROM students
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
        return ExamEligibilityResponse(
            department_code=department_code,
            year=year,
            section=section,
            semester=semester,
            students=[],
        )

    student_ids = [s["id"] for s in students]

    # One preloaded section query for all student x subject x session_type stats.
    stats_result = await db.execute(
        text(
            """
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
              AND sub.semester = :semester
            GROUP BY s.id, s.name, sess.subject_id, sub.code, sub.name, sess.session_type
            ORDER BY s.name, sub.code, sess.session_type
        """
        ),
        {
            "dept_id": dept_id,
            "year": year,
            "section": section,
            "semester": semester,
        },
    )
    stats_rows = stats_result.mappings().all()

    cond_result = await db.execute(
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

    stats_map: dict[tuple[str, int], dict] = {}
    for r in stats_rows:
        key = (r["student_id"], int(r["subject_id"]))
        if key not in stats_map:
            stats_map[key] = {
                "subject_code": r["subject_code"] or "",
                "subject_name": r["subject_name"] or "",
                "L": {"total": 0, "attended": 0},
                "T": {"total": 0, "attended": 0},
                "P": {"total": 0, "attended": 0},
            }
        stype = r["session_type"]
        if stype in ("L", "T", "P"):
            stats_map[key][stype]["total"] = int(r["total_sessions"] or 0)
            stats_map[key][stype]["attended"] = int(r["attended_sessions"] or 0)

    student_eligibilities = []
    for stu in students:
        sid = stu["id"]
        subj_keys = sorted(
            [k for k in stats_map.keys() if k[0] == sid],
            key=lambda k: stats_map[k]["subject_code"],
        )
        elig_results = []
        overall_status = EligibilityStatus.eligible

        for _, subj_id in subj_keys:
            data = stats_map[(sid, subj_id)]
            total_sessions = (
                data["L"]["total"] + data["T"]["total"] + data["P"]["total"]
            )
            total_attended = (
                data["L"]["attended"] + data["T"]["attended"] + data["P"]["attended"]
            )
            raw = (
                Decimal("0.00")
                if total_sessions == 0
                else (Decimal(total_attended * 100) / Decimal(total_sessions)).quantize(
                    Decimal("0.01")
                )
            )

            condoned = cond_map.get((sid, subj_id), 0)
            effective_attended = total_attended + condoned
            effective = (
                Decimal("0.00")
                if total_sessions == 0
                else (
                    Decimal(effective_attended * 100) / Decimal(total_sessions)
                ).quantize(Decimal("0.01"))
            )

            if effective >= Decimal("75"):
                status = EligibilityStatus.eligible
            elif effective >= Decimal("65") and condoned > 0:
                status = EligibilityStatus.conditional
            else:
                status = EligibilityStatus.barred

            shortfall = 0
            if effective < Decimal("75") and total_sessions > 0:
                needed = int(
                    (Decimal("0.75") * total_sessions).to_integral_value(
                        rounding=ROUND_HALF_UP
                    )
                )
                shortfall = max(0, needed - total_attended)

            er = EligibilityResult(
                student_id=sid,
                subject_id=subj_id,
                subject_code=data["subject_code"],
                subject_name=data["subject_name"],
                status=status,
                raw_percentage=raw,
                effective_percentage=effective,
                condonation_applied=condoned > 0,
                shortfall_sessions=shortfall,
            )
            elig_results.append(er)

            if status == EligibilityStatus.barred:
                overall_status = EligibilityStatus.barred
            elif (
                status == EligibilityStatus.conditional
                and overall_status != EligibilityStatus.barred
            ):
                overall_status = EligibilityStatus.conditional

        student_eligibilities.append(
            StudentEligibilityRow(
                student_id=sid,
                student_name=stu["name"],
                subjects=elig_results,
                overall_status=overall_status,
            )
        )

    resp = ExamEligibilityResponse(
        department_code=department_code,
        year=year,
        section=section,
        semester=semester,
        students=student_eligibilities,
    )

    if export_format == "xlsx":
        from app.services.reporting.report_phase2 import generate_exam_eligibility_report

        buf = await asyncio.to_thread(generate_exam_eligibility_report, resp)
        return StreamingResponse(
            io.BytesIO(buf),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": "attachment; filename=exam_eligibility.xlsx"
            },
        )

    return resp


# ═══════════════════════════════════════════════════════════════════════════════
#  OD REQUESTS
# ═══════════════════════════════════════════════════════════════════════════════


@router.post("/od-requests", response_model=ODRequestOut, status_code=201)
async def create_od_request(
    body: ODRequestCreate,
    request: Request,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create an OD request. Students or faculty can submit."""
    # Verify student
    stu = await db.execute(
        text("SELECT id FROM students WHERE id = :sid"),
        {"sid": body.student_id},
    )
    if not stu.mappings().first():
        raise HTTPException(404, f"Student {body.student_id} not found")

    # Verify session IDs exist
    for sid in body.session_ids:
        sess = await db.execute(
            text("SELECT id FROM sessions WHERE id = :sid"),
            {"sid": sid},
        )
        if not sess.mappings().first():
            raise HTTPException(404, f"Session {sid} not found")

    result = await db.execute(
        text(
            """
            INSERT INTO od_requests (student_id, session_ids, reason, event_name, event_type)
            VALUES (:student_id, :session_ids, :reason, :event_name, :event_type)
            RETURNING *
        """
        ),
        {
            "student_id": body.student_id,
            "session_ids": body.session_ids,
            "reason": body.reason,
            "event_name": body.event_name,
            "event_type": body.event_type.value if body.event_type else None,
        },
    )
    await db.commit()
    row = result.mappings().first()

    await write_audit_log(
        db,
        current_user["id"],
        "od_request_create",
        "od_requests",
        resource_id=str(row["id"]),
        request=request,
    )
    await db.commit()

    return _serialize_od_request(row)


@router.patch("/od-requests/{od_id}/approve", response_model=ODRequestOut)
async def approve_od_request(
    od_id: int,
    body: ODApprovalRequest,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Approve/reject an OD request. Faculty approves first, then HOD (admin)."""
    rec = await db.execute(
        text("SELECT * FROM od_requests WHERE id = :oid"),
        {"oid": od_id},
    )
    rec_row = rec.mappings().first()
    if not rec_row:
        raise HTTPException(404, f"OD request {od_id} not found")

    role = current_user["role"]
    new_status = body.status.value
    allowed_statuses = {
        "faculty": {"faculty_approved", "rejected"},
        "admin": {"hod_approved", "rejected"},
        "superadmin": {"hod_approved", "rejected"},
    }
    if new_status not in allowed_statuses.get(role, set()):
        raise HTTPException(403, f"Role '{role}' cannot set status '{new_status}'")

    allowed_transitions = {
        "pending": {"faculty_approved", "rejected"},
        "faculty_approved": {"hod_approved", "rejected"},
        "hod_approved": set(),
        "rejected": set(),
    }
    current_status = rec_row["status"]
    if new_status not in allowed_transitions.get(current_status, set()):
        raise HTTPException(400, f"Invalid transition {current_status} -> {new_status}")

    # Determine approval level
    update_fields = {"oid": od_id, "now": _now()}

    if body.status.value == "rejected":
        update_fields["rejection_reason"] = body.rejection_reason
        await db.execute(
            text(
                """
                UPDATE od_requests
                SET status = 'rejected',
                    rejection_reason = :rejection_reason,
                    resolved_at = :now
                WHERE id = :oid
            """
            ),
            update_fields,
        )
    elif role == "faculty":
        if rec_row["status"] != "pending":
            raise HTTPException(
                400, "Faculty can approve/reject only pending OD requests"
            )
        await db.execute(
            text(
                """
                UPDATE od_requests
                SET status = 'faculty_approved',
                    faculty_approved_by = :uid,
                    resolved_at = :now
                WHERE id = :oid
            """
            ),
            {**update_fields, "uid": current_user["id"]},
        )
    elif role in ("admin", "superadmin"):
        if rec_row["status"] != "faculty_approved":
            raise HTTPException(
                400,
                "HOD approval requires OD request to be faculty_approved",
            )
        await db.execute(
            text(
                """
                UPDATE od_requests
                SET status = 'hod_approved',
                    hod_approved_by = :uid,
                    resolved_at = :now
                WHERE id = :oid
            """
            ),
            {**update_fields, "uid": current_user["id"]},
        )

        # When HOD approves, upsert attendance records to od_present
        for sid in rec_row["session_ids"]:
            await db.execute(
                text(
                    """
                    INSERT INTO attendance_records (
                        session_id, student_id, status,
                        marked_via, marked_at, updated_at
                    )
                    VALUES (
                        CAST(:sess_id AS uuid), :stu_id, 'od_present',
                        'manual', NOW(), NOW()
                    )
                    ON CONFLICT (session_id, student_id) DO UPDATE SET
                        status = 'od_present',
                        updated_at = NOW()
                """
                ),
                {"sess_id": sid, "stu_id": rec_row["student_id"]},
            )
    else:
        raise HTTPException(400, "Invalid approval flow")

    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "od_request_approve",
        "od_requests",
        resource_id=str(od_id),
        details={"new_status": new_status},
        request=request,
    )
    await db.commit()

    updated = await db.execute(
        text("SELECT * FROM od_requests WHERE id = :oid"),
        {"oid": od_id},
    )
    return _serialize_od_request(updated.mappings().first())


@router.post("/od-requests/{od_id}/review", response_model=ODRequestOut)
async def review_od_request(
    od_id: int,
    body: ODReviewRequest,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Approve/reject an OD request using POST alias from the frontend client."""
    role = current_user["role"]
    
    # Map frontend status ('approved', 'rejected') to backend ODStatus
    if body.status == "rejected":
        backend_status = ODStatus.rejected
    elif body.status == "approved":
        if role == "faculty":
            backend_status = ODStatus.faculty_approved
        else:
            backend_status = ODStatus.hod_approved
    else:
        raise HTTPException(400, f"Unsupported status: {body.status}")

    # Instantiate the expected backend body
    approval_body = ODApprovalRequest(
        status=backend_status,
        rejection_reason=body.review_note
    )
    
    # Delegate to the original handler logic
    return await approve_od_request(
        od_id=od_id,
        body=approval_body,
        request=request,
        current_user=current_user,
        db=db
    )


@router.get("/od-requests", response_model=list[ODRequestOut])
async def list_od_requests(
    student_id: str | None = None,
    status: str | None = None,
    limit: int = Query(50, le=500),
    offset: int = Query(0, ge=0),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List OD requests with optional filters."""
    # Q-2 fix: build WHERE clause from a literal-only allow-list.
    # Values are always bound as named parameters; no user input ever enters the SQL string.
    clauses = []
    params: dict = {"limit": limit, "offset": offset}
    if student_id:
        clauses.append("student_id = :student_id")
        params["student_id"] = student_id
    if status:
        # Validate status against known values to prevent dirty data in the filter
        _VALID_OD_STATUSES = {"pending", "faculty_approved", "hod_approved", "rejected"}
        if status not in _VALID_OD_STATUSES:
            raise HTTPException(
                400,
                f"Invalid status filter '{status}'. Must be one of: {sorted(_VALID_OD_STATUSES)}",
            )
        clauses.append("status = :status")
        params["status"] = status

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    # Safe: 'where' contains only literal strings from the allow-list above, never user input.
    result = await db.execute(
        text(
            "SELECT * FROM od_requests"
            + where
            + " ORDER BY created_at DESC LIMIT :limit OFFSET :offset"
        ),
        params,
    )
    return [_serialize_od_request(r) for r in result.mappings().all()]


# ═══════════════════════════════════════════════════════════════════════════════
#  CONDONATION REQUESTS
# ═══════════════════════════════════════════════════════════════════════════════


@router.post(
    "/condonation-requests", response_model=CondonationRequestOut, status_code=201
)
async def create_condonation_request(
    body: CondonationRequestCreate,
    request: Request,
    supporting_doc: UploadFile | None = File(None),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a condonation request with optional supporting document."""
    # 1. Fetch subject semester
    subject_q = await db.execute(
        text("SELECT semester FROM subjects WHERE id = :sub_id"),
        {"sub_id": body.subject_id},
    )
    subj_row = subject_q.mappings().first()
    semester = subj_row["semester"] if subj_row else 1
    if not isinstance(semester, int) or isinstance(semester, bool):
        semester = 1

    # 2. Get student summary to enforce 65% aggregate attendance floor
    from app.services.attendance.calculator import AttendanceCalculator
    calc = AttendanceCalculator(db)
    summaries = await calc.get_student_full_summary(
        student_id=body.student_id,
        semester=semester
    )
    total_attended = sum(s.total_attended for s in summaries)
    total_sessions = sum(s.total_sessions for s in summaries)
    
    if total_sessions > 0:
        from decimal import Decimal
        overall_percentage = (Decimal(total_attended * 100) / Decimal(total_sessions)).quantize(
            Decimal("0.01")
        )
        if overall_percentage < Decimal("65.00"):
            raise HTTPException(
                status_code=400,
                detail=f"Aggregate attendance ({overall_percentage}%) is below the 65% floor. Condonation is not allowed."
            )

    # 3. Handle file upload and enforce medical evidence requirement
    doc_path = None
    if supporting_doc and supporting_doc.filename:
        import os

        upload_dir = os.path.join("uploads", "condonation")
        os.makedirs(upload_dir, exist_ok=True)
        safe_name = f"{body.student_id}_{body.subject_id}_{int(_now().timestamp())}_{supporting_doc.filename}"
        doc_path = os.path.join(upload_dir, safe_name)
        content = await supporting_doc.read()
        with open(doc_path, "wb") as f:
            f.write(content)

    if body.condonation_ground == "ill-health" and not doc_path:
        raise HTTPException(
            status_code=400,
            detail="Documentary evidence (supporting document) is required for condonation on medical grounds."
        )

    result = await db.execute(
        text(
            """
            INSERT INTO condonation_requests
                (student_id, subject_id, session_ids, reason, supporting_doc_path, condonation_ground)
            VALUES
                (:student_id, :subject_id, :session_ids, :reason, :doc_path, :ground)
            RETURNING *
            """
        ),
        {
            "student_id": body.student_id,
            "subject_id": body.subject_id,
            "session_ids": body.session_ids,
            "reason": body.reason,
            "doc_path": doc_path,
            "ground": body.condonation_ground,
        },
    )
    await db.commit()
    row = result.mappings().first()

    await write_audit_log(
        db,
        current_user["id"],
        "condonation_create",
        "condonation_requests",
        resource_id=str(row["id"]),
        request=request,
    )
    await db.commit()

    return _serialize_condonation_request(row)


@router.patch(
    "/condonation-requests/{cond_id}/decide", response_model=CondonationRequestOut
)
async def decide_condonation(
    cond_id: int,
    body: CondonationDecisionRequest,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin", "condonation_committee")),
    db: AsyncSession = Depends(get_db),
):
    """HOD/admin approves or rejects a condonation request."""
    rec = await db.execute(
        text("SELECT id, student_id, subject_id, condonation_ground, supporting_doc_path FROM condonation_requests WHERE id = :cid"),
        {"cid": cond_id},
    )
    row = rec.mappings().first()
    if not row:
        raise HTTPException(404, f"Condonation request {cond_id} not found")

    if body.hod_decision.value == "approved":
        # 1. Fetch subject semester
        subject_q = await db.execute(
            text("SELECT semester FROM subjects WHERE id = :sub_id"),
            {"sub_id": row["subject_id"]},
        )
        subj_row = subject_q.mappings().first()
        semester = subj_row["semester"] if subj_row else 1
        if not isinstance(semester, int) or isinstance(semester, bool):
            semester = 1

        # 2. Get student summary to enforce 65% aggregate attendance floor
        from app.services.attendance.calculator import AttendanceCalculator
        calc = AttendanceCalculator(db)
        summaries = await calc.get_student_full_summary(
            student_id=row["student_id"],
            semester=semester
        )
        total_attended = sum(s.total_attended for s in summaries)
        total_sessions = sum(s.total_sessions for s in summaries)
        
        if total_sessions > 0:
            from decimal import Decimal
            overall_percentage = (Decimal(total_attended * 100) / Decimal(total_sessions)).quantize(
                Decimal("0.01")
            )
            if overall_percentage < Decimal("65.00"):
                raise HTTPException(
                    status_code=400,
                    detail=f"Aggregate attendance ({overall_percentage}%) is below the 65% floor. Condonation cannot be approved."
                )

        # 3. Medical ground check
        if row.get("condonation_ground", "other") == "ill-health" and not row.get("supporting_doc_path"):
            raise HTTPException(
                status_code=400,
                detail="Condonation on medical grounds (ill-health) cannot be approved without documentary evidence."
            )

    await db.execute(
        text(
            """
            UPDATE condonation_requests
            SET hod_id = :hod_id,
                hod_decision = :decision,
                hod_remarks = :remarks,
                sessions_condoned = :condoned,
                resolved_at = :now
            WHERE id = :cid
        """
        ),
        {
            "cid": cond_id,
            "hod_id": current_user["id"],
            "decision": body.hod_decision.value,
            "remarks": body.hod_remarks,
            "condoned": body.sessions_condoned,
            "now": _now(),
        },
    )
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "condonation_decide",
        "condonation_requests",
        resource_id=str(cond_id),
        details={
            "decision": body.hod_decision.value,
            "sessions_condoned": body.sessions_condoned,
        },
        request=request,
    )
    await db.commit()

    updated = await db.execute(
        text("SELECT * FROM condonation_requests WHERE id = :cid"),
        {"cid": cond_id},
    )
    return _serialize_condonation_request(updated.mappings().first())


@router.post(
    "/condonation-requests/{cond_id}/review", response_model=CondonationRequestOut
)
async def review_condonation(
    cond_id: int,
    body: CondonationReviewRequest,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin", "condonation_committee")),
    db: AsyncSession = Depends(get_db),
):
    """Approve/reject a condonation request using POST alias from the frontend client."""
    # Convert 'approved'/'rejected' status to HOD CondonationDecision
    if body.status == "approved":
        decision = CondonationDecision.approved
    elif body.status == "rejected":
        decision = CondonationDecision.rejected
    else:
        raise HTTPException(400, f"Unsupported status: {body.status}")

    # Determine sessions condoned if approved.
    # In R22, the condonation should cover the shortfall (if any).
    sessions_condoned = 0
    if decision == CondonationDecision.approved:
        try:
            # Query the condonation request subject and student info
            req_query = await db.execute(
                text("SELECT student_id, subject_id FROM condonation_requests WHERE id = :cid"),
                {"cid": cond_id},
            )
            req_row = req_query.mappings().first()
            if req_row:
                student_id = req_row["student_id"]
                subject_id = req_row["subject_id"]
                
                import math

                from app.services.attendance.calculator import AttendanceCalculator
                calc = AttendanceCalculator(db)
                summary = await calc.get_student_subject_summary(
                    student_id=student_id,
                    subject_id=subject_id,
                    include_condonation=False
                )
                total_sessions = summary.total_sessions
                total_attended = summary.total_attended
                if total_sessions > 0:
                    required_attended = math.ceil(0.75 * total_sessions)
                    shortfall = required_attended - total_attended
                    if shortfall > 0:
                        # Condonation is typically up to 10% (between 65% and 75%)
                        max_allowed = math.ceil(0.10 * total_sessions)
                        sessions_condoned = min(shortfall, max_allowed)
        except Exception as exc:
            logger.warning("Error calculating condonation shortfall: %s", exc)
            sessions_condoned = 3  # Fallback standard

    # Instantiate the expected backend body
    decision_body = CondonationDecisionRequest(
        hod_decision=decision,
        hod_remarks=body.hod_note,
        sessions_condoned=sessions_condoned
    )
    
    # Delegate to the original handler logic
    return await decide_condonation(
        cond_id=cond_id,
        body=decision_body,
        request=request,
        current_user=current_user,
        db=db
    )


class CondonationVCDecisionRequest(BaseModel):
    decision: str = "approved"
    fee_amount: float = 500.0
    remarks: str | None = None


@router.post(
    "/condonation-requests/{cond_id}/vc-decide", response_model=CondonationRequestOut
)
@router.patch(
    "/condonation-requests/{cond_id}/vc-decide", response_model=CondonationRequestOut
)
async def vc_decide_condonation(
    cond_id: int,
    body: CondonationVCDecisionRequest,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin", "condonation_committee")),
    db: AsyncSession = Depends(get_db),
):
    """Final Vice-Chancellor / Committee decision on condonation request."""
    rec = await db.execute(
        text("SELECT id, student_id, subject_id FROM condonation_requests WHERE id = :cid"),
        {"cid": cond_id},
    )
    row = rec.mappings().first()
    if not row:
        raise HTTPException(404, f"Condonation request {cond_id} not found")

    decision_clean = body.decision.strip().lower()
    final_status = "approved" if decision_clean in ("approved", "upheld") else "rejected"

    await db.execute(
        text(
            """
            UPDATE condonation_requests
            SET hod_decision = :decision,
                hod_remarks = COALESCE(:remarks, hod_remarks),
                resolved_at = :now
            WHERE id = :cid
            """
        ),
        {
            "cid": cond_id,
            "decision": final_status,
            "remarks": body.remarks,
            "now": _now(),
        },
    )
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "condonation_vc_decide",
        "condonation_requests",
        resource_id=str(cond_id),
        details={"decision": final_status, "fee_amount": body.fee_amount},
        request=request,
    )
    await db.commit()

    updated = await db.execute(
        text("SELECT * FROM condonation_requests WHERE id = :cid"),
        {"cid": cond_id},
    )
    return _serialize_condonation_request(updated.mappings().first())


@router.get("/condonation-requests", response_model=list[CondonationRequestOut])
async def list_condonation_requests(
    student_id: str | None = None,
    subject_id: int | None = None,
    hod_decision: str | None = None,
    limit: int = Query(50, le=500),
    offset: int = Query(0, ge=0),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List condonation requests with optional filters."""
    # Q-2 fix: clause names are all literal strings; values are always named parameters.
    clauses = []
    params: dict = {"limit": limit, "offset": offset}
    if student_id:
        clauses.append("student_id = :student_id")
        params["student_id"] = student_id
    if subject_id:
        clauses.append("subject_id = :subject_id")
        params["subject_id"] = subject_id
    if hod_decision:
        _VALID_DECISIONS = {"pending", "approved", "rejected"}
        if hod_decision not in _VALID_DECISIONS:
            raise HTTPException(
                400,
                f"Invalid hod_decision filter '{hod_decision}'. "
                f"Must be one of: {sorted(_VALID_DECISIONS)}",
            )
        clauses.append("hod_decision = :hod_decision")
        params["hod_decision"] = hod_decision

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    # Safe: 'where' contains only literal strings from the allow-list above, never user input.
    result = await db.execute(
        text(
            "SELECT * FROM condonation_requests"
            + where
            + " ORDER BY created_at DESC LIMIT :limit OFFSET :offset"
        ),
        params,
    )
    return [_serialize_condonation_request(r) for r in result.mappings().all()]


# ═══════════════════════════════════════════════════════════════════════════════
#  REPORTS (Streaming XLSX)
# ═══════════════════════════════════════════════════════════════════════════════


@router.get("/reports/section-attendance")
@limiter.limit("10/minute")
async def report_section_attendance(
    request: Request,
    department_code: str = Query(...),
    year: int = Query(..., ge=1, le=4),
    section: str = Query(...),
    semester: int = Query(..., ge=1, le=8),
    from_date: date | None = None,
    to_date: date | None = None,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Multi-sheet XLSX: Summary, L-Attendance, T-Attendance, P-Attendance, Defaulter List."""
    calc = AttendanceCalculator(db)
    rows = await calc.get_section_summary(
        department_code=department_code,
        year=year,
        section=section,
        semester=semester,
        from_date=from_date,
        to_date=to_date,
    )

    buf = await asyncio.to_thread(
        generate_section_attendance_report,
        students=rows,
        department_code=department_code,
        year=year,
        section=section,
        semester=semester,
        from_date=from_date,
        to_date=to_date,
    )

    return StreamingResponse(
        io.BytesIO(buf),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=section_attendance.xlsx"},
    )


@router.get("/reports/defaulter-list")
@limiter.limit("10/minute")
async def report_defaulter_list(
    request: Request,
    department_code: str = Query(...),
    year: int = Query(..., ge=1, le=4),
    section: str = Query(...),
    semester: int = Query(..., ge=1, le=8),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Single-sheet XLSX with VFSTR letterhead, barred + at-risk sections."""
    calc = AttendanceCalculator(db)
    defaulters = await calc.get_defaulter_list(
        department_code=department_code,
        year=year,
        section=section,
        threshold=85.0,
        semester=semester,
    )

    barred = [d for d in defaulters if d.overall_percentage < Decimal("75")]
    at_risk = [
        d for d in defaulters if Decimal("75") <= d.overall_percentage < Decimal("85")
    ]

    buf = await asyncio.to_thread(
        generate_defaulter_report,
        barred=barred,
        at_risk=at_risk,
        department_code=department_code,
        year=year,
        section=section,
        semester=semester,
    )

    return StreamingResponse(
        io.BytesIO(buf),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=defaulter_list.xlsx"},
    )


@router.get("/reports/faculty-load")
@limiter.limit("10/minute")
async def report_faculty_load(
    request: Request,
    department_code: str = Query(...),
    semester: int = Query(..., ge=1, le=8),
    from_date: date | None = None,
    to_date: date | None = None,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Faculty load report: sessions scheduled vs conducted per faculty/subject."""
    # Get department_id
    dept = await db.execute(
        text("SELECT id FROM departments WHERE code = :code"),
        {"code": department_code},
    )
    dept_row = dept.mappings().first()
    if not dept_row:
        raise HTTPException(404, f"Department {department_code} not found")

    date_clauses = []
    params: dict = {"dept_id": dept_row["id"]}
    if from_date:
        date_clauses.append("sess.session_date >= :from_date")
        params["from_date"] = from_date
    if to_date:
        date_clauses.append("sess.session_date <= :to_date")
        params["to_date"] = to_date

    date_where = (" AND " + " AND ".join(date_clauses)) if date_clauses else ""

    result = await db.execute(
        text(
            f"""
            SELECT
                u.full_name AS faculty_name,
                sub.name AS subject_name,
                sess.section,
                COUNT(sess.id) AS total_scheduled,
                COUNT(sess.id) FILTER (WHERE sess.status = 'completed') AS total_conducted
            FROM sessions sess
            JOIN users u ON sess.faculty_id = u.id
            JOIN subjects sub ON sess.subject_id = sub.id
            WHERE sess.department_id = :dept_id
              {date_where}
            GROUP BY u.full_name, sub.name, sess.section
            ORDER BY u.full_name, sub.name, sess.section
        """
        ),
        params,
    )
    rows = result.mappings().all()

    faculty_data = []
    for r in rows:
        total_sched = int(r["total_scheduled"])
        total_cond = int(r["total_conducted"])
        pct = round(100 * total_cond / total_sched, 2) if total_sched else 0
        faculty_data.append(
            {
                "faculty_name": r["faculty_name"],
                "subject": r["subject_name"],
                "section": r["section"],
                "total_scheduled": total_sched,
                "total_conducted": total_cond,
                "pct_conducted": pct,
            }
        )

    buf = await asyncio.to_thread(
        generate_faculty_load_report,
        data=faculty_data,
        department_code=department_code,
        semester=semester,
        from_date=from_date,
        to_date=to_date,
    )

    return StreamingResponse(
        io.BytesIO(buf),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=faculty_load.xlsx"},
    )


@router.get("/reports/semester-summary")
@limiter.limit("10/minute")
async def report_semester_summary(
    request: Request,
    department_code: str = Query(...),
    semester: int = Query(..., ge=1, le=8),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Cumulative report for exam cell. Multi-sheet XLSX: one per section."""
    # Get department_id
    dept = await db.execute(
        text("SELECT id FROM departments WHERE code = :code"),
        {"code": department_code},
    )
    dept_row = dept.mappings().first()
    if not dept_row:
        raise HTTPException(404, f"Department {department_code} not found")

    # Find all sections
    sections_result = await db.execute(
        text(
            """
            SELECT DISTINCT year, section FROM students
            WHERE department_id = :dept_id AND is_active = TRUE
            ORDER BY year, section
        """
        ),
        {"dept_id": dept_row["id"]},
    )
    sections = sections_result.mappings().all()

    calc = AttendanceCalculator(db)
    all_section_data = {}
    for sec in sections:
        rows = await calc.get_section_summary(
            department_code=department_code,
            year=sec["year"],
            section=sec["section"],
            semester=semester,
        )
        label = f"Year{sec['year']}-{sec['section']}"
        all_section_data[label] = rows

    buf = await asyncio.to_thread(
        generate_semester_summary_report,
        sections_data=all_section_data,
        department_code=department_code,
        semester=semester,
    )

    return StreamingResponse(
        io.BytesIO(buf),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=semester_summary.xlsx"},
    )
