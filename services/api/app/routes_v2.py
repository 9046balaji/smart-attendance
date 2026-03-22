"""
Phase 1 — FastAPI Router for VFSTR endpoints.

Mounts under the main FastAPI app. All write endpoints require admin/superadmin JWT.
"""

import logging
import asyncio
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import get_current_user, require_role, write_audit_log
from .database import get_db
from .holidays import (
    create_holiday,
    delete_holiday,
    import_holidays_bulk,
    list_holidays,
)
from .schemas_v2 import (
    FaceEnrollV2Response,
    HolidayCreateRequest,
    HolidayImportResponse,
    HolidayOut,
    SessionGenerateRequest,
    SessionGenerateResponse,
    StudentBulkImportResponse,
    StudentV2Out,
    TimetableUploadResponse,
)
from .students_v2 import (
    bulk_import_students_v2,
    face_enroll_student_v2,
    list_students_v2,
    parse_student_import_xlsx,
)
from .timetable_v2 import (
    generate_sessions_for_range,
    get_timetable_week,
    parse_timetable_xlsx_v2,
    store_timetable_slots_v2,
)

logger = logging.getLogger(__name__)

router = APIRouter()


# ═══════════════════════════════════════════════════════════════════════════════
#  TASK 1A — Timetable Upload & Session Generation
# ═══════════════════════════════════════════════════════════════════════════════

