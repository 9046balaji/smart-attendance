from datetime import date, datetime, time, timedelta
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import require_role
from ..database import get_db
from ..schemas import AuditLogOut

router = APIRouter(tags=["Audit"])


@router.get("/api/v1/audit", response_model=list[AuditLogOut])
async def list_audit_logs(
    user_id: Optional[UUID] = None,
    action: Optional[str] = None,
    resource: Optional[str] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    limit: int = Query(default=100, le=1000),
    offset: int = 0,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Query audit log entries (superadmin only)."""
    conditions: list[str] = []
    params: dict = {"limit": limit, "offset": offset}

    if user_id:
        conditions.append("user_id = :user_id")
        params["user_id"] = user_id
    if action:
        conditions.append("action = :action")
        params["action"] = action
    if resource:
        conditions.append("resource = :resource")
        params["resource"] = resource
    if from_date:
        conditions.append("created_at >= :from_date")
        params["from_date"] = datetime.combine(from_date, time.min)
    if to_date:
        conditions.append("created_at < :to_date")
        params["to_date"] = datetime.combine(to_date + timedelta(days=1), time.min)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    result = await db.execute(
        text(
            f"""
            SELECT id, user_id, action, resource, resource_id,
                   details, ip_address::text AS ip_address, user_agent, created_at
            FROM audit_log
            {where}
            ORDER BY created_at DESC
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    )
    return [AuditLogOut(**dict(r)) for r in result.mappings().all()]
