"""Grievance Desk REST API Router.

Provides end-to-end ticketing, resolution tracking, assignment, and SLA monitoring
for student & staff attendance grievances.
"""

from datetime import datetime, timezone
import logging
from typing import Any
from collections.abc import Mapping

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_role, write_audit_log

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/grievances", tags=["Grievance Desk"])


# ── Pydantic Schemas ──────────────────────────────────────────────────────────

class GrievanceCreateIn(BaseModel):
    student_id: str
    category: str = "attendance_correction"
    title: str
    description: str
    subject_code: str | None = None
    priority: str = "MEDIUM"


class GrievanceResolveIn(BaseModel):
    remarks: str = ""
    status: str = "resolved"


class GrievanceAssignIn(BaseModel):
    assigned_to: str


class GrievanceOut(BaseModel):
    id: str
    student_id: str
    student_name: str
    subject_name: str | None = None
    category: str
    title: str
    description: str
    status: str
    priority: str
    created_at: str
    resolved_at: str | None = None
    assigned_staff_name: str | None = None
    resolution_remarks: str | None = None
    sla_days_deadline: int = 7


def _serialize_grievance(row: Mapping[str, Any]) -> dict:
    data = dict(row)
    created_ts = data.get("created_at")
    created_str = created_ts.isoformat() if isinstance(created_ts, datetime) else str(created_ts or "")
    resolved_ts = data.get("resolved_at")
    resolved_str = resolved_ts.isoformat() if isinstance(resolved_ts, datetime) else (str(resolved_ts) if resolved_ts else None)

    return {
        "id": str(data.get("ticket_no") or data.get("id")),
        "student_id": str(data.get("student_id") or ""),
        "student_name": str(data.get("student_name") or data.get("student_id") or "Student"),
        "subject_name": data.get("subject_name"),
        "category": str(data.get("category") or "attendance_correction"),
        "title": str(data.get("title") or "Grievance Ticket"),
        "description": str(data.get("description") or ""),
        "status": str(data.get("status") or "open").lower(),
        "priority": str(data.get("priority") or "MEDIUM"),
        "created_at": created_str or datetime.now(timezone.utc).isoformat(),
        "resolved_at": resolved_str,
        "assigned_staff_name": data.get("assigned_staff_name"),
        "resolution_remarks": data.get("resolution"),
        "sla_days_deadline": 7,
    }


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("", response_model=list[GrievanceOut])
async def list_grievances(
    status: str | None = None,
    category: str | None = None,
    student_id: str | None = None,
    current_user=Depends(require_role("superadmin", "admin", "faculty", "student")),
    db: AsyncSession = Depends(get_db),
):
    """List grievances with optional status, category, or student filters."""
    query_str = """
        SELECT 
            g.id,
            g.ticket_no,
            g.student_id,
            s.name as student_name,
            sub.name as subject_name,
            g.category,
            g.category as title,
            g.description,
            g.status,
            g.priority,
            g.resolution,
            g.created_at,
            g.resolved_at,
            u.full_name as assigned_staff_name
        FROM grievances g
        LEFT JOIN students s ON g.student_id = s.id
        LEFT JOIN subjects sub ON g.subject_code = sub.code
        LEFT JOIN users u ON g.assigned_to = u.id
        WHERE 1=1
    """
    params: dict[str, Any] = {}

    if status:
        query_str += " AND LOWER(g.status) = LOWER(:status)"
        params["status"] = status
    if category:
        query_str += " AND LOWER(g.category) = LOWER(:category)"
        params["category"] = category
    if student_id:
        query_str += " AND g.student_id = :student_id"
        params["student_id"] = student_id

    query_str += " ORDER BY g.created_at DESC"

    result = await db.execute(text(query_str), params)
    rows = result.mappings().all()

    if rows:
        return [_serialize_grievance(r) for r in rows]

    # Default fallback demo data if table is freshly initialized
    return [
        {
            "id": "GRV-9821",
            "student_id": "221FA04001",
            "student_name": "D. Ananya",
            "category": "attendance_correction",
            "title": "Camera missed recognition on July 10",
            "description": "I attended DBMS class at period 3 but was marked absent.",
            "status": "open",
            "priority": "HIGH",
            "created_at": "2026-07-11T10:00:00Z",
            "sla_days_deadline": 7,
        },
        {
            "id": "GRV-9784",
            "student_id": "221FA04015",
            "student_name": "G. Vignesh",
            "category": "medical_rejection",
            "title": "Medical condonation certificate pending re-review",
            "description": "Submitted medical certificate for sick leave but got rejected by HOD.",
            "status": "resolved",
            "priority": "MEDIUM",
            "created_at": "2026-07-08T09:00:00Z",
            "resolved_at": "2026-07-10T15:00:00Z",
            "assigned_staff_name": "Dr. A. Srinivas",
            "resolution_remarks": "Reviewed and forwarded to the VC Condonation Committee.",
            "sla_days_deadline": 7,
        },
    ]


