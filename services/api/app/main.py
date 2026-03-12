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
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import OAuth2PasswordRequestForm
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import (
    create_access_token,
    create_refresh_token,
    decode_token,
    enforce_department_scope,
    get_current_user,
    hash_password,
    require_role,
    verify_edge_api_key,
    verify_password,
    write_audit_log,
)
from .config import settings
from .database import engine, get_db
from .enrollment import (
    parse_student_xlsx,
    parse_student_csv,
    bulk_upsert_students,
    process_face_enrollment,
    FAISS_INDEX_PATH,
    STUDENT_MAP_PATH,
)
from .redis_consumer import start_redis_consumer, stop_redis_consumer
from .report import generate_xlsx, generate_summary_report
from .schemas import (
    AttendanceAlertResponse,
    AttendanceEventIn,
    AttendanceEventOut,
    AttendanceOverrideIn,
    AttendanceOverrideOut,
    AttendanceSummaryResponse,
    AuditLogOut,
    ChangePassword,
    DashboardStats,
    DeviceOut,
    FaceEnrollResponse,
    SessionCreateIn,
    SessionOut,
    StudentImportResponse,
    StudentOut,
    StudentOutEnhanced,
    StudentStats,
    SubjectAttendance,
    SubjectInfo,
    StudentSummary,
    AttendanceAlert,
    SyncSessionsRequest,
    SyncSessionsResponse,
    TimetableImportResponse,
    TimetableSlotOut,
    TodayScheduleResponse,
    Token,
    TokenRefresh,
    UserCreate,
    UserOut,
    UserUpdate,
)
from .summary import (
    compute_absent_insertions,
    compute_attendance_summary,
    get_attendance_alerts,
    get_cached_summary,
    invalidate_summary_cache,
    set_cached_summary,
)
from .timetable import (
    create_sessions_from_timetable,
    get_today_schedule,
    parse_timetable_xlsx,
    session_scheduler,
    upsert_timetable_slots,
)
from .routes_v2 import router as phase1_router
from .routes_phase2 import router as phase2_router
from .routes_mooc import router as mooc_router

logger = logging.getLogger(__name__)

# ── Lifespan ─────────────────────────────────────────────────────────────────

_consumer_task: Optional[asyncio.Task] = None
_scheduler_task: Optional[asyncio.Task] = None
_redis_pool = None


async def _get_redis():
    """Return a shared async Redis connection (lazy-init)."""
    global _redis_pool
    if _redis_pool is None:
        import redis.asyncio as aioredis
        _redis_pool = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _redis_pool


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _consumer_task, _scheduler_task
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger.info("Starting SmartClass Central Server…")
    _consumer_task = asyncio.create_task(start_redis_consumer())
    _scheduler_task = asyncio.create_task(session_scheduler())
    yield
    await stop_redis_consumer()
    if _consumer_task:
        _consumer_task.cancel()
    if _scheduler_task:
        _scheduler_task.cancel()
    if _redis_pool:
        await _redis_pool.close()
    await engine.dispose()
    logger.info("Server shut down.")


app = FastAPI(
    title="SmartClass Central Server",
    version="2.1.0",
    description="Central attendance aggregation server for SmartClass edge nodes",
    lifespan=lifespan,
)

# ── Phase 1 VFSTR routes ────────────────────────────────────────────────────
app.include_router(phase1_router, tags=["Phase 1 — VFSTR"])

# ── Phase 2 Attendance Engine & MOOC routes ─────────────────────────────────
app.include_router(phase2_router)
app.include_router(mooc_router)

# ── Rate limiter (slowapi) ───────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ── CORS — configured origins only ──────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Security headers ────────────────────────────────────────────────────────
@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


# ═══════════════════════════════════════════════════════════════════════════════
#  Auth Routes (Doc 10)
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/auth/token", response_model=Token)
@limiter.limit(settings.RATE_LIMIT_LOGIN)
async def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """Authenticate user and return JWT tokens."""
    result = await db.execute(
        text("SELECT id, username, hashed_pwd, role, department, is_active FROM users WHERE username = :u"),
        {"u": form.username},
    )
    user = result.mappings().first()
    if not user or not user["is_active"] or not verify_password(form.password, user["hashed_pwd"]):
        if user:
            await write_audit_log(db, user["id"], "login_failed", "auth", request=request)
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token_data = {"sub": user["username"], "role": user["role"], "dept": user["department"]}
    access = create_access_token(token_data)
    refresh = create_refresh_token(token_data)
    await write_audit_log(db, user["id"], "login", "auth", request=request)
    return Token(access_token=access, refresh_token=refresh)


