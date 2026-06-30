from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    is_token_blacklisted,
    oauth2_scheme,
)
from app.core.database import get_db

router = APIRouter(tags=["Student Portal"])


# ── Browser Extension Stubs (Fatkun, etc.) ────────────────────────────────────


@router.post("/api/ext/activate", include_in_schema=False)
async def extension_stub_activate():
    """Stub to suppress 404 logs from browser extensions like Fatkun."""
    return {"status": "ok", "source": "SmartClass API Stub"}


@router.post("/api/ext/auth-token", include_in_schema=False)
async def extension_stub_auth_token():
    """Stub to suppress 404 logs from browser extensions like Fatkun."""
    return {"status": "ok", "token": "stub-token-for-extension"}


class StudentLoginIn(BaseModel):
    student_id: str
    dob: str  # YYYY-MM-DD


class StudentPasswordChangeIn(BaseModel):
    current_password: str  # Student DOB in YYYY-MM-DD
    new_password: str  # New DOB in YYYY-MM-DD


def _normalize_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="Date must be in YYYY-MM-DD format"
        ) from exc


async def get_current_student(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
):
    payload = decode_token(token)
    if payload.get("type") == "refresh":
        raise HTTPException(status_code=401, detail="Use access token")

    jti: str | None = payload.get("jti")
    if jti and await is_token_blacklisted(jti):
        raise HTTPException(status_code=401, detail="Token revoked")

    if payload.get("role") != "student":
        raise HTTPException(status_code=403, detail="Student access required")

    subject = str(payload.get("sub") or "")
    student_id = (
        subject.split("student:", 1)[1] if subject.startswith("student:") else subject
    )
    if not student_id:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    result = await db.execute(
        text(
            """
            SELECT id, name, department, year, section, dob, is_active
            FROM students
            WHERE id = :sid
            """
        ),
        {"sid": student_id},
    )
    student = result.mappings().first()
    if not student or not student["is_active"]:
        raise HTTPException(status_code=401, detail="Student not found or inactive")

    return student


@router.post("/api/v1/student/login")
async def student_login(body: StudentLoginIn, db: AsyncSession = Depends(get_db)):
    dob_iso = _normalize_date(body.dob)

    result = await db.execute(
        text(
            """
            SELECT id, name, department, is_active, dob
            FROM students
            WHERE id = :sid
              AND is_active = TRUE
            """
        ),
        {"sid": body.student_id.strip()},
    )
    student = result.mappings().first()

    if not student:
        raise HTTPException(status_code=401, detail="Invalid student ID or DOB")

    student_dob = student["dob"]
    if not student_dob or student_dob.isoformat() != dob_iso.isoformat():
        raise HTTPException(status_code=401, detail="Invalid student ID or DOB")

    token_data = {
        "sub": f"student:{student['id']}",
        "role": "student",
        "dept": student["department"],
    }
    access = create_access_token(token_data)
    refresh = create_refresh_token(token_data)

    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
    }


@router.get("/api/v1/student/me")
async def student_me(current_student=Depends(get_current_student)):
    return {
        "id": current_student["id"],
        "username": current_student["id"],
        "name": current_student["name"],
        "displayName": current_student["name"],
        "role": "student",
        "department": current_student["department"],
        "year": (
            int(current_student["year"] or 0)
            if current_student["year"] is not None
            else None
        ),
        "section": current_student["section"],
        "roll_number": current_student["id"],
        "is_active": bool(current_student["is_active"]),
    }


@router.get("/api/v1/student/attendance")
async def student_attendance(
    current_student=Depends(get_current_student), db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        text(
            """
            SELECT
                COALESCE(ts.subject_name, ts.subject_code, s.subject, 'General') AS subject_name,
                COUNT(*) FILTER (WHERE ar.status IN ('present', 'late', 'od_present')) AS attended,
                COUNT(*) AS total
            FROM attendance_records ar
            JOIN sessions s ON s.id = ar.session_id
            LEFT JOIN timetable_slots ts ON ts.id = s.timetable_slot_id
            WHERE ar.student_id = :sid
            GROUP BY COALESCE(ts.subject_name, ts.subject_code, s.subject, 'General')
            ORDER BY subject_name
            """
        ),
        {"sid": current_student["id"]},
    )

    rows = []
    for r in result.mappings().all():
        attended = int(r["attended"] or 0)
        total = int(r["total"] or 0)
        pct = round((attended * 100.0 / total), 2) if total > 0 else 0.0
        eligibility = (
            "eligible" if pct >= 75 else ("conditional" if pct >= 65 else "barred")
        )
        rows.append(
            {
                "subject_name": r["subject_name"],
                "attended": attended,
                "total": total,
                "percentage": pct,
                "eligibility": eligibility,
            }
        )

    return rows


@router.get("/api/v1/student/od-requests")
async def student_od_requests(
    current_student=Depends(get_current_student), db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        text(
            """
            SELECT id, event_name, status, COALESCE(applied_on, created_at) AS requested_at
            FROM od_requests
            WHERE student_id = :sid
            ORDER BY COALESCE(applied_on, created_at) DESC
            """
        ),
        {"sid": current_student["id"]},
    )

    return [
        {
            "id": str(r["id"]),
            "event_name": r["event_name"] or "OD Request",
            "status": (
                "approved"
                if r["status"] in ("hod_approved", "approved")
                else ("rejected" if r["status"] == "rejected" else "pending")
            ),
            "requested_at": r["requested_at"].isoformat() if r["requested_at"] else "",
        }
        for r in result.mappings().all()
    ]


@router.get("/api/v1/student/eligibility")
async def student_eligibility(
    current_student=Depends(get_current_student), db: AsyncSession = Depends(get_db)
):
    attendance_rows = await student_attendance(current_student=current_student, db=db)
    if not attendance_rows:
        return {"overall_percentage": 0.0, "overall_status": "barred", "subjects": []}

    overall = round(
        sum(float(r["percentage"]) for r in attendance_rows) / len(attendance_rows), 2
    )
    overall_status = (
        "eligible" if overall >= 75 else ("conditional" if overall >= 65 else "barred")
    )

    return {
        "overall_percentage": overall,
        "overall_status": overall_status,
        "subjects": attendance_rows,
    }


@router.get("/api/v1/student/attendance/report")
async def student_attendance_report(
    current_student=Depends(get_current_student), db: AsyncSession = Depends(get_db)
):
    return await student_attendance(current_student=current_student, db=db)


@router.post("/api/v1/student/change-password")
async def student_change_password(
    body: StudentPasswordChangeIn,
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    current_dob = _normalize_date(body.current_password)
    new_dob = _normalize_date(body.new_password)

    stored_dob = current_student["dob"]
    if not stored_dob or stored_dob.isoformat() != current_dob.isoformat():
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    await db.execute(
        text("UPDATE students SET dob = :new_dob WHERE id = :sid"),
        {"new_dob": new_dob, "sid": current_student["id"]},
    )
    await db.commit()

    return {"status": "password_changed"}
