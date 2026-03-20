from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import require_role
from ..schemas import AttendanceEventOut, DashboardStats
from ..enrollment_sections.database import get_db

router = APIRouter(tags=["Dashboard"])


@router.get("/api/v1/dashboard/stats", response_model=DashboardStats)
async def dashboard_stats(
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
    db: AsyncSession = Depends(get_db),
):
    today_start = datetime.combine(date.today(), time.min)
    tomorrow = datetime.combine(date.today() + timedelta(days=1), time.min)

    r1 = await db.execute(
        text(
            """
            SELECT COUNT(DISTINCT student_id) FROM attendance_events
            WHERE created_at >= :t0 AND created_at < :t1
            """
        ),
        {"t0": today_start, "t1": tomorrow},
    )
    present_today = r1.scalar() or 0

    r2 = await db.execute(
        text(
            """
            SELECT COUNT(*) FROM attendance_events
            WHERE created_at >= :t0 AND created_at < :t1
            """
        ),
        {"t0": today_start, "t1": tomorrow},
    )
    total_events = r2.scalar() or 0

    r3 = await db.execute(
        text(
            """
            SELECT COUNT(*) FROM sessions
            WHERE started_at >= :t0 AND started_at < :t1
            """
        ),
        {"t0": today_start, "t1": tomorrow},
    )
    sessions_today = r3.scalar() or 0

    r4 = await db.execute(
        text("SELECT COUNT(*) FROM edge_nodes WHERE last_seen >= NOW() - INTERVAL '5 minutes'")
    )
    active_devices = r4.scalar() or 0

    r5 = await db.execute(
        text(
            """
            SELECT ae.id, ae.device_id, ae.room_id, ae.student_id,
                   COALESCE(s.name, ae.student_id) AS student_name,
                   ae.session_id, ae.confidence, ae.camera_id, ae.created_at
            FROM attendance_events ae
            LEFT JOIN students s ON ae.student_id = s.id
            ORDER BY ae.created_at DESC
            LIMIT 10
            """
        )
    )
    recent = [AttendanceEventOut(**dict(r)) for r in r5.mappings().all()]

    return DashboardStats(
        present_today=present_today,
        total_events_today=total_events,
        sessions_today=sessions_today,
        active_devices=active_devices,
        recent_events=recent,
    )
