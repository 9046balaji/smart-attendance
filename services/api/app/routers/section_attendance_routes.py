"""
Section-scoped Attendance Routes

Handles attendance marking with section validation to ensure
attendance is only marked for students in the current section.
"""

from datetime import date as date_type, datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import require_role, write_audit_log
from ..database import get_db
from ..section_faiss import search_in_section

router = APIRouter(tags=["Section Attendance"])

# ── Request models ────────────────────────────────────────────────────────────

class SectionMarkRequest(BaseModel):
    """Payload for manually marking a student present in a section."""
    student_id: str
    session_id: Optional[str] = None   # UUID string; will look up active session if omitted
    confidence: Optional[float] = None


class RecognizeRequest(BaseModel):
    """Payload for face-recognition-based attendance in a section."""
    image: str                          # base64-encoded JPEG/PNG (may include data-URL prefix)
    session_id: Optional[str] = None   # UUID string; will look up active session if omitted
    section_id: Optional[str] = None   # optional echo of path param


# ── Helper ────────────────────────────────────────────────────────────────────

def _parse_section(section_id: str):
    """Return (department, year_or_None, section) from 'DEPT-YEAR-SEC' or 'DEPT-SEC'."""
    parts = section_id.split("-")
    if len(parts) >= 3:
        dept = parts[0]
        year = int(parts[1]) if parts[1].isdigit() else None
        sec = "-".join(parts[2:])
    else:
        dept = parts[0]
        year = None
        sec = parts[1] if len(parts) > 1 else None
    return dept, year, sec


async def _resolve_session(db, section_id: str, provided_session_id: Optional[str]) -> Optional[str]:
    """
    Return a valid sessions.id UUID string:
    - If provided_session_id is given, validate it exists and is open, then return it.
    - Otherwise, look up the most-recently-started open session whose timetable slot
      matches this section_id.  Returns None if none found.
    """
    if provided_session_id:
        row = await db.execute(
            text("SELECT id FROM sessions WHERE id = :sid AND ended_at IS NULL"),
            {"sid": provided_session_id},
        )
        if not row.mappings().first():
            raise HTTPException(
                status_code=404,
                detail=f"Session '{provided_session_id}' not found or already ended.",
            )
        return provided_session_id

    dept, year, sec = _parse_section(section_id)
    # sessions table stores department/year/section directly; avoid the join
    # and cast year to avoid asyncpg parameter-type ambiguity on NULL checks
    result = await db.execute(
        text("""
            SELECT s.id
            FROM sessions s
            WHERE s.department = :dept
              AND (CAST(:year AS INTEGER) IS NULL OR s.year = CAST(:year AS INTEGER))
              AND s.section = :sec
              AND s.ended_at IS NULL
            ORDER BY s.started_at DESC
            LIMIT 1
        """),
        {"dept": dept, "year": year, "sec": sec},
    )
    row = result.mappings().first()
    return str(row["id"]) if row else None


@router.post("/api/v1/sections/{section_id}/attendance/mark")
async def mark_section_attendance(
    section_id: str,
    body: SectionMarkRequest,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """
    Mark attendance for a student in a specific section.

    Validates that the student belongs to the section before marking.
    If session_id is omitted the currently-open session for the section is used.
    """
    department, year, section = _parse_section(section_id)

    # Resolve session
    session_id = await _resolve_session(db, section_id, body.session_id)
    if not session_id:
        raise HTTPException(
            status_code=404,
            detail="No active session found for this section. Start a session first.",
        )

    # Verify student belongs to section
    result = await db.execute(
        text("""
            SELECT id, name, department, year, section
            FROM students
            WHERE id = :id AND is_active = TRUE
        """),
        {"id": body.student_id},
    )
    student_row = result.mappings().first()

    if not student_row:
        raise HTTPException(status_code=404, detail=f"Student '{body.student_id}' not found")

    # Validate section membership
    dept_match = department == student_row["department"]
    year_match = year is None or year == student_row["year"]
    section_match = section == student_row["section"]

    if not (dept_match and year_match and section_match):
        raise HTTPException(
            status_code=403,
            detail=(
                f"Student {body.student_id} belongs to section "
                f"{student_row['department']}-{student_row['year']}-{student_row['section']}, "
                f"not {section_id}"
            ),
        )

    # Upsert attendance record
    await db.execute(
        text("""
            INSERT INTO attendance_records (
                student_id, session_id, status,
                marked_via, face_confidence, marked_at
            )
            VALUES (
                :student_id, :session_id::uuid, 'present',
                'manual', :confidence, NOW()
            )
            ON CONFLICT (student_id, session_id) DO UPDATE SET
                status = 'present',
                marked_via = 'manual',
                face_confidence = GREATEST(
                    COALESCE(attendance_records.face_confidence, 0),
                    COALESCE(EXCLUDED.face_confidence, 0)
                ),
                marked_at = NOW()
        """),
        {
            "student_id": body.student_id,
            "session_id": session_id,
            "confidence": body.confidence,
        },
    )
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "section_attendance_mark",
        "attendance",
        resource_id=body.student_id,
        details={"section_id": section_id, "session_id": session_id},
        request=None,
    )

    return {
        "status": "marked",
        "student_id": body.student_id,
        "student_name": student_row["name"],
        "section_id": section_id,
        "session_id": session_id,
        "confidence": body.confidence,
    }


