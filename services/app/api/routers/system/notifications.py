from typing import Any

from app.core.database import get_db
from app.core.security import require_role
from app.models.schemas_phase2 import (
    NotificationLogOut,
    NotificationPaginatedResponse,
    NotificationSendRequest,
    SMSCreditsOut,
)
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/v1/notifications", tags=["Notifications"])

@router.get("", response_model=NotificationPaginatedResponse[NotificationLogOut])
async def list_notifications(
    start_date: str | None = None,
    end_date: str | None = None,
    student_id: str | None = None,
    search: str | None = None,
    channel: str | None = None,
    message_type: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_role("faculty", "hod", "principal", "admin")),
):
    offset = (page - 1) * page_size
    
    where_clauses = []
    params: dict[str, Any] = {"limit": page_size, "offset": offset}
    
    if start_date:
        where_clauses.append("sent_at >= :start_date")
        params["start_date"] = start_date
    if end_date:
        where_clauses.append("sent_at <= :end_date")
        params["end_date"] = end_date
    if student_id:
        where_clauses.append("student_id = :student_id")
        params["student_id"] = student_id
    if channel:
        where_clauses.append("notification_type = :channel")
        params["channel"] = channel
    if status:
        where_clauses.append("delivery_status = :status")
        params["status"] = status
    if message_type:
        where_clauses.append("trigger_event = :message_type")
        params["message_type"] = message_type
        
    where_str = ""
    if where_clauses:
        where_str = "WHERE " + " AND ".join(where_clauses)
        
    query_str = f"""
        SELECT id, student_id, guardian_id, notification_type, trigger_event,
               message_content, sent_at, delivery_status, provider_message_id, error_message
        FROM notification_log
        {where_str}
        ORDER BY sent_at DESC NULLS LAST
        LIMIT :limit OFFSET :offset
    """
    
    count_str = f"SELECT COUNT(*) FROM notification_log {where_str}"
    
    count_res = await db.execute(text(count_str), params)
    total_count = count_res.scalar() or 0
    
    res = await db.execute(text(query_str), params)
    rows = res.fetchall()
    
    logs = [NotificationLogOut.model_validate(row, from_attributes=True) for row in rows]
    total_pages = max(1, (total_count + page_size - 1) // page_size)
    
    return NotificationPaginatedResponse[NotificationLogOut](
        data=logs,
        total=total_count,
        page=page,
        page_size=page_size,
        total_pages=total_pages
    )


@router.post("/send")
async def send_notification(
    req: NotificationSendRequest,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_role("faculty", "hod", "principal", "admin")),
):
    student_ids = req.student_ids or []
    
    if not student_ids and req.department:
        # Resolve student IDs from department, year, section if provided
        where_clauses = []
        params = {}
        if req.department:
            where_clauses.append("department = :dept")
            params["dept"] = req.department
        if req.year:
            where_clauses.append("year_of_study = :year")
            params["year"] = req.year
        if req.section:
            where_clauses.append("section = :sec")
            params["sec"] = req.section
            
        where_str = " AND ".join(where_clauses)
        q = f"SELECT id FROM students WHERE {where_str}"
        res = await db.execute(text(q), params)
        student_ids = [r[0] for r in res.fetchall()]
        
    if not student_ids:
        raise HTTPException(status_code=400, detail="No students matched criteria to send notifications.")
        
    # Queue notifications in the log table
    insert_sql = """
        INSERT INTO notification_log 
            (student_id, notification_type, trigger_event, message_content, delivery_status)
        VALUES 
            (:student_id, :channel, :event, :message, 'pending')
    """
    
    # We ignore guardian_id here for simplicity or we could look it up.
    # The actual dispatch worker handles finding the contact info.
    for sid in student_ids:
        await db.execute(text(insert_sql), {
            "student_id": sid,
            "channel": req.channel if req.channel != "both" else "sms", # default to SMS if both
            "event": req.message_type,
            "message": req.message
        })
        
        if req.channel == "both":
            # queue the email as well
            await db.execute(text(insert_sql), {
                "student_id": sid,
                "channel": "email",
                "event": req.message_type,
                "message": req.message
            })
            
    await db.commit()
    
    return {"status": "success", "queued": len(student_ids) * (2 if req.channel == 'both' else 1)}


@router.get("/sms-credits", response_model=SMSCreditsOut)
async def get_sms_credits(
    user: dict = Depends(require_role("faculty", "hod", "principal", "admin"))
):
    # Mocking remaining SMS credits
    return SMSCreditsOut(credits=5000)
