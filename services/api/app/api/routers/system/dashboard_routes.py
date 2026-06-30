from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_role
from app.core.database import get_db
from app.models.schemas import AttendanceEventOut, DashboardStats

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
    events_today = r2.scalar() or 0

    r3 = await db.execute(
        text(
            """
            SELECT COUNT(*) FROM sessions
            WHERE started_at >= :t0 AND started_at < :t1
            AND ended_at IS NULL
            """
        ),
        {"t0": today_start, "t1": tomorrow},
    )
    active_sessions = r3.scalar() or 0

    r4_online = await db.execute(
        text(
            "SELECT COUNT(*) FROM edge_nodes WHERE last_seen >= NOW() - INTERVAL '5 minutes'"
        )
    )
    online_devices = r4_online.scalar() or 0

    r4_total = await db.execute(text("SELECT COUNT(*) FROM edge_nodes"))
    total_devices = r4_total.scalar() or 0

    offline_alerts = max(total_devices - online_devices, 0)

    r5 = await db.execute(
        text(
            """
            SELECT COUNT(*) FROM students WHERE is_active = TRUE
            """
        )
    )
    total_students = r5.scalar() or 0

    r6 = await db.execute(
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
    recent = [AttendanceEventOut(**dict(r)) for r in r6.mappings().all()]

    return DashboardStats(
        present_today=present_today,
        total_students=total_students,
        events_today=events_today,
        active_sessions=active_sessions,
        online_devices=online_devices,
        total_devices=total_devices,
        offline_alerts=offline_alerts,
        recent_events=recent,
    )
