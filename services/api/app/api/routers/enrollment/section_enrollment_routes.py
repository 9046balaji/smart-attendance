"""
Section-specific Student Enrollment Routes

Provides endpoints for section-scoped face enrollment and attendance.
"""

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy import text

from app.core.security import require_role, write_audit_log
from app.core.database import get_db
from app.services.enrollment.enrollment import _decode_uploaded_image, _get_models
from app.models.schemas import FaceEnrollResponse
from app.services.faiss.section_faiss import add_to_section_faiss, build_section_index_from_master

router = APIRouter(tags=["Section Enrollment"])

_DEPARTMENT_ALIASES = {
    "AIANDML": "AIML",
}
_BATCH_YEAR_TO_STUDY_YEAR = {
    2025: 1,
    2024: 2,
    2023: 3,
    2022: 4,
}


def _canonicalize_section_id(section_id: str) -> str:
    parts = [part.strip() for part in section_id.split("-") if part.strip()]
    if not parts:
        return section_id

    department = _DEPARTMENT_ALIASES.get(parts[0].upper(), parts[0].upper())

    if len(parts) >= 3:
        year_token = parts[1]
        section = "-".join(parts[2:]).upper()
        if year_token.isdigit():
            year_value = int(year_token)
            year_value = _BATCH_YEAR_TO_STUDY_YEAR.get(year_value, year_value)
            return f"{department}-{year_value}-{section}"
        return f"{department}-{year_token.upper()}-{section}"

    if len(parts) == 2:
        return f"{department}-{parts[1].upper()}"

    return department


@router.post("/api/v1/sections/{section_id}/students/{student_id}/enroll-face")
async def enroll_face_section(
    section_id: str,
    student_id: str,
    request: Request,
    photo: UploadFile = File(...),
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """
    Enroll a student's face in a specific section.

    This creates a section-scoped face embedding that can only be used
    to mark attendance for students in this section.
    """
    # Verify student exists and belongs to section
    result = await db.execute(
        text(
            """
            SELECT id, name, department, year, section 
            FROM students 
            WHERE id = :id AND is_active = TRUE
        """
        ),
        {"id": student_id},
    )
    student_row = result.mappings().first()

    if not student_row:
        raise HTTPException(status_code=404, detail=f"Student '{student_id}' not found")

    # Verify student belongs to the section
    # Parse section_id format: "DEPT-SECTION" or "DEPT-YEAR-SECTION"
    dept = student_row["department"]
    year = student_row["year"]
    section = student_row["section"]

    # Validate section_id matches student's section
    expected_section_id = f"{dept}-{year}-{section}" if year else f"{dept}-{section}"
    if section_id != expected_section_id:
        raise HTTPException(
            status_code=400,
            detail=f"Student belongs to section {expected_section_id}, not {section_id}",
        )

    # Process photo
    max_photo_size = 5 * 1024 * 1024
    photo_bytes = await photo.read()
    if len(photo_bytes) > max_photo_size:
        raise HTTPException(status_code=413, detail="Photo too large (max 5 MB).")

    ct = (photo.content_type or "").lower()
    if ct not in ("image/jpeg", "image/png", "image/jpg"):
        raise HTTPException(
            status_code=422, detail=f"Invalid image type '{ct}'. Upload JPEG or PNG."
        )

    # Decode and detect face
    image = _decode_uploaded_image(photo_bytes)
    if image is None:
        raise HTTPException(status_code=422, detail="Could not decode image.")

    detector, recognizer = _get_models()
    faces = detector.detect(image, conf_threshold=0.4, nms_threshold=0.4)

    if len(faces) == 0:
        raise HTTPException(status_code=422, detail="No face detected in photo.")
    if len(faces) > 1:
        raise HTTPException(
            status_code=422,
            detail=f"Multiple faces detected ({len(faces)}). Use a photo with exactly 1 face.",
        )

    # Extract embedding
    from app.utils.face_align import align_face

    best_face = faces[0]
    aligned = align_face(image, best_face)
    embedding = recognizer.get_embedding(aligned)

    # Save photo
    from pathlib import Path

    PHOTOS_DIR = Path(__file__).resolve().parents[3] / "data" / "photos"
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)

    max_dim = 640
    h, w = image.shape[:2]
    if max(h, w) > max_dim:
        scale = max_dim / max(h, w)
        import cv2

        image = cv2.resize(image, (int(w * scale), int(h * scale)))

    photo_filename = f"{student_id}.jpg"
    photo_path = PHOTOS_DIR / photo_filename
    relative_photo_path = f"photos/{photo_filename}"

    import cv2

    cv2.imwrite(str(photo_path), image, [cv2.IMWRITE_JPEG_QUALITY, 90])

    # Update student record
    import json

    face_encoding_json = json.dumps(embedding.tolist())

    await db.execute(
        text(
            """
            UPDATE students SET
                face_image_path = :face_image_path,
                face_encoding = CAST(:face_encoding AS jsonb),
                enrolled_at = NOW()
            WHERE id = :id
        """
        ),
        {
            "face_image_path": relative_photo_path,
            "face_encoding": face_encoding_json,
            "id": student_id,
        },
    )
    await db.commit()

    # Add to section FAISS index
    section_faiss_updated = add_to_section_faiss(
        section_id=section_id,
        student_id=student_id,
        student_name=student_row["name"],
        embedding=embedding,
    )

    await write_audit_log(
        db,
        current_user["id"],
        "face_enroll_section",
        "students",
        resource_id=student_id,
        details={"section_id": section_id},
        request=request,
    )

    return FaceEnrollResponse(
        student_id=student_id,
        photo_path=relative_photo_path,
        embedding_dim=512,
        faiss_index_updated=section_faiss_updated,
        faces_detected=1,
        message="Face enrolled successfully in section.",
    )


