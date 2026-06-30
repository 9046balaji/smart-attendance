"""
Phase 2 — MOOC/Swayam Tracking API routes.

Endpoints:
    POST /api/v1/admin/mooc/enroll          — enroll student in MOOC course
    POST /api/v1/admin/mooc/{id}/complete    — mark completion + certificate upload
    GET  /api/v1/mooc/student/{student_id}   — student MOOC enrollments
    GET  /api/v1/reports/mooc-summary        — section-wise MOOC summary
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
from datetime import date, datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, require_role, write_audit_log
from app.core.database import get_db
from app.core.rate_limiter import limiter
from app.models.schemas_phase2 import (
    MOOCEnrollmentOut,
    MOOCEnrollRequest,
    MOOCSummaryResponse,
    MOOCSummaryStudent,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Phase 2 — MOOC Tracking"])


def _now():
    return datetime.now(timezone.utc)


@router.post("/admin/mooc/enroll", response_model=MOOCEnrollmentOut, status_code=201)
async def mooc_enroll(
    body: MOOCEnrollRequest,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Enroll a student in a MOOC course."""
    # Verify student
    stu = await db.execute(
        text("SELECT id FROM students WHERE id = :sid"),
        {"sid": body.student_id},
    )
    if not stu.mappings().first():
        raise HTTPException(404, f"Student {body.student_id} not found")

    result = await db.execute(
        text(
            """
            INSERT INTO mooc_enrollments
                (student_id, course_name, platform, course_code, credits,
                 enrollment_date, semester, academic_year)
            VALUES
                (:student_id, :course_name, :platform, :course_code, :credits,
                 :enrollment_date, :semester, :academic_year)
            RETURNING *
        """
        ),
        {
            "student_id": body.student_id,
            "course_name": body.course_name,
            "platform": body.platform.value,
            "course_code": body.course_code,
            "credits": body.credits,
            "enrollment_date": body.enrollment_date,
            "semester": body.semester,
            "academic_year": body.academic_year,
        },
    )
    await db.commit()
    row = result.mappings().first()

    await write_audit_log(
        db,
        current_user["id"],
        "mooc_enroll",
        "mooc_enrollments",
        resource_id=str(row["id"]),
        request=request,
    )
    await db.commit()

    return MOOCEnrollmentOut(**dict(row))