@app.post("/auth/refresh", response_model=Token)
async def refresh_token(body: TokenRefresh, db: AsyncSession = Depends(get_db)):
    """Issue a new access token using a valid refresh token."""
    payload = decode_token(body.refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    username = payload.get("sub")
    result = await db.execute(
        text("SELECT id, username, role, department, is_active FROM users WHERE username = :u"),
        {"u": username},
    )
    user = result.mappings().first()
    if not user or not user["is_active"]:
        raise HTTPException(status_code=401, detail="User not found or inactive")

    token_data = {"sub": user["username"], "role": user["role"], "dept": user["department"]}
    access = create_access_token(token_data)
    return Token(access_token=access, refresh_token=body.refresh_token)


@app.get("/auth/me", response_model=UserOut)
async def get_me(current_user=Depends(get_current_user)):
    """Return the currently authenticated user's profile."""
    return UserOut(
        id=current_user["id"],
        username=current_user["username"],
        email=current_user["email"],
        full_name=current_user["full_name"],
        role=current_user["role"],
        department=current_user["department"],
        is_active=current_user["is_active"],
        created_at=current_user["created_at"],
    )


@app.post("/auth/users", response_model=UserOut, status_code=201)
async def create_user(
    body: UserCreate,
    request: Request,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Create a new user (superadmin only)."""
    hashed = hash_password(body.password)
    try:
        result = await db.execute(
            text("""
                INSERT INTO users (username, email, full_name, hashed_pwd, role, department)
                VALUES (:username, :email, :full_name, :hashed_pwd, :role, :dept)
                RETURNING id, username, email, full_name, role, department, is_active, created_at
            """),
            {
                "username": body.username,
                "email": body.email,
                "full_name": body.full_name,
                "hashed_pwd": hashed,
                "role": body.role,
                "dept": body.department,
            },
        )
        row = result.mappings().first()
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Username or email already exists")

    await write_audit_log(
        db, current_user["id"], "user_create", "users",
        resource_id=row["id"], details={"username": body.username, "role": body.role},
        request=request,
    )
    return UserOut(**dict(row))


@app.get("/auth/users", response_model=list[UserOut])
async def list_users(
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """List all users (superadmin only)."""
    result = await db.execute(
        text("SELECT id, username, email, full_name, role, department, is_active, created_at FROM users ORDER BY created_at")
    )
    return [UserOut(**dict(r)) for r in result.mappings().all()]


@app.put("/auth/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: UUID,
    body: UserUpdate,
    request: Request,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Update a user's role, department, or active status (superadmin only)."""
    sets: list[str] = ["updated_at = NOW()"]
    params: dict = {"uid": user_id}
    if body.role is not None:
        sets.append("role = :role")
        params["role"] = body.role
    if body.department is not None:
        sets.append("department = :dept")
        params["dept"] = body.department
    if body.is_active is not None:
        sets.append("is_active = :active")
        params["active"] = body.is_active

    result = await db.execute(
        text(f"""
            UPDATE users SET {', '.join(sets)}
            WHERE id = :uid
            RETURNING id, username, email, full_name, role, department, is_active, created_at
        """),
        params,
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    await db.commit()

    await write_audit_log(
        db, current_user["id"], "user_update", "users",
        resource_id=user_id, details=body.model_dump(exclude_none=True),
        request=request,
    )
    return UserOut(**dict(row))


@app.post("/auth/change-password")
async def change_password(
    body: ChangePassword,
    request: Request,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Change the current user's password."""
    if not verify_password(body.current_password, current_user["hashed_pwd"]):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    new_hash = hash_password(body.new_password)
    await db.execute(
        text("UPDATE users SET hashed_pwd = :pwd, updated_at = NOW() WHERE id = :uid"),
        {"pwd": new_hash, "uid": current_user["id"]},
    )
    await db.commit()
    await write_audit_log(
        db, current_user["id"], "password_change", "users",
        resource_id=current_user["id"], request=request,
    )
    return {"status": "password_changed"}


# ═══════════════════════════════════════════════════════════════════════════════
#  Audit Log Query (Doc 10)
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/audit", response_model=list[AuditLogOut])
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
        text(f"""
            SELECT id, user_id, action, resource, resource_id,
                   details, ip_address::text AS ip_address, user_agent, created_at
            FROM audit_log
            {where}
            ORDER BY created_at DESC
            LIMIT :limit OFFSET :offset
        """),
        params,
    )
    return [AuditLogOut(**dict(r)) for r in result.mappings().all()]


# ═══════════════════════════════════════════════════════════════════════════════
#  Webhook — receive attendance event from edge (API-key protected)
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/v1/attendance/event", status_code=201)
async def receive_event(
    event: AttendanceEventIn,
    edge_key=Depends(verify_edge_api_key),
    db: AsyncSession = Depends(get_db),
):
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
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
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
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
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
    request: Request,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    # Verify session exists
    sess = await db.execute(
        text("SELECT id FROM sessions WHERE id = :sid"),
        {"sid": body.session_id},
    )
    if not sess.first():
        raise HTTPException(404, f"Session {body.session_id} not found")

    # Upsert final_attendance (ON CONFLICT for idempotency)
    result = await db.execute(
        text("""
            INSERT INTO final_attendance (student_id, session_id, status, source, reason)
            VALUES (:student_id, :session_id::uuid, :status, 'teacher_override', :reason)
            ON CONFLICT (student_id, session_id) DO UPDATE SET
                status = EXCLUDED.status,
                source = 'teacher_override',
                reason = EXCLUDED.reason,
                marked_at = NOW()
            RETURNING id, student_id, session_id, status, source, marked_at
        """),
        {
            "student_id": body.student_id,
            "session_id": body.session_id,
            "status": body.status,
            "reason": body.reason,
        },
    )
    row = result.mappings().first()
    await db.commit()

    # Invalidate summary cache for the affected section
    try:
        sess_result = await db.execute(
            text("""
                SELECT ts.department, ts.year, ts.section
                FROM sessions s
                JOIN timetable_slots ts ON ts.id = s.timetable_slot_id
                WHERE s.id = :sid
            """),
            {"sid": body.session_id},
        )
        ts_row = sess_result.mappings().first()
        if ts_row:
            redis = await _get_redis()
            await invalidate_summary_cache(
                redis, ts_row["department"], ts_row["year"], ts_row["section"]
            )
    except Exception:
        logger.debug("Cache invalidation after override failed (non-critical)")

    await write_audit_log(
        db, current_user["id"], "override", "attendance",
        resource_id=body.session_id,
        details={"student_id": body.student_id, "status": body.status},
        request=request,
    )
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
    target_date: Optional[date] = Query(None, alias="date"),
    department: Optional[str] = None,
    year: Optional[int] = None,
    section: Optional[str] = None,
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
    db: AsyncSession = Depends(get_db),
):
    conditions: list[str] = []
    params: dict = {"limit": limit, "offset": offset}

    if room_id:
        conditions.append("s.room_id = :room_id")
        params["room_id"] = room_id
    if target_date:
        conditions.append("s.started_at::date = :target_date")
        params["target_date"] = target_date
    if department:
        conditions.append("ts.department = :dept")
        params["dept"] = department
    if year is not None:
        conditions.append("ts.year = :year")
        params["year"] = year
    if section:
        conditions.append("ts.section = :sec")
        params["sec"] = section

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    result = await db.execute(
        text(f"""
            SELECT s.id, s.room_id, s.class_id, s.subject,
                   s.started_at, s.ended_at,
                   COUNT(ae.id) AS event_count
            FROM sessions s
            LEFT JOIN timetable_slots ts ON ts.id = s.timetable_slot_id
            LEFT JOIN attendance_events ae
                ON ae.session_id = s.id::text
               AND ae.created_at BETWEEN s.started_at
                                      AND COALESCE(s.ended_at, NOW())
            {where}
            GROUP BY s.id
            ORDER BY s.started_at DESC
            LIMIT :limit OFFSET :offset
        """),
        params,
    )
    rows = result.mappings().all()
    return [SessionOut(id=str(r["id"]), **{k: r[k] for k in r.keys() if k != "id"}) for r in rows]


@app.post("/api/v1/sessions", response_model=SessionOut, status_code=201)
async def create_session(
    body: SessionCreateIn,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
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


@app.patch("/api/v1/sessions/{session_id}/end")
async def end_session(
    session_id: UUID,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Manually end a session and backfill absent records."""
    result = await db.execute(
        text("""
            UPDATE sessions SET ended_at = NOW()
            WHERE id = :sid AND ended_at IS NULL
            RETURNING id, class_id, timetable_slot_id
        """),
        {"sid": session_id},
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(404, "Session not found or already ended")

    await db.commit()

    # Backfill absences
    absent_count = await compute_absent_insertions(db, session_id)

    # Invalidate summary cache for the affected section
    if row["timetable_slot_id"]:
        ts_result = await db.execute(
            text("SELECT department, year, section FROM timetable_slots WHERE id = :tsid"),
            {"tsid": row["timetable_slot_id"]},
        )
        ts_row = ts_result.mappings().first()
        if ts_row:
            redis = await _get_redis()
            await invalidate_summary_cache(
                redis, ts_row["department"], ts_row["year"], ts_row["section"]
            )

    await write_audit_log(
        db, current_user["id"], "session_end", "sessions",
        resource_id=str(session_id), request=request,
    )

    return {
        "status": "ended",
        "session_id": str(session_id),
        "absent_records_inserted": absent_count,
    }


@app.get("/api/v1/sessions/{session_id}/attendance")
async def session_attendance(
    session_id: UUID,
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
    db: AsyncSession = Depends(get_db),
):
    """Return attendance records for a specific session."""
    result = await db.execute(
        text("""
            SELECT fa.id, fa.student_id, s.name AS student_name,
                   fa.status, fa.source,
                   COALESCE(ae.confidence, 0) AS confidence,
                   fa.marked_at
            FROM final_attendance fa
            JOIN students s ON s.id = fa.student_id
            LEFT JOIN LATERAL (
                SELECT confidence FROM attendance_events
                WHERE student_id = fa.student_id
                  AND session_id = :sid::text
                ORDER BY created_at DESC LIMIT 1
            ) ae ON TRUE
            WHERE fa.session_id = :sid
            ORDER BY s.name
        """),
        {"sid": str(session_id)},
    )
    rows = result.mappings().all()
    return {
        "session_id": str(session_id),
        "total": len(rows),
        "records": [dict(r) for r in rows],
    }


# ═══════════════════════════════════════════════════════════════════════════════
#  Student Enrollment — import & face enrollment (Doc 08)
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/v1/students/import", response_model=StudentImportResponse, status_code=201)
async def import_students(
    request: Request,
    file: UploadFile = File(...),
    format: str = Form(default="xlsx"),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Bulk-import students from an XLSX (AIML Attendance Report) or CSV file."""
    MAX_IMPORT_SIZE = 20 * 1024 * 1024  # 20 MB
    contents = await file.read()
    if len(contents) > MAX_IMPORT_SIZE:
        raise HTTPException(413, "File too large (max 20 MB).")

    fname = (file.filename or "").lower()

    # Auto-detect format from extension if not explicit
    if format == "xlsx" or fname.endswith(".xlsx"):
        students, warnings = parse_student_xlsx(contents)
    elif format == "csv" or fname.endswith(".csv"):
        students, warnings = parse_student_csv(contents)
    else:
        raise HTTPException(422, f"Unsupported format '{format}'. Use 'xlsx' or 'csv'.")

    if not students and warnings:
        raise HTTPException(422, detail="No students parsed. " + "; ".join(warnings))

    counts = await bulk_upsert_students(db, students)

    sections_found = sorted({f"{s.year or '?'} {s.department or '?'}-{s.section or '?'}" for s in students})

    await write_audit_log(
        db, current_user["id"], "student_import", "students",
        details={"total": len(students), "inserted": counts["inserted"], "updated": counts["updated"]},
        request=request,
    )

    return StudentImportResponse(
        status="imported",
        total_processed=len(students),
        inserted=counts["inserted"],
        updated=counts["updated"],
        skipped=counts["skipped"],
        warnings=warnings,
        sections_found=sections_found,
    )


@app.post("/api/v1/students/{student_id}/enroll-face", response_model=FaceEnrollResponse)
async def enroll_face(
    student_id: str,
    request: Request,
    photo: UploadFile = File(...),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Upload a face photo for a single student; extracts embedding and updates FAISS."""
    MAX_PHOTO_SIZE = 5 * 1024 * 1024  # 5 MB

    # Validate content type
    ct = (photo.content_type or "").lower()
    if ct not in ("image/jpeg", "image/png", "image/jpg"):
        raise HTTPException(422, f"Invalid image type '{ct}'. Upload JPEG or PNG.")

    photo_bytes = await photo.read()
    if len(photo_bytes) > MAX_PHOTO_SIZE:
        raise HTTPException(413, "Photo too large (max 5 MB).")

    try:
        result = await process_face_enrollment(db, student_id, photo_bytes)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))

    await write_audit_log(
        db, current_user["id"], "face_enroll", "students",
        resource_id=student_id, request=request,
    )

    return FaceEnrollResponse(
        student_id=result["student_id"],
        photo_path=result["photo_path"],
        embedding_dim=result["embedding_dim"],
        faiss_index_updated=result["faiss_index_updated"],
        faces_detected=result["faces_detected"],
        message="Face enrolled successfully.",
    )


@app.get("/api/v1/students/stats", response_model=StudentStats)
async def student_stats(
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Return aggregate enrollment statistics."""
    r = await db.execute(text("""
        SELECT
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE photo_path IS NOT NULL) AS with_face,
            COUNT(*) FILTER (WHERE photo_path IS NULL) AS without_face
        FROM students WHERE is_active = TRUE
    """))
    row = r.mappings().first()
    total = row["total"]
    with_face = row["with_face"]
    without_face = row["without_face"]

    # By department
    r2 = await db.execute(text("""
        SELECT COALESCE(department, 'Unknown') AS dept, COUNT(*) AS cnt
        FROM students WHERE is_active = TRUE
        GROUP BY department ORDER BY cnt DESC
    """))
    by_dept = {r["dept"]: r["cnt"] for r in r2.mappings().all()}

    # By year
    r3 = await db.execute(text("""
        SELECT COALESCE(year::text, 'Unknown') AS yr, COUNT(*) AS cnt
        FROM students WHERE is_active = TRUE
        GROUP BY year ORDER BY year
    """))
    by_year = {r["yr"]: r["cnt"] for r in r3.mappings().all()}

    # By section (combined department-section key)
    r4 = await db.execute(text("""
        SELECT COALESCE(department || '-' || section, 'Unknown') AS sec, COUNT(*) AS cnt
        FROM students WHERE is_active = TRUE AND section IS NOT NULL
        GROUP BY department, section ORDER BY sec
    """))
    by_section = {r["sec"]: r["cnt"] for r in r4.mappings().all()}

    return StudentStats(
        total_students=total,
        with_face_enrolled=with_face,
        without_face_enrolled=without_face,
        by_department=by_dept,
        by_year=by_year,
        by_section=by_section,
    )


@app.get("/api/v1/students", response_model=list[StudentOutEnhanced])
async def list_students(
    search: Optional[str] = None,
    department: Optional[str] = None,
    year: Optional[int] = None,
    section: Optional[str] = None,
    has_embedding: Optional[bool] = None,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    is_active: bool = True,
    limit: int = Query(default=200, le=1000),
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    """List students with optional filters for department, year, section, and face enrollment."""
    conditions = ["is_active = :is_active"]
    params: dict = {"is_active": is_active, "limit": limit, "offset": offset}

    if search:
        conditions.append("(name ILIKE :q OR id ILIKE :q)")
        params["q"] = f"%{search}%"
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

    where = "WHERE " + " AND ".join(conditions)

    result = await db.execute(
        text(f"""
            SELECT id, name, department, year, section, enrolled_at, is_active,
                   (photo_path IS NOT NULL) AS has_face_enrolled
            FROM students
            {where}
            ORDER BY name
            LIMIT :limit OFFSET :offset
        """),
        params,
    )
    return [StudentOutEnhanced(**dict(r)) for r in result.mappings().all()]


# ═══════════════════════════════════════════════════════════════════════════════
#  Edge devices
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/devices", response_model=list[DeviceOut])
async def list_devices(
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        text("SELECT device_id, room_id, building, floor, last_seen, is_active FROM edge_nodes ORDER BY room_id")
    )
    return [DeviceOut(**dict(r)) for r in result.mappings().all()]


# ═══════════════════════════════════════════════════════════════════════════════
#  Dashboard stats
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/dashboard/stats", response_model=DashboardStats)
async def dashboard_stats(
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
    db: AsyncSession = Depends(get_db),
):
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
#  Timetable
# ═══════════════════════════════════════════════════════════════════════════════

@app.post(
    "/api/v1/timetable/import",
    response_model=TimetableImportResponse,
    status_code=201,
)
async def import_timetable(
    request: Request,
    file: UploadFile = File(...),
    effective_from: date = Form(...),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Upload an ACSE-style XLSX timetable and store parsed slots."""
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(422, "File must be an .xlsx spreadsheet")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(422, "Uploaded file is empty")

    slots, warnings = parse_timetable_xlsx(file_bytes, effective_from)

    if not slots:
        raise HTTPException(
            422,
            detail=f"No valid timetable slots found. Warnings: {warnings}",
        )

    count = await upsert_timetable_slots(db, slots)

    # Count distinct sheets that produced slots
    sheets = {(s.department, s.year, s.section) for s in slots}

    await write_audit_log(
        db, current_user["id"], "timetable_import", "timetable",
        details={"sheets": len(sheets), "slots": count},
        request=request,
    )

    return TimetableImportResponse(
        status="imported",
        sheets_processed=len(sheets),
        slots_created=count,
        warnings=warnings,
    )


@app.get("/api/v1/timetable", response_model=list[TimetableSlotOut])
async def list_timetable(
    department: Optional[str] = None,
    year: Optional[int] = None,
    section: Optional[str] = None,
    effective_from: Optional[date] = None,
    current_only: bool = True,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Query timetable slots with optional filters."""
    conditions: list[str] = []
    params: dict = {}

    if current_only:
        conditions.append("ts.effective_to IS NULL")
    if department:
        conditions.append("ts.department = :dept")
        params["dept"] = department
    if year is not None:
        conditions.append("ts.year = :year")
        params["year"] = year
    if section:
        conditions.append("ts.section = :sec")
        params["sec"] = section
    if effective_from:
        conditions.append("ts.effective_from = :eff")
        params["eff"] = effective_from

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    result = await db.execute(
        text(f"""
            SELECT ts.id, ts.department, ts.year, ts.section,
                   ts.day_of_week, ts.period, ts.start_time, ts.end_time,
                   ts.subject_code, ts.subject_name, ts.room_id,
                   ts.faculty_name, ts.is_lab, ts.effective_from
            FROM timetable_slots ts
            {where}
            ORDER BY ts.department, ts.year, ts.section, ts.day_of_week, ts.period
        """),
        params,
    )
    rows = result.mappings().all()
    return [
        TimetableSlotOut(
            id=r["id"],
            department=r["department"],
            year=r["year"],
            section=r["section"],
            day_of_week=r["day_of_week"],
            period=r["period"],
            start_time=str(r["start_time"])[:5],
            end_time=str(r["end_time"])[:5],
            subject_code=r["subject_code"],
            subject_name=r["subject_name"],
            room_id=r["room_id"],
            faculty_name=r["faculty_name"],
            is_lab=r["is_lab"],
            effective_from=r["effective_from"],
        )
        for r in rows
    ]


@app.get("/api/v1/timetable/today", response_model=TodayScheduleResponse)
async def timetable_today(
    department: str = Query(...),
    year: int = Query(...),
    section: str = Query(...),
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Return today's timetable schedule for a given section."""
    return await get_today_schedule(db, department, year, section)


@app.post(
    "/api/v1/timetable/sync-sessions",
    response_model=SyncSessionsResponse,
    status_code=201,
)
async def sync_sessions(
    body: SyncSessionsRequest,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Force-create sessions from timetable for a given date."""
    return await create_sessions_from_timetable(
        db, body.date, body.department, body.year, body.section
    )


# ═══════════════════════════════════════════════════════════════════════════════
#  Timetable filter helpers (for dashboard dropdowns)
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/filters/departments", response_model=list[str])
async def filter_departments(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return distinct departments from active timetable slots."""
    result = await db.execute(
        text("""
            SELECT DISTINCT department FROM timetable_slots
            WHERE effective_to IS NULL
            ORDER BY department
        """)
    )
    return [r[0] for r in result.fetchall()]


@app.get("/api/v1/filters/years", response_model=list[int])
async def filter_years(
    department: str = Query(..., alias="dept"),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return distinct years for a department from active timetable slots."""
    result = await db.execute(
        text("""
            SELECT DISTINCT year FROM timetable_slots
            WHERE effective_to IS NULL AND department = :dept
            ORDER BY year
        """),
        {"dept": department},
    )
    return [r[0] for r in result.fetchall()]


@app.get("/api/v1/filters/sections", response_model=list[str])
async def filter_sections(
    department: str = Query(..., alias="dept"),
    year: int = Query(...),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return distinct sections for a department+year."""
    result = await db.execute(
        text("""
            SELECT DISTINCT section FROM timetable_slots
            WHERE effective_to IS NULL AND department = :dept AND year = :year
            ORDER BY section
        """),
        {"dept": department, "year": year},
    )
    return [r[0] for r in result.fetchall()]


@app.get("/api/v1/filters/subjects")
async def filter_subjects(
    department: str = Query(..., alias="dept"),
    year: int = Query(...),
    section: str = Query(...),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return distinct subjects for a department+year+section."""
    result = await db.execute(
        text("""
            SELECT DISTINCT subject_code, subject_name FROM timetable_slots
            WHERE effective_to IS NULL
              AND department = :dept AND year = :year AND section = :sec
            ORDER BY subject_name
        """),
        {"dept": department, "year": year, "sec": section},
    )
    return [
        {"code": r["subject_code"], "name": r["subject_name"]}
        for r in result.mappings().all()
    ]


# ═══════════════════════════════════════════════════════════════════════════════
#  Attendance Summary & Reports (Doc 09)
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/attendance/summary", response_model=AttendanceSummaryResponse)
async def attendance_summary(
    department: str = Query(..., description="Department code, e.g. AIML"),
    year: int = Query(..., ge=1, le=6, description="Academic year"),
    section: str = Query(..., description="Section letter, e.g. A"),
    from_date: Optional[date] = Query(None, description="Start date (default: 90 days ago)"),
    to_date: Optional[date] = Query(None, description="End date (default: today)"),
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
    db: AsyncSession = Depends(get_db),
):
    """Subject-wise attendance percentages for a section in a date range."""
    await enforce_department_scope(current_user, department)
    if from_date is None:
        from_date = date.today() - timedelta(days=90)
    if to_date is None:
        to_date = date.today()

    # Check Redis cache
    redis = await _get_redis()
    cached = await get_cached_summary(redis, department, year, section, from_date, to_date)
    if cached:
        data = cached
    else:
        data = await compute_attendance_summary(db, department, year, section, from_date, to_date)
        await set_cached_summary(redis, data, from_date, to_date)

    # Convert internal dataclasses → Pydantic response
    return AttendanceSummaryResponse(
        department=data.department,
        year=data.year,
        section=data.section,
        from_date=date.fromisoformat(data.from_date),
        to_date=date.fromisoformat(data.to_date),
        subjects=[
            SubjectInfo(code=s.code, name=s.name, total_sessions=s.total_sessions)
            for s in data.subjects
        ],
        students=[
            StudentSummary(
                id=st.id,
                name=st.name,
                subjects={
                    code: SubjectAttendance(
                        attended=sa.attended,
                        conducted=sa.conducted,
                        percentage=sa.percentage,
                    )
                    for code, sa in st.subjects.items()
                },
                total_percentage=st.total_percentage,
            )
            for st in data.students
        ],
        section_average=data.section_average,
        below_75_count=data.below_75_count,
        below_85_count=data.below_85_count,
    )


@app.get("/api/v1/attendance/report/export")
async def export_summary_report(
    department: str = Query(...),
    year: int = Query(..., ge=1, le=6),
    section: str = Query(...),
    from_date: Optional[date] = Query(None),
    to_date: Optional[date] = Query(None),
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Download university-format XLSX attendance summary."""
    await enforce_department_scope(current_user, department)
    if from_date is None:
        from_date = date.today() - timedelta(days=90)
    if to_date is None:
        to_date = date.today()

    data = await compute_attendance_summary(db, department, year, section, from_date, to_date)
    xlsx_bytes = generate_summary_report(data)

    filename = f"Attendance_{year}_{department}_{section}_{from_date}_{to_date}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/v1/attendance/alerts", response_model=AttendanceAlertResponse)
async def attendance_alerts(
    department: Optional[str] = None,
    year: Optional[int] = Query(None, ge=1, le=6),
    section: Optional[str] = None,
    threshold: float = Query(75.0, ge=0, le=100),
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """List students whose overall attendance is below the given threshold."""
    alerts_data = await get_attendance_alerts(
        db,
        threshold=threshold,
        department=department,
        year=year,
        section=section,
        from_date=from_date,
        to_date=to_date,
    )
    return AttendanceAlertResponse(
        threshold=alerts_data.threshold,
        total_alerts=alerts_data.total_alerts,
        alerts=[
            AttendanceAlert(
                student_id=a.student_id,
                student_name=a.student_name,
                department=a.department,
                year=a.year,
                section=a.section,
                overall_percentage=a.overall_percentage,
                subjects_below=a.subjects_below,
            )
            for a in alerts_data.alerts
        ],
    )


# ═══════════════════════════════════════════════════════════════════════════════
#  FAISS Index Distribution (for edge node sync)
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/faiss/index")
async def download_faiss_index(current_user=Depends(require_role("superadmin", "admin"))):
    """Download faiss_index.bin for edge node synchronization."""
    path = str(FAISS_INDEX_PATH)
    import os as _os
    if not _os.path.exists(path):
        raise HTTPException(404, "FAISS index not found. Enroll students first.")

    def _iter():
        with open(path, "rb") as f:
            while chunk := f.read(64 * 1024):
                yield chunk

    return StreamingResponse(
        _iter(),
        media_type="application/octet-stream",
        headers={"Content-Disposition": "attachment; filename=faiss_index.bin"},
    )


@app.get("/api/v1/faiss/student-map")
async def download_student_map(current_user=Depends(require_role("superadmin", "admin"))):
    """Download student_map.json for edge node synchronization."""
    import json as _json
    path = STUDENT_MAP_PATH
    if not path.exists():
        raise HTTPException(404, "Student map not found. Enroll students first.")
    with open(path, "r", encoding="utf-8") as f:
        data = _json.load(f)
    return JSONResponse(content=data)


# ═══════════════════════════════════════════════════════════════════════════════
#  Health check (detailed — DB, Redis, edge nodes)
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/health")
async def health_detailed():
    """Detailed health check — returns DB, Redis, and edge node status."""
    import redis.asyncio as aioredis
    from .database import async_session_factory

    result = {"status": "ok", "db": "disconnected", "redis": "disconnected", "edge_nodes": []}

    # Check DB
    try:
        async with async_session_factory() as db:
            await db.execute(text("SELECT 1"))
        result["db"] = "connected"
    except Exception:
        result["status"] = "degraded"

    # Check Redis
    try:
        redis_client = await _get_redis()
        await redis_client.ping()
        result["redis"] = "connected"
    except Exception:
        result["status"] = "degraded"

    # Edge nodes
    try:
        async with async_session_factory() as db:
            r = await db.execute(text("""
                SELECT device_id, room_id, last_seen,
                       (last_seen >= NOW() - INTERVAL '5 minutes') AS online
                FROM edge_nodes WHERE is_active = TRUE
            """))
            for row in r.mappings().all():
                result["edge_nodes"].append({
                    "device_id": row["device_id"],
                    "room_id": row["room_id"],
                    "online": bool(row["online"]),
                })
    except Exception:
        pass

    return result


@app.get("/health")
async def health_legacy():
    """Legacy health check — kept for backward compatibility and Docker healthcheck."""
    return {"status": "ok"}


# ═══════════════════════════════════════════════════════════════════════════════
#  Stats & Live Feed endpoints
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/stats/attendance-rates")
async def attendance_rates(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return attendance rate percentages for today, this week, and this month."""
    today_start = datetime.combine(date.today(), time.min)
    tomorrow = datetime.combine(date.today() + timedelta(days=1), time.min)
    week_start = datetime.combine(
        date.today() - timedelta(days=date.today().weekday()), time.min
    )
    month_start = datetime.combine(date.today().replace(day=1), time.min)

    async def _rate(start, end):
        r = await db.execute(
            text("""
                SELECT
                    COUNT(DISTINCT fa.student_id) FILTER (
                        WHERE fa.status IN ('present', 'override')
                    ) AS present,
                    COUNT(DISTINCT (fa.student_id, fa.session_id)) AS total
                FROM final_attendance fa
                JOIN sessions s ON s.id = fa.session_id
                WHERE s.started_at >= :start AND s.started_at < :end
            """),
            {"start": start, "end": end},
        )
        row = r.mappings().first()
        present = row["present"] or 0
        total = row["total"] or 0
        return round(100.0 * present / total, 1) if total > 0 else 0.0

    return {
        "today": await _rate(today_start, tomorrow),
        "week": await _rate(week_start, tomorrow),
        "month": await _rate(month_start, tomorrow),
    }


@app.get("/api/v1/stats")
async def stats_overview(db: AsyncSession = Depends(get_db)):
    """Quick stats for external consumers."""
    today_start = datetime.combine(date.today(), time.min)
    tomorrow = datetime.combine(date.today() + timedelta(days=1), time.min)

    r1 = await db.execute(
        text("SELECT COUNT(*) FROM sessions WHERE started_at::date = :today AND ended_at IS NULL"),
        {"today": date.today()},
    )
    active_sessions = r1.scalar() or 0

    r2 = await db.execute(
        text("SELECT COUNT(DISTINCT student_id) FROM attendance_events WHERE created_at >= :t0 AND created_at < :t1"),
        {"t0": today_start, "t1": tomorrow},
    )
    present_today = r2.scalar() or 0

    r3 = await db.execute(text("SELECT COUNT(*) FROM students WHERE is_active = TRUE"))
    total_students = r3.scalar() or 0

    r4 = await db.execute(
        text("SELECT COUNT(*) FROM edge_nodes WHERE last_seen >= NOW() - INTERVAL '5 minutes'")
    )
    devices_online = r4.scalar() or 0

    return {
        "active_sessions": active_sessions,
        "present_today": present_today,
        "total_students": total_students,
        "devices_online": devices_online,
    }


@app.get("/api/v1/events")
async def events_live_feed(
    limit: int = Query(default=10, le=100),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Recent attendance events (live feed)."""
    result = await db.execute(
        text("""
            SELECT ae.id, ae.device_id, ae.room_id, ae.student_id,
                   COALESCE(s.name, ae.student_id) AS student_name,
                   ae.session_id, ae.confidence, ae.camera_id, ae.created_at
            FROM attendance_events ae
            LEFT JOIN students s ON ae.student_id = s.id
            ORDER BY ae.created_at DESC
            LIMIT :limit
        """),
        {"limit": limit},
    )
    return [dict(r) for r in result.mappings().all()]


# ═══════════════════════════════════════════════════════════════════════════════
#  Edge Node Heartbeat
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/v1/edge-nodes/{device_id}/heartbeat")
async def edge_heartbeat(
    device_id: str,
    request: Request,
    edge_key=Depends(verify_edge_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Edge node heartbeat — updates last_seen and performance metrics."""
    await db.execute(
        text("""
            UPDATE edge_nodes SET
                last_seen = NOW(),
                ip_address = :ip
            WHERE device_id = :did
        """),
        {
            "did": device_id,
            "ip": str(request.client.host) if request.client else None,
        },
    )
    await db.commit()
    return {"status": "ok"}