@router.get("/api/v1/sections/{section_id}/students")
async def list_section_students(
    section_id: str,
    search: str | None = None,
    has_embedding: bool | None = None,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
    limit: int = 200,
    offset: int = 0,
):
    """List students in a specific section."""
    section_id = _canonicalize_section_id(section_id)
    # Parse section_id to extract filters
    # Expected format: "DEPT-YEAR-SECTION" or "DEPT-SECTION"
    parts = section_id.split("-")

    if len(parts) >= 3:
        department = parts[0]
        year = int(parts[1]) if parts[1].isdigit() else None
        section = "-".join(parts[2:])
    else:
        department = parts[0]
        year = None
        section = parts[1] if len(parts) > 1 else None

    conditions = ["is_active = :is_active"]
    params: dict = {"is_active": True, "limit": limit, "offset": offset}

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
        conditions.append("face_encoding IS NOT NULL")
    elif has_embedding is False:
        conditions.append("face_encoding IS NULL")
    if search:
        conditions.append("(name ILIKE :q OR id ILIKE :q)")
        params["q"] = f"%{search}%"

    where = "WHERE " + " AND ".join(conditions)

    result = await db.execute(
        text(
            f"""
             SELECT id, name, department, year, section, enrolled_at, is_active,
                 (face_image_path IS NOT NULL OR face_encoding IS NOT NULL) AS has_face_enrolled
            FROM students
            {where}
            ORDER BY name
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    )

    students = [dict(r) for r in result.mappings().all()]

    # Add section FAISS count
    from app.services.faiss.section_faiss import get_section_student_count

    faiss_count = get_section_student_count(section_id)

    return {
        "students": students,
        "section_id": section_id,
        "faiss_enrolled": faiss_count,
    }


@router.post("/api/v1/sections/{section_id}/attendance/validate")
async def validate_section_attendance(
    section_id: str,
    student_id: str,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """
    Validate if a student belongs to a section for attendance purposes.

    Returns validation result with section membership info.
    """
    result = await db.execute(
        text(
            """
            SELECT id, name, department, year, section 
            FROM students 
            WHERE id = :id AND is_active = TRUE
        """
        ),
        {"id": student_id},
    )
    student_row = result.mappings().first()

    if not student_row:
        return {
            "valid": False,
            "student_id": student_id,
            "message": "Student not found",
        }

    # Parse section_id
    parts = section_id.split("-")
    if len(parts) >= 3:
        expected_dept = parts[0]
        expected_year = int(parts[1]) if parts[1].isdigit() else None
        expected_section = "-".join(parts[2:])
    else:
        expected_dept = parts[0]
        expected_year = None
        expected_section = parts[1] if len(parts) > 1 else None

    actual_dept = student_row["department"]
    actual_year = student_row["year"]
    actual_section = student_row["section"]

    dept_match = expected_dept == actual_dept
    year_match = expected_year is None or expected_year == actual_year
    section_match = expected_section == actual_section

    is_member = dept_match and year_match and section_match

    return {
        "valid": is_member,
        "student_id": student_id,
        "student_name": student_row["name"],
        "section_id": section_id,
        "student_section": (
            f"{actual_dept}-{actual_year}-{actual_section}"
            if actual_year
            else f"{actual_dept}-{actual_section}"
        ),
        "matches_section": is_member,
        "match_details": {
            "department": dept_match,
            "year": year_match,
            "section": section_match,
        },
    }


@router.post("/api/v1/sections/{section_id}/sync-index")
async def sync_section_index(
    section_id: str,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """
    Build (or rebuild) the section-specific FAISS index from the master index.

    This is a one-time operation you run after changing section enrollments or
    after the master index is updated.  The resulting per-section index speeds up
    recognition and is what ``search_in_section`` uses going forward.

    Falls back to master-index search automatically until this has been called.
    """
    canonical_section_id = _canonicalize_section_id(section_id)
    result = build_section_index_from_master(canonical_section_id)

    if not result["success"]:
        raise HTTPException(
            status_code=500,
            detail=result.get("error", "Failed to build section index"),
        )

    await write_audit_log(
        db,
        current_user["id"],
        "section_index_sync",
        "sections",
        resource_id=canonical_section_id,
        details={
            "section_id": canonical_section_id,
            "students_added": result["students_added"],
        },
        request=None,
    )

    return {
        "status": "ok",
        "section_id": canonical_section_id,
        "students_indexed": result["students_added"],
        "message": (
            f"Section index for '{canonical_section_id}' built with {result['students_added']} students. "
            "Recognition will now use the section-specific index."
        ),
    }
