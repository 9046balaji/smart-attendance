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
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_role, write_audit_log
from app.core.database import get_db
from app.services.enrollment.enrollment import (
    bulk_upsert_students,
    parse_student_csv,
    parse_student_xlsx,
    process_face_enrollment,
    process_face_enrollment_multi,
)
from app.models.schemas import (
    FaceEnrollResponse,
    StudentImportResponse,
    StudentOutEnhanced,
    StudentStats,
)

router = APIRouter(tags=["Enrollment"])


@router.post(
    "/api/v1/students/import", response_model=StudentImportResponse, status_code=201
)
async def import_students(
    request: Request,
    file: UploadFile = File(...),
    format: str = Form(default="xlsx"),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Bulk-import students from an XLSX (AIML Attendance Report) or CSV file."""
    max_import_size = 20 * 1024 * 1024
    contents = await file.read()
    if len(contents) > max_import_size:
        raise HTTPException(413, "File too large (max 20 MB).")

    fname = (file.filename or "").lower()

    from fastapi.concurrency import run_in_threadpool

    if format == "xlsx" or fname.endswith(".xlsx"):
        students, warnings = await run_in_threadpool(parse_student_xlsx, contents)
    elif format == "csv" or fname.endswith(".csv"):
        students, warnings = await run_in_threadpool(parse_student_csv, contents)
    else:
        raise HTTPException(422, f"Unsupported format '{format}'. Use 'xlsx' or 'csv'.")

    if not students and warnings:
        raise HTTPException(422, detail="No students parsed. " + "; ".join(warnings))

    counts = await bulk_upsert_students(db, students)

    sections_found = sorted(
        {f"{s.year or '?'} {s.department or '?'}-{s.section or '?'}" for s in students}
    )

    await write_audit_log(
        db,
        current_user["id"],
        "student_import",
        "students",
        details={
            "total": len(students),
            "inserted": counts["inserted"],
            "updated": counts["updated"],
        },
        request=request,
    )

    return StudentImportResponse(
        status="imported",
        total_processed=len(students),
        inserted=counts["inserted"],
        updated=counts["updated"],
        skipped=counts["skipped"],
        warnings=warnings,
        sections_found=sections_found,
    )


@router.post(
    "/api/v1/students/{student_id}/enroll-face", response_model=FaceEnrollResponse
)
async def enroll_face(
    student_id: str,
    request: Request,
    photo: UploadFile = File(...),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Upload a face photo for a single student; extracts embedding and updates FAISS."""
    max_photo_size = 5 * 1024 * 1024

    ct = (photo.content_type or "").lower()
    if ct not in ("image/jpeg", "image/png", "image/jpg"):
        raise HTTPException(422, f"Invalid image type '{ct}'. Upload JPEG or PNG.")

    photo_bytes = await photo.read()
    if len(photo_bytes) > max_photo_size:
        raise HTTPException(413, "Photo too large (max 5 MB).")

    try:
        result = await process_face_enrollment(db, student_id, photo_bytes)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))

    await write_audit_log(
        db,
        current_user["id"],
        "face_enroll",
        "students",
        resource_id=student_id,
        request=request,
    )

    return FaceEnrollResponse(
        student_id=result["student_id"],
        photo_path=result["photo_path"],
        embedding_dim=result["embedding_dim"],
        faiss_index_updated=result["faiss_index_updated"],
        faces_detected=result["faces_detected"],
        message="Face enrolled successfully.",
    )