@router.post(
    "/api/v1/admin/timetable/upload",
    response_model=TimetableUploadResponse,
    status_code=201,
)
async def upload_timetable(
    request: Request,
    file: UploadFile = File(...),
    department_code: str = Form(...),
    year: int = Form(...),
    section: str = Form(...),
    academic_year: str = Form(...),
    semester: int = Form(...),
    effective_from: date = Form(...),
    force: bool = Query(default=False),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Upload a timetable XLSX (pipe-delimited cells) for a department/section."""
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(422, "File must be an .xlsx spreadsheet")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(422, "Uploaded file is empty")

    MAX_SIZE = 10 * 1024 * 1024
    if len(file_bytes) > MAX_SIZE:
        raise HTTPException(413, "File too large (max 10 MB)")

    # Parse XLSX
    slots, warnings, parse_errors = parse_timetable_xlsx_v2(
        file_bytes=file_bytes,
        department_code=department_code,
        year=year,
        section=section,
        effective_from=effective_from,
    )

    if not slots and not parse_errors:
        raise HTTPException(
            422,
            detail=f"No valid slots found. Warnings: {warnings}",
        )

    # Store in DB
    created, store_warnings, store_errors = await store_timetable_slots_v2(
        db, slots, force=force
    )

    all_warnings = warnings + store_warnings
    all_errors = parse_errors + store_errors

    await write_audit_log(
        db, current_user["id"], "timetable_upload_v2", "timetable",
        details={
            "department_code": department_code,
            "year": year,
            "section": section,
            "academic_year": academic_year,
            "semester": semester,
            "slots_created": created,
        },
        request=request,
    )
    await db.commit()

    logger.info(
        "Timetable v2 upload: dept=%s year=%d sec=%s — %d slots created",
        department_code, year, section, created,
    )

    return TimetableUploadResponse(
        slots_created=created,
        warnings=all_warnings,
        errors=all_errors,
    )


@router.post(
    "/api/v1/admin/sessions/generate",
    response_model=SessionGenerateResponse,
    status_code=201,
)
async def generate_sessions(
    request: Request,
    body: SessionGenerateRequest,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Generate session records from timetable for a date range.

    Skips Sundays and holidays.
    """
    sessions_created, days_skipped, days_processed = await generate_sessions_for_range(
        db,
        from_date=body.from_date,
        to_date=body.to_date,
        department_code=body.department_code,
        campus_id=body.campus_id,
    )

    await write_audit_log(
        db, current_user["id"], "sessions_generate", "sessions",
        details={
            "from_date": body.from_date.isoformat(),
            "to_date": body.to_date.isoformat(),
            "department_code": body.department_code,
            "sessions_created": sessions_created,
            "days_processed": days_processed,
        },
        request=request,
    )
    await db.commit()

    return SessionGenerateResponse(
        sessions_created=sessions_created,
        days_skipped_holiday=days_skipped,
        days_processed=days_processed,
    )


@router.get("/api/v1/timetable")
async def get_timetable(
    department_code: str = Query(...),
    year: int = Query(...),
    section: str = Query(...),
    week_start: date = Query(..., description="Monday of the week (YYYY-MM-DD)"),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return timetable grid for a section for the given week, with holiday flags."""
    return await get_timetable_week(db, department_code, year, section, week_start)


# ═══════════════════════════════════════════════════════════════════════════════
#  TASK 1B — Student Bulk Import
# ═══════════════════════════════════════════════════════════════════════════════

@router.post(
    "/api/v1/admin/students/import",
    response_model=StudentBulkImportResponse,
    status_code=201,
)
async def import_students_v2(
    request: Request,
    file: UploadFile = File(...),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Bulk-import students from XLSX with extended fields + guardian info."""
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(422, "File must be an .xlsx spreadsheet")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(422, "Uploaded file is empty")

    MAX_SIZE = 20 * 1024 * 1024
    if len(file_bytes) > MAX_SIZE:
        raise HTTPException(413, "File too large (max 20 MB)")

    rows, parse_errors = parse_student_import_xlsx(file_bytes)

    if not rows and parse_errors:
        raise HTTPException(422, detail=f"No students parsed. Errors: {parse_errors}")

    created, updated, import_errors = await bulk_import_students_v2(db, rows)

    all_errors = [
        {"row": e.get("row", 0), "student_id": e.get("student_id"), "reason": e.get("reason", "")}
        for e in parse_errors + import_errors
    ]

    await write_audit_log(
        db, current_user["id"], "student_import_v2", "students",
        details={
            "total": len(rows) + len(parse_errors),
            "created": created,
            "updated": updated,
            "errors": len(all_errors),
        },
        request=request,
    )
    await db.commit()

    logger.info("Student v2 import: total=%d created=%d updated=%d errors=%d",
                len(rows) + len(parse_errors), created, updated, len(all_errors))

    return StudentBulkImportResponse(
        total=len(rows) + len(parse_errors),
        created=created,
        updated=updated,
        errors=all_errors,
    )


@router.post(
    "/api/v1/admin/students/{student_id}/face-enroll",
    response_model=FaceEnrollV2Response,
)
async def face_enroll_v2(
    student_id: str,
    request: Request,
    photo: UploadFile = File(...),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Upload a face photo, extract FAISS encoding, store as JSONB."""
    ct = (photo.content_type or "").lower()
    if ct not in ("image/jpeg", "image/png", "image/jpg"):
        raise HTTPException(422, f"Invalid image type '{ct}'. Upload JPEG or PNG.")

    photo_bytes = await photo.read()
    MAX_PHOTO = 5 * 1024 * 1024
    if len(photo_bytes) > MAX_PHOTO:
        raise HTTPException(413, "Photo too large (max 5 MB)")

    try:
        result = await face_enroll_student_v2(db, student_id, photo_bytes)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))

    # Safety net: ensure v2 flow pushes to FAISS for non-placeholder embeddings.
    if (not result.get("is_face_placeholder")) and (not result.get("faiss_index_updated")):
        try:
            from .enrollment_sections.enrollment import add_to_faiss

            await asyncio.to_thread(
                add_to_faiss,
                student_id,
                result.get("student_name", student_id),
                result["embedding"],
            )
        except Exception as exc:
            logger.error("Route-level FAISS update failed for %s: %s", student_id, exc)

    await write_audit_log(
        db, current_user["id"], "face_enroll_v2", "students",
        resource_id=student_id, request=request,
    )
    await db.commit()

    return FaceEnrollV2Response(
        success=result["success"],
        encoding_dim=result["encoding_dim"],
    )


@router.get("/api/v1/students", response_model=list[StudentV2Out])
async def get_students_v2(
    department_code: Optional[str] = None,
    year: Optional[int] = None,
    section: Optional[str] = None,
    is_active: Optional[bool] = None,
    search: Optional[str] = None,
    limit: int = Query(default=50, le=500),
    offset: int = Query(default=0, ge=0),
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Paginated student list with filters. search matches student_id or name."""
    rows, total = await list_students_v2(
        db,
        department_code=department_code,
        year=year,
        section=section,
        is_active=is_active,
        search=search,
        limit=limit,
        offset=offset,
    )

    return [
        StudentV2Out(
            id=r["id"],
            name=r["name"],
            email=r.get("email"),
            phone=r.get("phone"),
            department=r.get("department"),
            department_code=r.get("department_code"),
            year=r.get("year"),
            section=r.get("section"),
            campus_id=r.get("campus_id"),
            is_lateral_entry=r.get("is_lateral_entry", False),
            enrollment_date=r.get("enrollment_date"),
            dob=r.get("dob"),
            is_active=r.get("is_active", True),
            has_face_enrolled=r.get("has_face_enrolled", False),
            created_at=r.get("created_at"),
        )
        for r in rows
    ]


# ═══════════════════════════════════════════════════════════════════════════════
#  TASK 1C — Holiday Calendar Management
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/api/v1/admin/holidays", response_model=HolidayOut, status_code=201)
async def create_holiday_endpoint(
    request: Request,
    body: HolidayCreateRequest,
    cancel_sessions: bool = Query(default=False),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Create a holiday. Optionally cancel sessions for that date."""
    holiday_dict, warnings = await create_holiday(
        db,
        campus_id=body.campus_id,
        holiday_date=body.holiday_date,
        name=body.name,
        holiday_type=body.type,
        cancel_sessions=cancel_sessions,
    )

    await write_audit_log(
        db, current_user["id"], "holiday_create", "holidays",
        details={
            "holiday_date": body.holiday_date.isoformat(),
            "name": body.name,
            "warnings": warnings,
        },
        request=request,
    )
    await db.commit()

    return HolidayOut(**holiday_dict)


@router.post(
    "/api/v1/admin/holidays/import",
    response_model=HolidayImportResponse,
    status_code=201,
)
async def import_holidays_endpoint(
    request: Request,
    file: UploadFile = File(...),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Bulk-import holidays from XLSX or CSV."""
    fname = file.filename or ""
    if not (fname.lower().endswith(".xlsx") or fname.lower().endswith(".csv")):
        raise HTTPException(422, "File must be .xlsx or .csv")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(422, "Uploaded file is empty")

    created, errors = await import_holidays_bulk(db, file_bytes, fname)

    await write_audit_log(
        db, current_user["id"], "holiday_import", "holidays",
        details={"created": created, "errors": len(errors)},
        request=request,
    )
    await db.commit()

    return HolidayImportResponse(total=created + len(errors), created=created, errors=errors)


@router.get("/api/v1/holidays", response_model=list[HolidayOut])
async def get_holidays(
    campus_id: Optional[int] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List holidays with optional campus/date filters."""
    rows = await list_holidays(db, campus_id=campus_id, from_date=from_date, to_date=to_date)
    return [HolidayOut(**r) for r in rows]


@router.delete("/api/v1/admin/holidays/{holiday_id}", status_code=200)
async def remove_holiday(
    holiday_id: int,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Delete a holiday. Does NOT auto-recreate sessions."""
    deleted = await delete_holiday(db, holiday_id)
    if not deleted:
        raise HTTPException(404, f"Holiday {holiday_id} not found")

    await write_audit_log(
        db, current_user["id"], "holiday_delete", "holidays",
        resource_id=str(holiday_id), request=request,
    )
    await db.commit()

    return {"status": "deleted", "id": holiday_id}
