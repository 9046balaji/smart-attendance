import uuid

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limiter import limiter
from app.core.security import require_role
from app.models.schemas_phase2 import (
    DashboardStatsOut,
    EnrollmentNotificationOut,
    EnrollmentRequestOut,
    EnrollmentRequestPayload,
    PaginatedStudentListItemResponse,
)
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["Enrollment Requests"])


@router.get("/api/v1/enrollment-requests", response_model=PaginatedStudentListItemResponse)
async def get_enrollment_requests(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status: str | None = None,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role("admin", "superadmin")),
):
    offset = (page - 1) * per_page
    
    where_clause = "WHERE 1=1"
    params = {"limit": per_page, "offset": offset}
    
    if status:
        where_clause += " AND status = :status"
        params["status"] = status
        
    count_query = text(f"SELECT COUNT(*) FROM enrollment_requests {where_clause}")
    total = await db.scalar(count_query, params)
    
    query = text(f"""
        SELECT id, roll_number, name, branch, year, section, status, submitted_at
        FROM enrollment_requests
        {where_clause}
        ORDER BY created_at DESC
        LIMIT :limit OFFSET :offset
    """)
    result = await db.execute(query, params)
    
    items = []
    for row in result:
        items.append({
            "id": row.id,
            "roll_number": row.roll_number,
            "name": row.name,
            "branch": row.branch,
            "year": row.year,
            "section": row.section,
            "status": row.status,
            "submitted_at": row.submitted_at
        })
        
    total_pages = (total + per_page - 1) // per_page
    
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": per_page,
        "total_pages": total_pages
    }


@router.post("/api/v1/enrollment-requests", response_model=EnrollmentRequestOut, status_code=201)
@limiter.limit(settings.RATE_LIMIT_LOGIN)
async def submit_enrollment_request(
    request: Request,
    payload: EnrollmentRequestPayload,
    db: AsyncSession = Depends(get_db)
):
    """Public self-service intake form for prospective students.

    Intentionally unauthenticated — applicants have no account yet — so it is
    rate limited to prevent bulk submission.
    """
    req_id = str(uuid.uuid4())
    query = text("""
        INSERT INTO enrollment_requests (
            id, roll_number, name, branch, year, section, mobile_number, date_of_birth, status
        )
        VALUES (
            :id, :roll_number, :name, :branch, :year, :section, :mobile_number, :date_of_birth, 'pending'
        )
        RETURNING *
    """)
    result = await db.execute(query, {
        "id": req_id,
        "roll_number": payload.rollNumber,
        "name": payload.name,
        "branch": payload.branch,
        "year": payload.year,
        "section": payload.section,
        "mobile_number": payload.mobileNumber,
        "date_of_birth": payload.dateOfBirth,
    })
    await db.commit()
    row = result.fetchone()
    
    return dict(row._mapping)


@router.get("/api/v1/enrollment-requests/{id}", response_model=EnrollmentRequestOut)
async def get_enrollment_request(
    id: str,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role("admin", "superadmin")),
):
    """Read one enrolment request. Staff only: the row carries applicant PII
    (mobile number and date of birth)."""
    query = text("SELECT * FROM enrollment_requests WHERE id = :id")
    result = await db.execute(query, {"id": id})
    row = result.fetchone()
    if not row:
        raise HTTPException(404, "Enrollment request not found")
        
    notifs_query = text("SELECT * FROM enrollment_notifications WHERE request_id = :id ORDER BY timestamp DESC")
    notifs_result = await db.execute(notifs_query, {"id": id})
    
    out = dict(row._mapping)
    out["notifications"] = [dict(n._mapping) for n in notifs_result]
    return out


@router.put("/api/v1/enrollment-requests/{id}", response_model=EnrollmentRequestOut)
async def update_enrollment_request(
    id: str,
    payload: EnrollmentRequestPayload,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role("admin", "superadmin")),
):
    query = text("""
        UPDATE enrollment_requests
        SET roll_number = :roll, name = :name, branch = :branch, year = :year,
            section = :section, mobile_number = :mob, date_of_birth = :dob, updated_at = now()
        WHERE id = :id
        RETURNING *
    """)
    result = await db.execute(query, {
        "roll": payload.rollNumber, "name": payload.name, "branch": payload.branch,
        "year": payload.year, "section": payload.section, "mob": payload.mobileNumber,
        "dob": payload.dateOfBirth, "id": id
    })
    await db.commit()
    row = result.fetchone()
    if not row:
        raise HTTPException(404, "Enrollment request not found")
        
    return dict(row._mapping)


@router.put("/api/v1/enrollment-requests/{id}/approve")
async def approve_enrollment_request(
    id: str,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role("admin", "superadmin")),
):
    query = text("""
        UPDATE enrollment_requests
        SET status = 'approved', reviewed_at = now(), updated_at = now()
        WHERE id = :id
        RETURNING *
    """)
    result = await db.execute(query, {"id": id})
    row = result.fetchone()
    if not row:
        raise HTTPException(404, "Enrollment request not found")
    
    notif_id = str(uuid.uuid4())
    await db.execute(text("""
        INSERT INTO enrollment_notifications (id, request_id, message)
        VALUES (:notif_id, :req_id, 'Your enrollment request has been approved.')
    """), {"notif_id": notif_id, "req_id": id})
    
    await db.commit()
    return {"message": "Approved"}