@router.post(
    "/api/v1/students/{student_id}/enroll-face-batch", response_model=FaceEnrollResponse
)
async def enroll_face_batch(
    student_id: str,
    request: Request,
    photos: list[UploadFile] = File(...),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Upload multiple photos and create a centroid embedding for robust enrollment."""
    if len(photos) < 3:
        raise HTTPException(422, "Upload at least 3 photos for centroid enrollment.")
    if len(photos) > 10:
        raise HTTPException(422, "Upload at most 10 photos per enrollment request.")

    max_photo_size = 5 * 1024 * 1024
    photo_bytes_list: list[bytes] = []
    for photo in photos:
        ct = (photo.content_type or "").lower()
        if ct not in ("image/jpeg", "image/png", "image/jpg"):
            raise HTTPException(422, f"Invalid image type '{ct}'. Upload JPEG or PNG.")
        raw = await photo.read()
        if len(raw) > max_photo_size:
            raise HTTPException(413, "One or more photos exceed max 5 MB.")
        photo_bytes_list.append(raw)

    try:
        result = await process_face_enrollment_multi(db, student_id, photo_bytes_list)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))

    await write_audit_log(
        db,
        current_user["id"],
        "face_enroll_batch",
        "students",
        resource_id=student_id,
        details={"images": len(photos), "valid_faces": result["faces_detected"]},
        request=request,
    )

    return FaceEnrollResponse(
        student_id=result["student_id"],
        photo_path=result["photo_path"],
        embedding_dim=result["embedding_dim"],
        faiss_index_updated=result["faiss_index_updated"],
        faces_detected=result["faces_detected"],
        message="Centroid face enrollment completed.",
    )


@router.get("/api/v1/students/stats", response_model=StudentStats)
async def student_stats(
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Return aggregate enrollment statistics."""
    r = await db.execute(
        text(
            """
        SELECT
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE photo_path IS NOT NULL) AS with_face,
            COUNT(*) FILTER (WHERE photo_path IS NULL) AS without_face
        FROM students WHERE is_active = TRUE
        """
        )
    )
    row = r.mappings().first()
    total = row["total"]
    with_face = row["with_face"]
    without_face = row["without_face"]

    r2 = await db.execute(
        text(
            """
        SELECT COALESCE(department, 'Unknown') AS dept, COUNT(*) AS cnt
        FROM students WHERE is_active = TRUE
        GROUP BY department ORDER BY cnt DESC
        """
        )
    )
    by_dept = {r["dept"]: r["cnt"] for r in r2.mappings().all()}

    r3 = await db.execute(
        text(
            """
        SELECT COALESCE(year::text, 'Unknown') AS yr, COUNT(*) AS cnt
        FROM students WHERE is_active = TRUE
        GROUP BY year ORDER BY year
        """
        )
    )
    by_year = {r["yr"]: r["cnt"] for r in r3.mappings().all()}

    r4 = await db.execute(
        text(
            """
        SELECT COALESCE(department || '-' || section, 'Unknown') AS sec, COUNT(*) AS cnt
        FROM students WHERE is_active = TRUE AND section IS NOT NULL
        GROUP BY department, section ORDER BY sec
        """
        )
    )
    by_section = {r["sec"]: r["cnt"] for r in r4.mappings().all()}

    return StudentStats(
        total_students=total,
        with_face_enrolled=with_face,
        without_face_enrolled=without_face,
        by_department=by_dept,
        by_year=by_year,
        by_section=by_section,
    )


@router.get("/api/v1/students", response_model=list[StudentOutEnhanced])
async def list_students(
    search: str | None = None,
    department: str | None = None,
    year: int | None = None,
    section: str | None = None,
    has_embedding: bool | None = None,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    is_active: bool = True,
    limit: int = Query(default=200, le=1000),
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    """List students with optional filters for department, year, section, and face enrollment."""
    conditions = ["is_active = :is_active"]
    params: dict = {"is_active": is_active, "limit": limit, "offset": offset}

    if search:
        conditions.append("(name ILIKE :q OR id ILIKE :q)")
        params["q"] = f"%{search}%"
    if department:
        conditions.append("department = :dept")
        params["dept"] = department
    if year is not None:
        conditions.append("year = :year")
        params["year"] = year
    if section:
        conditions.append("section = :sec")
        params["sec"] = section
    if has_embedding is True:
        conditions.append("embedding IS NOT NULL")
    elif has_embedding is False:
        conditions.append("embedding IS NULL")

    where = "WHERE " + " AND ".join(conditions)

    result = await db.execute(
        text(
            f"""
            SELECT id, name, department, year, section, enrolled_at, is_active,
                   (photo_path IS NOT NULL) AS has_face_enrolled
            FROM students
            {where}
            ORDER BY name
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    )
    return [StudentOutEnhanced(**dict(r)) for r in result.mappings().all()]
