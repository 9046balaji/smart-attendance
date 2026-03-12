"""
SmartClass Central Server — FastAPI Backend

Receives attendance events from edge nodes via HTTP webhook and Redis Streams,
stores in PostgreSQL, provides REST API for querying, XLSX reports, and
manual attendance overrides.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .config import settings
from .database import engine, get_db
from .redis_consumer import start_redis_consumer, stop_redis_consumer
from .report import generate_xlsx
from .schemas import (
    AttendanceEventIn,
    AttendanceEventOut,
    AttendanceOverrideIn,
    AttendanceOverrideOut,
    DashboardStats,
    DeviceOut,
    SessionCreateIn,
    SessionOut,
    StudentOut,
)

logger = logging.getLogger(__name__)

# ── Lifespan ─────────────────────────────────────────────────────────────────

_consumer_task: Optional[asyncio.Task] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _consumer_task
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger.info("Starting SmartClass Central Server…")
    _consumer_task = asyncio.create_task(start_redis_consumer())
    yield
    await stop_redis_consumer()
    if _consumer_task:
        _consumer_task.cancel()
    await engine.dispose()
    logger.info("Server shut down.")


app = FastAPI(
    title="SmartClass Central Server",
    version="2.0.0",
    description="Central attendance aggregation server for SmartClass edge nodes",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],      # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ═══════════════════════════════════════════════════════════════════════════════
#  Webhook — receive attendance event from edge
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/v1/attendance/event", status_code=201)
async def receive_event(event: AttendanceEventIn, db: AsyncSession = Depends(get_db)):
    """Webhook endpoint for edge nodes to POST attendance events."""

    # Upsert student
    await db.execute(
        text("""
            INSERT INTO students (id, name) VALUES (:id, :name)
            ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name
        """),
        {"id": event.student_id, "name": event.student_name},
    )

    # Insert raw event
    await db.execute(
        text("""
            INSERT INTO attendance_events
                (device_id, room_id, student_id, session_id,
                 confidence, camera_id, created_at)
            VALUES
                (:device_id, :room_id, :student_id, :session_id,
                 :confidence, :camera_id, to_timestamp(:ts))
        """),
        {
            "device_id": event.device_id,
            "room_id": event.room_id,
            "student_id": event.student_id,
            "session_id": event.session_id,
            "confidence": event.confidence,
            "camera_id": event.camera_id,
            "ts": event.timestamp,
        },
    )

    # Upsert edge node heartbeat
    await db.execute(
        text("""
            INSERT INTO edge_nodes (device_id, room_id, last_seen)
            VALUES (:did, :rid, NOW())
            ON CONFLICT (device_id) DO UPDATE SET last_seen = NOW()
        """),
        {"did": event.device_id, "rid": event.room_id},
    )

    await db.commit()
    return {"status": "accepted", "student_id": event.student_id}


# ═══════════════════════════════════════════════════════════════════════════════
#  Query attendance events
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/attendance/events", response_model=list[AttendanceEventOut])
async def list_events(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    room_id: Optional[str] = None,
    student_id: Optional[str] = None,
    session_id: Optional[str] = None,
    limit: int = Query(default=200, le=1000),
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    conditions: list[str] = []
    params: dict = {"limit": limit, "offset": offset}

    if date_from:
        conditions.append("ae.created_at >= :date_from")
        params["date_from"] = datetime.combine(date_from, time.min)
    if date_to:
        conditions.append("ae.created_at < :date_to")
        params["date_to"] = datetime.combine(date_to + timedelta(days=1), time.min)
    if room_id:
        conditions.append("ae.room_id = :room_id")
        params["room_id"] = room_id
    if student_id:
        conditions.append("ae.student_id = :student_id")
        params["student_id"] = student_id
    if session_id:
        conditions.append("ae.session_id = :session_id")
        params["session_id"] = session_id

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    result = await db.execute(
        text(f"""
            SELECT ae.id, ae.device_id, ae.room_id, ae.student_id,
                   COALESCE(s.name, ae.student_id) AS student_name,
                   ae.session_id, ae.confidence, ae.camera_id, ae.created_at
            FROM attendance_events ae
            LEFT JOIN students s ON ae.student_id = s.id
            {where}
            ORDER BY ae.created_at DESC
            LIMIT :limit OFFSET :offset
        """),
        params,
    )
    return [AttendanceEventOut(**dict(r)) for r in result.mappings().all()]


# ═══════════════════════════════════════════════════════════════════════════════
#  XLSX Report download
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/attendance/report")
async def download_report(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    room_id: Optional[str] = None,
    session_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    conditions: list[str] = []
    params: dict = {}

    if date_from:
        conditions.append("ae.created_at >= :date_from")
        params["date_from"] = datetime.combine(date_from, time.min)
    if date_to:
        conditions.append("ae.created_at < :date_to")
        params["date_to"] = datetime.combine(date_to + timedelta(days=1), time.min)
    if room_id:
        conditions.append("ae.room_id = :room_id")
        params["room_id"] = room_id
    if session_id:
        conditions.append("ae.session_id = :session_id")
        params["session_id"] = session_id

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    result = await db.execute(
        text(f"""
            SELECT ae.id, ae.device_id, ae.room_id, ae.student_id,
                   COALESCE(s.name, ae.student_id) AS student_name,
                   ae.session_id, ae.confidence, ae.camera_id, ae.created_at
            FROM attendance_events ae
            LEFT JOIN students s ON ae.student_id = s.id
            {where}
            ORDER BY ae.created_at
        """),
        params,
    )
    rows = [dict(r) for r in result.mappings().all()]

    label = f"Attendance Report"
    if date_from:
        label += f" from {date_from}"
    if date_to:
        label += f" to {date_to}"

    xlsx_bytes = generate_xlsx(rows, title=label)
    filename = f"attendance_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ═══════════════════════════════════════════════════════════════════════════════
#  Manual attendance override
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/v1/attendance/override", response_model=AttendanceOverrideOut)
async def override_attendance(
    body: AttendanceOverrideIn,
    db: AsyncSession = Depends(get_db),
):
    # Verify session exists
    sess = await db.execute(
        text("SELECT id FROM sessions WHERE id = :sid"),
        {"sid": body.session_id},
    )
    if not sess.first():
        raise HTTPException(404, f"Session {body.session_id} not found")

    # Upsert final_attendance
    result = await db.execute(
        text("""
            INSERT INTO final_attendance (student_id, session_id, status, source)
            VALUES (:student_id, :session_id::uuid, :status, 'teacher_override')
            RETURNING id, student_id, session_id, status, source, marked_at
        """),
        {
            "student_id": body.student_id,
            "session_id": body.session_id,
            "status": body.status,
        },
    )
    row = result.mappings().first()
    await db.commit()
    return AttendanceOverrideOut(
        id=row["id"],
        student_id=row["student_id"],
        session_id=str(row["session_id"]),
        status=row["status"],
        source=row["source"],
        marked_at=row["marked_at"],
    )


# ═══════════════════════════════════════════════════════════════════════════════
#  Sessions
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/sessions", response_model=list[SessionOut])
async def list_sessions(
    room_id: Optional[str] = None,
    limit: int = Query(default=50, le=200),
    db: AsyncSession = Depends(get_db),
):
    cond = "WHERE s.room_id = :room_id" if room_id else ""
    params: dict = {"limit": limit}
    if room_id:
        params["room_id"] = room_id

    result = await db.execute(
        text(f"""
            SELECT s.id, s.room_id, s.class_id, s.subject,
                   s.started_at, s.ended_at,
                   COUNT(ae.id) AS event_count
            FROM sessions s
            LEFT JOIN attendance_events ae
                ON ae.session_id = s.id::text
               AND ae.created_at BETWEEN s.started_at
                                      AND COALESCE(s.ended_at, NOW())
            {cond}
            GROUP BY s.id
            ORDER BY s.started_at DESC
            LIMIT :limit
        """),
        params,
    )
    rows = result.mappings().all()
    return [SessionOut(id=str(r["id"]), **{k: r[k] for k in r.keys() if k != "id"}) for r in rows]


@app.post("/api/v1/sessions", response_model=SessionOut, status_code=201)
async def create_session(body: SessionCreateIn, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("""
            INSERT INTO sessions (room_id, class_id, subject, started_at)
            VALUES (:room_id, :class_id, :subject, NOW())
            RETURNING id, room_id, class_id, subject, started_at, ended_at
        """),
        {"room_id": body.room_id, "class_id": body.class_id, "subject": body.subject},
    )
    row = result.mappings().first()
    await db.commit()
    return SessionOut(id=str(row["id"]), event_count=0, **{k: row[k] for k in row.keys() if k != "id"})


# ═══════════════════════════════════════════════════════════════════════════════
#  Students
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/students", response_model=list[StudentOut])
async def list_students(
    search: Optional[str] = None,
    limit: int = Query(default=100, le=500),
    db: AsyncSession = Depends(get_db),
):
    if search:
        result = await db.execute(
            text("""
                SELECT id, name, department, section, is_active
                FROM students
                WHERE name ILIKE :q OR id ILIKE :q
                ORDER BY name
                LIMIT :limit
            """),
            {"q": f"%{search}%", "limit": limit},
        )
    else:
        result = await db.execute(
            text("SELECT id, name, department, section, is_active FROM students ORDER BY name LIMIT :limit"),
            {"limit": limit},
        )
    return [StudentOut(**dict(r)) for r in result.mappings().all()]


# ═══════════════════════════════════════════════════════════════════════════════
#  Edge devices
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/devices", response_model=list[DeviceOut])
async def list_devices(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("SELECT device_id, room_id, building, floor, last_seen, is_active FROM edge_nodes ORDER BY room_id")
    )
    return [DeviceOut(**dict(r)) for r in result.mappings().all()]


# ═══════════════════════════════════════════════════════════════════════════════
#  Dashboard stats
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/dashboard/stats", response_model=DashboardStats)
async def dashboard_stats(db: AsyncSession = Depends(get_db)):
    today_start = datetime.combine(date.today(), time.min)
    tomorrow = datetime.combine(date.today() + timedelta(days=1), time.min)

    # Unique students seen today
    r1 = await db.execute(
        text("""
            SELECT COUNT(DISTINCT student_id) FROM attendance_events
            WHERE created_at >= :t0 AND created_at < :t1
        """),
        {"t0": today_start, "t1": tomorrow},
    )
    present_today = r1.scalar() or 0

    # Total events today
    r2 = await db.execute(
        text("""
            SELECT COUNT(*) FROM attendance_events
            WHERE created_at >= :t0 AND created_at < :t1
        """),
        {"t0": today_start, "t1": tomorrow},
    )
    total_events = r2.scalar() or 0

    # Sessions today
    r3 = await db.execute(
        text("""
            SELECT COUNT(*) FROM sessions
            WHERE started_at >= :t0 AND started_at < :t1
        """),
        {"t0": today_start, "t1": tomorrow},
    )
    sessions_today = r3.scalar() or 0

    # Active devices (seen in last 5 minutes)
    r4 = await db.execute(
        text("SELECT COUNT(*) FROM edge_nodes WHERE last_seen >= NOW() - INTERVAL '5 minutes'")
    )
    active_devices = r4.scalar() or 0

    # Recent events (last 10)
    r5 = await db.execute(
        text("""
            SELECT ae.id, ae.device_id, ae.room_id, ae.student_id,
                   COALESCE(s.name, ae.student_id) AS student_name,
                   ae.session_id, ae.confidence, ae.camera_id, ae.created_at
            FROM attendance_events ae
            LEFT JOIN students s ON ae.student_id = s.id
            ORDER BY ae.created_at DESC
            LIMIT 10
        """)
    )
    recent = [AttendanceEventOut(**dict(r)) for r in r5.mappings().all()]

    return DashboardStats(
        present_today=present_today,
        total_events_today=total_events,
        sessions_today=sessions_today,
        active_devices=active_devices,
        recent_events=recent,
    )


# ═══════════════════════════════════════════════════════════════════════════════
#  Health check
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/health")
async def health():
    return {"status": "ok"}