@router.put("/api/v1/enrollment-requests/{id}/reject")
async def reject_enrollment_request(
    id: str,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role("admin", "superadmin")),
):
    query = text("""
        UPDATE enrollment_requests
        SET status = 'rejected', reviewed_at = now(), updated_at = now()
        WHERE id = :id
        RETURNING *
    """)
    result = await db.execute(query, {"id": id})
    row = result.fetchone()
    if not row:
        raise HTTPException(404, "Enrollment request not found")
        
    notif_id = str(uuid.uuid4())
    await db.execute(text("""
        INSERT INTO enrollment_notifications (id, request_id, message)
        VALUES (:notif_id, :req_id, 'Your enrollment request has been rejected.')
    """), {"notif_id": notif_id, "req_id": id})
    
    await db.commit()
    return {"message": "Rejected"}


@router.put("/api/v1/enrollment-requests/{id}/request-revision")
async def request_revision_enrollment_request(
    id: str,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role("admin", "superadmin")),
):
    query = text("""
        UPDATE enrollment_requests
        SET status = 'revision_requested', reviewed_at = now(), updated_at = now()
        WHERE id = :id
        RETURNING *
    """)
    result = await db.execute(query, {"id": id})
    row = result.fetchone()
    if not row:
        raise HTTPException(404, "Enrollment request not found")
        
    notif_id = str(uuid.uuid4())
    await db.execute(text("""
        INSERT INTO enrollment_notifications (id, request_id, message)
        VALUES (:notif_id, :req_id, 'Revisions are requested for your enrollment.')
    """), {"notif_id": notif_id, "req_id": id})
    
    await db.commit()
    return {"message": "Revision requested"}


@router.get("/api/v1/enrollment-requests/{id}/notifications", response_model=list[EnrollmentNotificationOut])
async def get_enrollment_notifications(
    id: str,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role("admin", "superadmin")),
):
    query = text("SELECT * FROM enrollment_notifications WHERE request_id = :id ORDER BY timestamp DESC")
    result = await db.execute(query, {"id": id})
    return [dict(row._mapping) for row in result]


@router.post("/api/v1/enrollment-requests/{id}/notifications/read")
async def mark_notifications_read(
    id: str,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role("admin", "superadmin")),
):
    query = text("UPDATE enrollment_notifications SET is_read = true WHERE request_id = :id")
    await db.execute(query, {"id": id})
    await db.commit()
    return {"success": True}


@router.get("/api/v1/students/stats", response_model=DashboardStatsOut)
async def get_student_enrollment_stats(
    db: AsyncSession = Depends(get_db),
    # Counts only — total / active / inactive / enrolled. No PII, no rows.
    # Faculty and viewer both render these on Overview, so gating them to admin
    # left those tiles showing "—" with no explanation.
    current_user=Depends(require_role("admin", "superadmin", "faculty", "viewer")),
):
    total = await db.scalar(text("SELECT COUNT(*) FROM students")) or 0
    active = await db.scalar(text("SELECT COUNT(*) FROM students WHERE is_active = true")) or 0
    inactive = total - active
    
    # Branch stats
    branch_rows = await db.execute(text("""
        SELECT department as branch, COUNT(*) as count 
        FROM students GROUP BY department
    """))
    branches = [{"branch": r.branch or "Unknown", "count": r.count} for r in branch_rows]
    
    # Year stats
    year_rows = await db.execute(text("""
        SELECT year::text, COUNT(*) as count 
        FROM students GROUP BY year
    """))
    years = [{"year": str(r.year) if r.year else "Unknown", "count": r.count} for r in year_rows]
    
    # Recent requests
    recent = await db.execute(text("""
        SELECT id, roll_number, name, branch, year, section, status, submitted_at
        FROM enrollment_requests
        ORDER BY created_at DESC LIMIT 5
    """))
    recent_enrollments = []
    for r in recent:
        recent_enrollments.append({
            "id": r.id, "roll_number": r.roll_number, "name": r.name, "branch": r.branch,
            "year": r.year, "section": r.section, "status": r.status, "submitted_at": r.submitted_at
        })
        
    return {
        "total_students": total,
        "active_students": active,
        "inactive_students": inactive,
        "branches": branches,
        "years": years,
        "recent_enrollments": recent_enrollments
    }


@router.post("/api/v1/students/reactivate/{id}")
async def reactivate_student(
    id: str,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role("admin", "superadmin")),
):
    query = text("UPDATE students SET is_active = true WHERE id = :id RETURNING id")
    result = await db.execute(query, {"id": id})
    await db.commit()
    if not result.fetchone():
        raise HTTPException(404, "Student not found")
    return {"message": "Reactivated"}