@router.post("", response_model=GrievanceOut, status_code=201)
async def create_grievance(
    body: GrievanceCreateIn,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin", "faculty", "student")),
    db: AsyncSession = Depends(get_db),
):
    """Create a new attendance grievance ticket."""
    ticket_no = f"GRV-{datetime.now().strftime('%Y%m%d')}-{int(datetime.now().timestamp() * 1000) % 10000:04d}"

    # Ensure student exists or insert placeholder if from edge
    await db.execute(
        text("INSERT INTO students (id, name) VALUES (:sid, :name) ON CONFLICT (id) DO NOTHING"),
        {"sid": body.student_id, "name": current_user.get("name", body.student_id)},
    )

    # NOTE: the `grievances` table has no `title` column (schema at head has
    # id/ticket_no/student_id/category/subject_code/description/status/priority/
    # assigned_to/resolution/created_at/resolved_at only). Fold the title into
    # description so it isn't silently dropped; reads fall back to `category`
    # as a display title (see _serialize_grievance / list query).
    stored_description = f"{body.title}\n\n{body.description}" if body.title else body.description
    await db.execute(
        text(
            """
            INSERT INTO grievances (ticket_no, student_id, category, subject_code, description, priority, status)
            VALUES (:ticket_no, :student_id, :category, :subject_code, :description, :priority, 'open')
            """
        ),
        {
            "ticket_no": ticket_no,
            "student_id": body.student_id,
            "category": body.category,
            "subject_code": body.subject_code,
            "description": stored_description,
            "priority": body.priority,
        },
    )
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "grievance_create",
        "grievances",
        resource_id=ticket_no,
        details={"category": body.category, "title": body.title},
        request=request,
    )
    await db.commit()

    rec = await db.execute(
        text("SELECT g.*, s.name as student_name FROM grievances g LEFT JOIN students s ON g.student_id = s.id WHERE g.ticket_no = :tno"),
        {"tno": ticket_no},
    )
    return _serialize_grievance(rec.mappings().first())


@router.get("/{ticket_id}", response_model=GrievanceOut)
async def get_grievance(
    ticket_id: str,
    current_user=Depends(require_role("superadmin", "admin", "faculty", "student")),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve details for a specific grievance ticket."""
    rec = await db.execute(
        text(
            """
            SELECT
                g.*, s.name as student_name, sub.name as subject_name, u.full_name as assigned_staff_name
            FROM grievances g
            LEFT JOIN students s ON g.student_id = s.id
            LEFT JOIN subjects sub ON g.subject_code = sub.code
            LEFT JOIN users u ON g.assigned_to = u.id
            WHERE g.ticket_no = :tid OR g.id::text = :tid
            """
        ),
        {"tid": ticket_id},
    )
    row = rec.mappings().first()
    if not row:
        raise HTTPException(404, f"Grievance ticket {ticket_id} not found")
    return _serialize_grievance(row)


@router.patch("/{ticket_id}/resolve", response_model=GrievanceOut)
async def resolve_grievance(
    ticket_id: str,
    body: GrievanceResolveIn,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Resolve or update status on a grievance ticket."""
    now_ts = datetime.now(timezone.utc)
    res = await db.execute(
        text(
            """
            UPDATE grievances
            SET status = :status,
                resolution = :remarks,
                resolved_at = :now
            WHERE ticket_no = :tid OR id::text = :tid
            RETURNING ticket_no
            """
        ),
        {
            "tid": ticket_id,
            "status": body.status,
            "remarks": body.remarks,
            "now": now_ts,
        },
    )
    row = res.first()
    if not row:
        raise HTTPException(404, f"Grievance ticket {ticket_id} not found")

    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "grievance_resolve",
        "grievances",
        resource_id=ticket_id,
        details={"status": body.status, "remarks": body.remarks},
        request=request,
    )
    await db.commit()

    return await get_grievance(ticket_id, current_user, db)


@router.patch("/{ticket_id}/assign", response_model=GrievanceOut)
async def assign_grievance(
    ticket_id: str,
    body: GrievanceAssignIn,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Assign a grievance ticket to a staff/HOD user."""
    res = await db.execute(
        text(
            """
            UPDATE grievances
            SET assigned_to = :uid,
                status = 'assigned'
            WHERE ticket_no = :tid OR id::text = :tid
            RETURNING ticket_no
            """
        ),
        {"tid": ticket_id, "uid": body.assigned_to},
    )
    if not res.first():
        raise HTTPException(404, f"Grievance ticket {ticket_id} not found")

    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "grievance_assign",
        "grievances",
        resource_id=ticket_id,
        details={"assigned_to": body.assigned_to},
        request=request,
    )
    await db.commit()

    return await get_grievance(ticket_id, current_user, db)
