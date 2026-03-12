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

import io
import logging
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .attendance_calculator import AttendanceCalculator
from .auth import get_current_user, require_role, write_audit_log
from .database import get_db
from .report_phase2 import (
    generate_defaulter_report,
    generate_faculty_load_report,
    generate_section_attendance_report,
    generate_semester_summary_report,
)
from .schemas_phase2 import (
    AttendanceBulkMarkRequest,
    AttendanceMarkRequest,
    AttendanceMarkResponse,
    AttendanceOverrideRequest,
    AttendanceRecordOut,
    CondonationDecisionRequest,
    CondonationRequestCreate,
    CondonationRequestOut,
    DefaulterListResponse,
    DefaulterRecord,
    EligibilityResult,
    EligibilityStatus,
    ExamEligibilityResponse,
    ODApprovalRequest,
    ODRequestCreate,
    ODRequestOut,
    SectionSummaryResponse,
    StudentEligibilityRow,
    StudentFullSummaryResponse,
    StudentSectionRow,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Phase 2 — Attendance Engine"])


def _now():
    return datetime.now(timezone.utc)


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
        if sess_row["faculty_id"] and str(sess_row["faculty_id"]) != str(current_user["id"]):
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
            errors.append({"student_id": item.student_id, "error": "Student not found or inactive"})
            continue

        # Upsert attendance record
        result = await db.execute(
            text("""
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
            """),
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
        text("UPDATE sessions SET status = 'completed' WHERE id = :sid AND status != 'cancelled'"),
        {"sid": session_id},
    )
    await db.commit()

    await write_audit_log(
        db, current_user["id"], "attendance_mark", "attendance_records",
        details={"session_id": session_id, "marked": marked, "updated": updated},
        request=request,
    )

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
        text("""
            SELECT id, status, department_id, year, section
            FROM sessions WHERE id = :sid
        """),
        {"sid": session_id},
    )
    sess_row = sess.mappings().first()
    if not sess_row:
        raise HTTPException(404, f"Session {session_id} not found")
    if sess_row["status"] == "cancelled":
        raise HTTPException(400, "Cannot mark attendance for a cancelled session")

    # Get all students in the section
    all_students = await db.execute(
        text("""
            SELECT s.id FROM students s
            WHERE s.department_id = :dept_id
              AND s.year = :year
              AND s.section = :section
              AND s.is_active = TRUE
        """),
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
            text("""
                SELECT s.id FROM students s
                LEFT JOIN departments d ON s.department_id = d.id
                WHERE (s.department = (
                    SELECT code FROM departments WHERE id = :dept_id
                ) OR d.id = :dept_id)
                  AND s.year = :year
                  AND s.section = :section
                  AND s.is_active = TRUE
            """),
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
            text("""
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
            """),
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
        text("UPDATE sessions SET status = 'completed' WHERE id = :sid AND status != 'cancelled'"),
        {"sid": session_id},
    )
    await db.commit()

    await write_audit_log(
        db, current_user["id"], "attendance_mark_bulk", "attendance_records",
        details={"session_id": session_id, "marked": marked, "updated": updated},
        request=request,
    )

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
        text("""
            UPDATE attendance_records
            SET status = :status,
                override_reason = :reason,
                is_overridden = TRUE,
                marked_by = :marked_by,
                marked_at = :marked_at,
                updated_at = NOW()
            WHERE id = :rid
        """),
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
        db, current_user["id"], "attendance_override", "attendance_records",
        resource_id=str(record_id),
        details={
            "old_status": rec_row["status"],
            "new_status": body.status.value,
            "reason": body.override_reason,
        },
        request=request,
    )

    updated = await db.execute(
        text("SELECT * FROM attendance_records WHERE id = :rid"),
        {"rid": record_id},
    )
    row = updated.mappings().first()
    return AttendanceRecordOut(**dict(row))


