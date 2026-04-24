"""
Section-specific Student Enrollment Routes

Provides endpoints for section-scoped face enrollment and attendance.
"""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import require_role, write_audit_log
from ..database import get_db
from ..enrollment_sections.enrollment import _decode_uploaded_image, _get_models
from ..section_faiss import add_to_section_faiss
from ..schemas import FaceEnrollResponse

router = APIRouter(tags=["Section Enrollment"])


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
        text("""
            SELECT id, name, department, year, section 
            FROM students 
            WHERE id = :id AND is_active = TRUE
        """),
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
            detail=f"Student belongs to section {expected_section_id}, not {section_id}"
        )
    
    # Process photo
    max_photo_size = 5 * 1024 * 1024
    photo_bytes = await photo.read()
    if len(photo_bytes) > max_photo_size:
        raise HTTPException(status_code=413, detail="Photo too large (max 5 MB).")
    
    ct = (photo.content_type or "").lower()
    if ct not in ("image/jpeg", "image/png", "image/jpg"):
        raise HTTPException(status_code=422, detail=f"Invalid image type '{ct}'. Upload JPEG or PNG.")
    
    # Decode and detect face
    image = _decode_uploaded_image(photo_bytes)
    if image is None:
        raise HTTPException(status_code=422, detail="Could not decode image.")
    
    detector, recognizer = _get_models()
    faces = detector.detect(image, conf_threshold=0.4, nms_threshold=0.4)
    
    if len(faces) == 0:
        raise HTTPException(status_code=422, detail="No face detected in photo.")
    if len(faces) > 1:
        raise HTTPException(status_code=422, detail=f"Multiple faces detected ({len(faces)}). Use a photo with exactly 1 face.")
    
    # Extract embedding
    from ..face_align import align_face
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
        image = cv2.resize(image, (int(w * scale), int(h * scale)))
    
    photo_filename = f"{student_id}.jpg"
    photo_path = PHOTOS_DIR / photo_filename
    import cv2
    cv2.imwrite(str(photo_path), image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    
    # Update student record
    relative_photo_path = f"photos/{photo_filename}"
    embedding_bytes = embedding.astype(np.float32).tobytes()
    
    await db.execute(
        text("""
            UPDATE students SET
                photo_path = :photo_path,
                embedding = :embedding,
                embedding_updated_at = NOW()
            WHERE id = :id
        """),
        {
            "photo_path": relative_photo_path,
            "embedding": embedding_bytes,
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
    search: Optional[str] = None,
    has_embedding: Optional[bool] = None,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
    limit: int = 200,
    offset: int = 0,
):
    """List students in a specific section."""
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
        conditions.append("embedding IS NOT NULL")
    elif has_embedding is False:
        conditions.append("embedding IS NULL")
    if search:
        conditions.append("(name ILIKE :q OR id ILIKE :q)")
        params["q"] = f"%{search}%"
    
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
    
    students = [dict(r) for r in result.mappings().all()]
    
    # Add section FAISS count
    from ..section_faiss import get_section_student_count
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
        text("""
            SELECT id, name, department, year, section 
            FROM students 
            WHERE id = :id AND is_active = TRUE
        """),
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
        "student_section": f"{actual_dept}-{actual_year}-{actual_section}" if actual_year else f"{actual_dept}-{actual_section}",
        "matches_section": is_member,
        "match_details": {
            "department": dept_match,
            "year": year_match,
            "section": section_match,
        },
    }