@router.post("/api/v1/sections/{section_id}/attendance/verify")
async def verify_section_attendance(
    section_id: str,
    student_id: str,
    session_id: str,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """
    Verify if a student has attendance in a section for a session.
    
    Returns attendance status and section membership info.
    """
    # Verify student belongs to section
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

    expected_dept, expected_year, expected_sec = _parse_section(section_id)

    actual_dept = student_row["department"]
    actual_year = student_row["year"]
    actual_section = student_row["section"]

    is_member = (
        expected_dept == actual_dept
        and (expected_year is None or expected_year == actual_year)
        and expected_sec == actual_section
    )
    
    # Check attendance
    attendance_result = await db.execute(
        text("""
            SELECT id, status, face_confidence, marked_at, marked_via
            FROM attendance_records
            WHERE student_id = :student_id AND session_id = :session_id::uuid
        """),
        {"student_id": student_id, "session_id": session_id},
    )
    attendance_row = attendance_result.mappings().first()

    return {
        "valid": is_member,
        "student_id": student_id,
        "student_name": student_row["name"],
        "section_id": section_id,
        "student_section": f"{actual_dept}-{actual_year}-{actual_section}" if actual_year else f"{actual_dept}-{actual_section}",
        "matches_section": is_member,
        "has_attendance": attendance_row is not None,
        "attendance_status": attendance_row["status"] if attendance_row else None,
        "attendance_confidence": attendance_row["face_confidence"] if attendance_row else None,
        "marked_via": attendance_row["marked_via"] if attendance_row else None,
    }


@router.post("/api/v1/sections/{section_id}/attendance/recognize")
async def recognize_section_attendance(
    section_id: str,
    body: RecognizeRequest,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """
    Recognize a student's face from an image and mark attendance in the section.

    Flow:
    1. Decode base64 image
    2. Detect face & extract 512-D embedding via MobileFaceNet
    3. Search section-specific FAISS index (students enrolled in *this* section only)
    4. If top match confidence >= threshold AND student is a member of the section → mark present
    5. If student belongs to a different section → return 403 (not marked)
    """
    import cv2
    import numpy as np
    from base64 import b64decode
    from ..face_align import align_face
    from ..enrollment_sections.enrollment import _get_models

    # Minimum cosine-similarity threshold (IndexFlatIP returns inner product on L2-normed vecs)
    MIN_CONFIDENCE = 0.35

    # ── Decode image ──────────────────────────────────────────────────────────
    image_b64 = body.image
    if image_b64.startswith("data:image"):
        image_b64 = image_b64.split(",", 1)[1]

    try:
        image_bytes = b64decode(image_b64)
        nparr = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    except Exception:
        raise HTTPException(status_code=422, detail="Could not decode image data.")

    if image is None:
        raise HTTPException(status_code=422, detail="Could not decode image data.")

    # ── Detect & embed ────────────────────────────────────────────────────────
    detector, recognizer = _get_models()
    faces = detector.detect(image, conf_threshold=0.4, nms_threshold=0.4)

    if len(faces) == 0:
        raise HTTPException(status_code=422, detail="No face detected in the photo.")
    if len(faces) > 1:
        raise HTTPException(
            status_code=422,
            detail=f"Multiple faces detected ({len(faces)}). Please capture one face at a time.",
        )

    best_face = faces[0]
    aligned = align_face(image, best_face)
    embedding = recognizer.get_embedding(aligned)

    # ── Section-scoped FAISS search ───────────────────────────────────────────
    results = search_in_section(section_id, embedding, top_k=1)

    if not results:
        return {
            "status": "not_recognized",
            "section_id": section_id,
            "message": "No matching student found in this section's enrollment index.",
        }

    top_match = results[0]
    matched_student_id = top_match["student_id"]
    confidence = float(top_match["distance"])

    if confidence < MIN_CONFIDENCE:
        return {
            "status": "low_confidence",
            "section_id": section_id,
            "confidence": confidence,
            "message": f"Recognition confidence too low ({confidence:.2f}). Please try again.",
        }

    # ── Verify DB section membership ──────────────────────────────────────────
    result = await db.execute(
        text("""
            SELECT id, name, department, year, section
            FROM students
            WHERE id = :id AND is_active = TRUE
        """),
        {"id": matched_student_id},
    )
    student_row = result.mappings().first()

    if not student_row:
        raise HTTPException(status_code=404, detail=f"Student '{matched_student_id}' not found.")

    expected_dept, expected_year, expected_sec = _parse_section(section_id)
    actual_dept = student_row["department"]
    actual_year = student_row["year"]
    actual_sec = student_row["section"]

    dept_match = expected_dept == actual_dept
    year_match = expected_year is None or expected_year == actual_year
    sec_match = expected_sec == actual_sec
    is_member = dept_match and year_match and sec_match

    # ── Section gate: recognised but wrong section → reject ──────────────────
    if not is_member:
        return {
            "status": "wrong_section",
            "student_id": matched_student_id,
            "student_name": student_row["name"],
            "student_section": f"{actual_dept}-{actual_year}-{actual_sec}",
            "requested_section": section_id,
            "confidence": confidence,
            "matches_section": False,
            "message": (
                f"Student {matched_student_id} is enrolled in "
                f"{actual_dept}-{actual_year}-{actual_sec}, not {section_id}. "
                "Attendance not marked."
            ),
        }

    # ── Resolve session ───────────────────────────────────────────────────────
    session_id = await _resolve_session(db, section_id, body.session_id)
    if not session_id:
        raise HTTPException(
            status_code=404,
            detail="No active session found for this section. Please start a session first.",
        )

    # ── Upsert attendance record ──────────────────────────────────────────────
    await db.execute(
        text("""
            INSERT INTO attendance_records (
                student_id, session_id, status,
                marked_via, face_confidence, marked_at
            )
            VALUES (
                :student_id, :session_id::uuid, 'present',
                'face_recognition', :confidence, NOW()
            )
            ON CONFLICT (student_id, session_id) DO UPDATE SET
                status = 'present',
                marked_via = 'face_recognition',
                face_confidence = GREATEST(
                    COALESCE(attendance_records.face_confidence, 0),
                    COALESCE(EXCLUDED.face_confidence, 0)
                ),
                marked_at = NOW()
        """),
        {
            "student_id": matched_student_id,
            "session_id": session_id,
            "confidence": confidence,
        },
    )
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "section_attendance_recognize",
        "attendance",
        resource_id=matched_student_id,
        details={
            "section_id": section_id,
            "session_id": session_id,
            "confidence": confidence,
        },
        request=None,
    )

    return {
        "status": "marked",
        "student_id": matched_student_id,
        "student_name": student_row["name"],
        "student_section": f"{actual_dept}-{actual_year}-{actual_sec}",
        "section_id": section_id,
        "session_id": session_id,
        "confidence": confidence,
        "matches_section": True,
        "message": "Attendance marked via face recognition.",
    }


@router.get("/api/v1/sections/{section_id}/attendance/today")
async def get_section_attendance_today(
    section_id: str,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """Get today's attendance for a section."""
    from datetime import date

    department, year, section = _parse_section(section_id)
    today = date.today()

    result = await db.execute(
        text("""
            SELECT ar.student_id, s.name AS student_name, ar.status,
                   ar.face_confidence, ar.marked_at, ar.marked_via,
                   s.department, s.year, s.section
            FROM attendance_records ar
            JOIN students s ON s.id = ar.student_id
            JOIN sessions sess ON sess.id = ar.session_id
            WHERE s.department = :dept
              AND (CAST(:year AS INTEGER) IS NULL OR s.year = CAST(:year AS INTEGER))
              AND s.section = :section
              AND sess.started_at::date = :today
            ORDER BY s.name
        """),
        {"dept": department, "year": year, "section": section, "today": today},
    )

    rows = result.mappings().all()

    return {
        "section_id": section_id,
        "date": str(today),
        "attendance": [
            {
                "student_id": r["student_id"],
                "student_name": r["student_name"],
                "status": r["status"],
                "face_confidence": r["face_confidence"],
                "marked_at": r["marked_at"].isoformat() if r["marked_at"] else None,
                "marked_via": r["marked_via"],
            }
            for r in rows
        ],
        "total_present": len([r for r in rows if r["status"] == "present"]),
        "total_students": len(rows),
    }


@router.get("/api/v1/sections/{section_id}/sessions/active")
async def get_active_session_for_section(
    section_id: str,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """
    Return the currently-open session for a section, or null if none.

    Useful for the frontend to auto-fill the session_id without requiring
    the staff member to copy-paste a UUID from the Sessions page.
    """
    session_id = await _resolve_session(db, section_id, None)
    if not session_id:
        return {"session_id": None, "active": False}

    result = await db.execute(
        text("""
            SELECT
                sess.id,
                sess.started_at,
                sess.subject
            FROM sessions sess
            WHERE sess.id = :session_id::uuid
        """),
        {"session_id": session_id},
    )
    row = result.mappings().first()
    if not row:
        return {"session_id": session_id, "active": True}

    return {
        "session_id": session_id,
        "active": True,
        "started_at": row["started_at"].isoformat() if row["started_at"] else None,
        "subject": row["subject"],
        "section_id": section_id,
    }