@router.post("/admin/mooc/{enrollment_id}/complete", response_model=MOOCEnrollmentOut)
async def mooc_complete(
    enrollment_id: int,
    request: Request,
    completion_date: date = Form(...),
    certificate: UploadFile | None = File(None),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Mark MOOC enrollment as completed with optional certificate upload."""
    rec = await db.execute(
        text("SELECT id, student_id FROM mooc_enrollments WHERE id = :eid"),
        {"eid": enrollment_id},
    )
    rec_row = rec.mappings().first()
    if not rec_row:
        raise HTTPException(404, f"MOOC enrollment {enrollment_id} not found")

    cert_path = None
    if certificate and certificate.filename:
        upload_dir = os.path.join("uploads", "mooc_certificates")
        os.makedirs(upload_dir, exist_ok=True)
        safe_name = f"{rec_row['student_id']}_{enrollment_id}_{certificate.filename}"
        cert_path = os.path.join(upload_dir, safe_name)
        content = await certificate.read()
        with open(cert_path, "wb") as f:
            f.write(content)

    await db.execute(
        text(
            """
            UPDATE mooc_enrollments
            SET completion_date = :completion_date,
                completion_status = 'completed',
                certificate_path = COALESCE(:cert_path, certificate_path),
                verified_by = :verified_by,
                verified_at = :verified_at
            WHERE id = :eid
        """
        ),
        {
            "eid": enrollment_id,
            "completion_date": completion_date,
            "cert_path": cert_path,
            "verified_by": current_user["id"],
            "verified_at": _now(),
        },
    )
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "mooc_complete",
        "mooc_enrollments",
        resource_id=str(enrollment_id),
        request=request,
    )
    await db.commit()

    updated = await db.execute(
        text("SELECT * FROM mooc_enrollments WHERE id = :eid"),
        {"eid": enrollment_id},
    )
    return MOOCEnrollmentOut(**dict(updated.mappings().first()))


@router.get("/mooc/student/{student_id}", response_model=list[MOOCEnrollmentOut])
async def get_student_mooc(
    student_id: str,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return all MOOC enrollments for a student."""
    result = await db.execute(
        text(
            """
            SELECT * FROM mooc_enrollments
            WHERE student_id = :sid
            ORDER BY enrollment_date DESC NULLS LAST, created_at DESC
        """
        ),
        {"sid": student_id},
    )
    return [MOOCEnrollmentOut(**dict(r)) for r in result.mappings().all()]


@router.get("/reports/mooc-summary", response_model=MOOCSummaryResponse)
@limiter.limit("10/minute")
async def mooc_summary_report(
    request: Request,
    department_code: str = Query(...),
    year: int = Query(..., ge=1, le=4),
    semester: int = Query(..., ge=1, le=8),
    export_format: str = Query("json", pattern="^(json|xlsx)$"),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Section-wise MOOC completion summary. R22 requires 9 elective credits via MOOC."""
    # Get students in this department/year
    students_result = await db.execute(
        text(
            """
            SELECT s.id, s.name, s.section
            FROM students s
            LEFT JOIN departments d ON s.department_id = d.id
            WHERE (d.code = :dept OR s.department = :dept)
              AND s.year = :year
              AND s.is_active = TRUE
            ORDER BY s.section, s.name
        """
        ),
        {"dept": department_code, "year": year},
    )
    students = students_result.mappings().all()

    summary_students = []
    met_9_credits = 0

    student_ids = [s["id"] for s in students]
    enrollments_by_student: dict[str, list[MOOCEnrollmentOut]] = {
        sid: [] for sid in student_ids
    }
    if student_ids:
        all_enrollments_result = await db.execute(
            text(
                """
                SELECT * FROM mooc_enrollments
                WHERE student_id = ANY(:student_ids)
                ORDER BY student_id, enrollment_date DESC NULLS LAST, created_at DESC
            """
            ),
            {"student_ids": student_ids},
        )
        for r in all_enrollments_result.mappings().all():
            enrollments_by_student[r["student_id"]].append(MOOCEnrollmentOut(**dict(r)))

    for stu in students:
        enrollments = enrollments_by_student.get(stu["id"], [])

        total_credits_enrolled = sum(e.credits or 0 for e in enrollments)
        total_credits_completed = sum(
            e.credits or 0 for e in enrollments if e.completion_status == "completed"
        )

        if total_credits_completed >= 9:
            met_9_credits += 1

        summary_students.append(
            MOOCSummaryStudent(
                student_id=stu["id"],
                student_name=stu["name"],
                section=stu["section"] or "",
                enrollments=enrollments,
                total_credits_enrolled=total_credits_enrolled,
                total_credits_completed=total_credits_completed,
            )
        )

    resp = MOOCSummaryResponse(
        department_code=department_code,
        year=year,
        semester=semester,
        students=summary_students,
        total_students=len(students),
        students_met_9_credits=met_9_credits,
    )

    if export_format == "xlsx":
        buf = await asyncio.to_thread(_generate_mooc_xlsx, resp)
        return StreamingResponse(
            io.BytesIO(buf),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=mooc_summary.xlsx"},
        )

    return resp


def _generate_mooc_xlsx(data: MOOCSummaryResponse) -> bytes:
    """Generate MOOC summary XLSX with VFSTR header."""
    from openpyxl import Workbook

    from app.services.reporting.report_phase2 import (
        _BORDER,
        _CENTER,
        _GREEN_FILL,
        _HEADER_FILL,
        _HEADER_FONT,
        _RED_FILL,
        _WHITE_FONT,
        _auto_width,
        _to_bytes,
        _write_vfstr_header,
    )

    wb = Workbook()
    ws = wb.active
    ws.title = "MOOC Summary"

    headers = [
        "S.No",
        "Student ID",
        "Student Name",
        "Section",
        "Courses Enrolled",
        "Credits Enrolled",
        "Credits Completed",
        "Status",
    ]
    max_col = len(headers)

    start_row = _write_vfstr_header(
        ws,
        max_col,
        data.department_code,
        data.year,
        None,
        data.semester,
        title="MOOC/Swayam Summary Report (R22 - 9 Credits Required)",
    )

    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=start_row, column=c, value=h)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.border = _BORDER
        cell.alignment = _CENTER

    for i, stu in enumerate(data.students, 1):
        row = start_row + i
        ws.cell(row=row, column=1, value=i).border = _BORDER
        ws.cell(row=row, column=2, value=stu.student_id).border = _BORDER
        ws.cell(row=row, column=3, value=stu.student_name).border = _BORDER
        ws.cell(row=row, column=4, value=stu.section).border = _BORDER
        ws.cell(row=row, column=5, value=len(stu.enrollments)).border = _BORDER
        ws.cell(row=row, column=6, value=stu.total_credits_enrolled).border = _BORDER
        ws.cell(row=row, column=7, value=stu.total_credits_completed).border = _BORDER

        met = stu.total_credits_completed >= 9
        cell = ws.cell(row=row, column=8, value="MET" if met else "NOT MET")
        cell.fill = _GREEN_FILL if met else _RED_FILL
        cell.font = _WHITE_FONT
        cell.border = _BORDER
        cell.alignment = _CENTER

    # Summary row
    summary_row = start_row + len(data.students) + 2
    ws.cell(row=summary_row, column=1, value=f"Total Students: {data.total_students}")
    ws.cell(
        row=summary_row + 1,
        column=1,
        value=f"Students Met 9 Credits: {data.students_met_9_credits}",
    )
    pct = (
        (data.students_met_9_credits / data.total_students * 100)
        if data.total_students
        else 0
    )
    ws.cell(row=summary_row + 2, column=1, value=f"Completion Rate: {pct:.1f}%")

    _auto_width(ws)
    return _to_bytes(wb)