# ═══════════════════════════════════════════════════════════════════════════════
#  ATTENDANCE SUMMARIES
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/attendance/summary/student/{student_id}", response_model=StudentFullSummaryResponse)
async def get_student_summary(
    student_id: str,
    semester: int = Query(..., ge=1, le=8),
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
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
        overall = (Decimal(total_attended * 100) / Decimal(total_sessions)).quantize(Decimal("0.01"))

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
async def get_section_summary(
    department_code: str = Query(...),
    year: int = Query(..., ge=1, le=4),
    section: str = Query(...),
    semester: int = Query(..., ge=1, le=8),
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Full section × subject matrix."""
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
async def get_defaulters(
    department_code: Optional[str] = None,
    year: Optional[int] = None,
    section: Optional[str] = None,
    semester: Optional[int] = None,
    threshold: float = Query(75.0, ge=0, le=100),
    export_format: str = Query("json", regex="^(json|xlsx)$"),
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
    at_risk = [d for d in defaulters if Decimal("75") <= d.overall_percentage < Decimal("85")]

    if export_format == "xlsx":
        buf = generate_defaulter_report(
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
async def get_exam_eligibility(
    department_code: str = Query(...),
    year: int = Query(..., ge=1, le=4),
    section: str = Query(...),
    semester: int = Query(..., ge=1, le=8),
    export_format: str = Query("json", regex="^(json|xlsx)$"),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Per-student per-subject exam eligibility: eligible/conditional/barred."""
    calc = AttendanceCalculator(db)
    section_rows = await calc.get_section_summary(
        department_code=department_code,
        year=year,
        section=section,
        semester=semester,
    )

    student_eligibilities = []
    for stu_row in section_rows:
        elig_results = []
        overall_status = EligibilityStatus.eligible
        for subj in stu_row.subjects:
            er = await calc.calculate_exam_eligibility(
                student_id=stu_row.student_id,
                subject_id=subj.subject_id,
                semester=semester,
            )
            elig_results.append(er)
            if er.status == EligibilityStatus.barred:
                overall_status = EligibilityStatus.barred
            elif er.status == EligibilityStatus.conditional and overall_status != EligibilityStatus.barred:
                overall_status = EligibilityStatus.conditional

        student_eligibilities.append(StudentEligibilityRow(
            student_id=stu_row.student_id,
            student_name=stu_row.student_name,
            subjects=elig_results,
            overall_status=overall_status,
        ))

    resp = ExamEligibilityResponse(
        department_code=department_code,
        year=year,
        section=section,
        semester=semester,
        students=student_eligibilities,
    )

    if export_format == "xlsx":
        from .report_phase2 import generate_exam_eligibility_report
        buf = generate_exam_eligibility_report(resp)
        return StreamingResponse(
            io.BytesIO(buf),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=exam_eligibility.xlsx"},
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
        text("""
            INSERT INTO od_requests (student_id, session_ids, reason, event_name, event_type)
            VALUES (:student_id, :session_ids, :reason, :event_name, :event_type)
            RETURNING *
        """),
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
        db, current_user["id"], "od_request_create", "od_requests",
        resource_id=str(row["id"]), request=request,
    )

    return ODRequestOut(**dict(row))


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

    # Determine approval level
    new_status = body.status.value
    update_fields = {"oid": od_id, "now": _now()}

    if body.status == "rejected":
        update_fields["rejection_reason"] = body.rejection_reason
        await db.execute(
            text("""
                UPDATE od_requests
                SET status = 'rejected',
                    rejection_reason = :rejection_reason,
                    resolved_at = :now
                WHERE id = :oid
            """),
            update_fields,
        )
    elif current_user["role"] == "faculty" and rec_row["status"] == "pending":
        await db.execute(
            text("""
                UPDATE od_requests
                SET status = 'faculty_approved',
                    faculty_approved_by = :uid,
                    resolved_at = :now
                WHERE id = :oid
            """),
            {**update_fields, "uid": current_user["id"]},
        )
    elif current_user["role"] in ("admin", "superadmin"):
        await db.execute(
            text("""
                UPDATE od_requests
                SET status = 'hod_approved',
                    hod_approved_by = :uid,
                    resolved_at = :now
                WHERE id = :oid
            """),
            {**update_fields, "uid": current_user["id"]},
        )

        # When HOD approves, update attendance records to od_present
        for sid in rec_row["session_ids"]:
            await db.execute(
                text("""
                    UPDATE attendance_records
                    SET status = 'od_present', updated_at = NOW()
                    WHERE session_id = :sess_id AND student_id = :stu_id
                """),
                {"sess_id": sid, "stu_id": rec_row["student_id"]},
            )
    else:
        raise HTTPException(400, "Invalid approval flow")

    await db.commit()

    await write_audit_log(
        db, current_user["id"], "od_request_approve", "od_requests",
        resource_id=str(od_id),
        details={"new_status": new_status},
        request=request,
    )

    updated = await db.execute(
        text("SELECT * FROM od_requests WHERE id = :oid"),
        {"oid": od_id},
    )
    return ODRequestOut(**dict(updated.mappings().first()))


@router.get("/od-requests", response_model=list[ODRequestOut])
async def list_od_requests(
    student_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = Query(50, le=500),
    offset: int = Query(0, ge=0),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List OD requests with optional filters."""
    clauses = []
    params: dict = {"limit": limit, "offset": offset}
    if student_id:
        clauses.append("student_id = :student_id")
        params["student_id"] = student_id
    if status:
        clauses.append("status = :status")
        params["status"] = status

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    result = await db.execute(
        text(f"SELECT * FROM od_requests{where} ORDER BY created_at DESC LIMIT :limit OFFSET :offset"),
        params,
    )
    return [ODRequestOut(**dict(r)) for r in result.mappings().all()]


# ═══════════════════════════════════════════════════════════════════════════════
#  CONDONATION REQUESTS
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/condonation-requests", response_model=CondonationRequestOut, status_code=201)
async def create_condonation_request(
    body: CondonationRequestCreate,
    request: Request,
    supporting_doc: Optional[UploadFile] = File(None),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a condonation request with optional supporting document."""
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

    result = await db.execute(
        text("""
            INSERT INTO condonation_requests
                (student_id, subject_id, session_ids, reason, supporting_doc_path)
            VALUES
                (:student_id, :subject_id, :session_ids, :reason, :doc_path)
            RETURNING *
        """),
        {
            "student_id": body.student_id,
            "subject_id": body.subject_id,
            "session_ids": body.session_ids,
            "reason": body.reason,
            "doc_path": doc_path,
        },
    )
    await db.commit()
    row = result.mappings().first()

    await write_audit_log(
        db, current_user["id"], "condonation_create", "condonation_requests",
        resource_id=str(row["id"]), request=request,
    )

    return CondonationRequestOut(**dict(row))


@router.patch("/condonation-requests/{cond_id}/decide", response_model=CondonationRequestOut)
async def decide_condonation(
    cond_id: int,
    body: CondonationDecisionRequest,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """HOD/admin approves or rejects a condonation request."""
    rec = await db.execute(
        text("SELECT id FROM condonation_requests WHERE id = :cid"),
        {"cid": cond_id},
    )
    if not rec.mappings().first():
        raise HTTPException(404, f"Condonation request {cond_id} not found")

    await db.execute(
        text("""
            UPDATE condonation_requests
            SET hod_id = :hod_id,
                hod_decision = :decision,
                hod_remarks = :remarks,
                sessions_condoned = :condoned,
                resolved_at = :now
            WHERE id = :cid
        """),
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
        db, current_user["id"], "condonation_decide", "condonation_requests",
        resource_id=str(cond_id),
        details={"decision": body.hod_decision.value, "sessions_condoned": body.sessions_condoned},
        request=request,
    )

    updated = await db.execute(
        text("SELECT * FROM condonation_requests WHERE id = :cid"),
        {"cid": cond_id},
    )
    return CondonationRequestOut(**dict(updated.mappings().first()))


@router.get("/condonation-requests", response_model=list[CondonationRequestOut])
async def list_condonation_requests(
    student_id: Optional[str] = None,
    subject_id: Optional[int] = None,
    hod_decision: Optional[str] = None,
    limit: int = Query(50, le=500),
    offset: int = Query(0, ge=0),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List condonation requests with optional filters."""
    clauses = []
    params: dict = {"limit": limit, "offset": offset}
    if student_id:
        clauses.append("student_id = :student_id")
        params["student_id"] = student_id
    if subject_id:
        clauses.append("subject_id = :subject_id")
        params["subject_id"] = subject_id
    if hod_decision:
        clauses.append("hod_decision = :hod_decision")
        params["hod_decision"] = hod_decision

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    result = await db.execute(
        text(f"SELECT * FROM condonation_requests{where} ORDER BY created_at DESC LIMIT :limit OFFSET :offset"),
        params,
    )
    return [CondonationRequestOut(**dict(r)) for r in result.mappings().all()]


# ═══════════════════════════════════════════════════════════════════════════════
#  REPORTS (Streaming XLSX)
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/reports/section-attendance")
async def report_section_attendance(
    department_code: str = Query(...),
    year: int = Query(..., ge=1, le=4),
    section: str = Query(...),
    semester: int = Query(..., ge=1, le=8),
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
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

    buf = generate_section_attendance_report(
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
async def report_defaulter_list(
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
    at_risk = [d for d in defaulters if Decimal("75") <= d.overall_percentage < Decimal("85")]

    buf = generate_defaulter_report(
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
async def report_faculty_load(
    department_code: str = Query(...),
    semester: int = Query(..., ge=1, le=8),
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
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
        text(f"""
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
        """),
        params,
    )
    rows = result.mappings().all()

    faculty_data = []
    for r in rows:
        total_sched = int(r["total_scheduled"])
        total_cond = int(r["total_conducted"])
        pct = round(100 * total_cond / total_sched, 2) if total_sched else 0
        faculty_data.append({
            "faculty_name": r["faculty_name"],
            "subject": r["subject_name"],
            "section": r["section"],
            "total_scheduled": total_sched,
            "total_conducted": total_cond,
            "pct_conducted": pct,
        })

    buf = generate_faculty_load_report(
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
async def report_semester_summary(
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
        text("""
            SELECT DISTINCT year, section FROM students
            WHERE department_id = :dept_id AND is_active = TRUE
            ORDER BY year, section
        """),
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

    buf = generate_semester_summary_report(
        sections_data=all_section_data,
        department_code=department_code,
        semester=semester,
    )

    return StreamingResponse(
        io.BytesIO(buf),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=semester_summary.xlsx"},
    )
