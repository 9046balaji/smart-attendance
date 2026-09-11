"""
SmartClass Central Server — FastAPI Backend

Receives attendance events from edge nodes via HTTP webhook and Redis Streams,
stores in PostgreSQL, provides REST API for querying, XLSX reports, and
manual attendance overrides.
"""

import asyncio
import importlib
import logging
from contextlib import asynccontextmanager

from app.api.routers.agents.agent_routes import router as agent_router
from app.api.routers.agents.diagnostics_agent_routes import router as diagnostics_agent_router
from app.api.routers.agents.enrollment_agent_routes import router as enrollment_agent_router
from app.api.routers.agents.faiss_agent_routes import router as faiss_agent_router
from app.api.routers.agents.langgraph_router import router as langgraph_router
from app.api.routers.attendance.legacy_summary import router as legacy_summary_router
from app.api.routers.admin.grievance_routes import router as grievance_router
from app.api.routers.admin.exam_console_routes import router as exam_console_router
from app.api.routers.admin.timetable_author_routes import router as timetable_author_router
from app.api.routers.admin.campus_config_routes import router as campus_config_router
from app.api.routers.admin.curriculum_routes import router as curriculum_router
from app.api.routers.admin.sabbatical_routes import router as sabbatical_router
from app.api.routers.admin.library_gating_routes import router as library_gating_router
from app.api.routers.admin.placement_routes import router as placement_router
from app.api.routers.admin.hostel_routes import router as hostel_router
from app.api.routers.admin.report_routes import router as report_router
from app.api.routers.admin.faculty_workload_routes import router as faculty_workload_router
from app.api.routers.attendance.phase2_routes import router as phase2_router
from app.api.routers.attendance.section_attendance_routes import router as section_attendance_router
from app.api.routers.attendance.v2_routes import router as phase1_router
from app.api.routers.attendance.realtime_ws import router as realtime_ws_router
from app.api.routers.attendance.webhook_routes import router as webhook_router
from app.api.routers.auth.audit_routes import router as audit_router
from app.api.routers.auth.auth_routes import router as auth_router
from app.api.routers.auth.compliance_routes import router as compliance_router
from app.api.routers.enrollment.enrollment_requests_routes import (
    router as enrollment_requests_router,
)
from app.api.routers.enrollment.section_enrollment_routes import router as section_enrollment_router
from app.api.routers.enrollment.student_enrollment_routes import router as student_enrollment_router
from app.api.routers.student_portal.mooc_routes import router as mooc_router
from app.api.routers.student_portal.parent_portal_routes import router as parent_portal_router
from app.api.routers.student_portal.student_portal_routes import router as student_portal_router
from app.api.routers.system.dashboard_routes import router as dashboard_router
from app.api.routers.system.filters import router as filters_router
from app.api.routers.system.frontend_integration import router as frontend_integration_router
from app.api.routers.system.health_routes import router as health_router
from app.api.routers.system.notifications import router as notifications_router
from app.api.routers.system.system_ops import router as system_ops_router
from app.api.routers.timetable.sessions_routes import router as sessions_router
from app.api.routers.timetable.timetable_routes import router as timetable_router
from app.core.config import settings
from app.core.database import engine, get_db
from app.core.rate_limiter import limiter
from app.core.runtime import close_redis
from app.core.security import (
    require_role,
)
from app.models.schemas import (
    DeviceOut,
)
from app.services.timetable.timetable import session_scheduler
from app.workers.redis_consumer import start_redis_consumer, stop_redis_consumer
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

try:
    Instrumentator = importlib.import_module(
        "prometheus_fastapi_instrumentator"
    ).Instrumentator
except Exception:  # pragma: no cover - fallback for local envs without deps
    Instrumentator = None

# ── Lifespan ─────────────────────────────────────────────────────────────────

_consumer_task: asyncio.Task | None = None
_scheduler_task: asyncio.Task | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _consumer_task, _scheduler_task
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger.info("Starting SmartClass Central Server…")
    
    # Initialize student portal database tables
    try:
        from app.api.routers.student_portal.student_portal_routes import init_student_portal_db
        from app.core.database import async_session_factory
        async with async_session_factory() as db:
            await init_student_portal_db(db)
            logger.info("Student portal database tables initialized.")
    except Exception as db_init_exc:
        logger.error("Failed to initialize student portal database tables: %s", db_init_exc)

    # M-4 fix: preload enrollment ML models before serving requests to avoid
    # blocking the asyncio event loop (1-5 seconds) on the first enrollment request.
    #
    # Now opt-in. This ran unconditionally in every uvicorn worker, and each one
    # costs ~475 MB resident — measured in the container: 142 MB after imports,
    # 617 MB after preload_models(). With --workers 4 that is ~1.9 GB against a
    # 2 GiB limit, leaving the API permanently at ~96% of its ceiling to hold a
    # model that only photo enrollment uses.
    #
    # The event loop is still protected: the two enrollment entry points now
    # load through asyncio.to_thread on first use, so the cost is paid once, in
    # a thread, and only by a worker that actually receives an enrollment.
    if settings.PRELOAD_ENROLLMENT_MODELS:
        try:
            from app.services.enrollment.enrollment import preload_models

            await asyncio.to_thread(preload_models)
        except Exception as _preload_exc:
            logger.warning("Enrollment model preload skipped (non-fatal): %s", _preload_exc)

    # Q-1 fix: start section FAISS subscriber so section indices rebuild immediately
    # when enrollment.py publishes a new enrollment to the 'faiss_update' channel.
    try:
        from app.services.faiss.section_faiss import subscribe_to_faiss_updates

        subscribe_to_faiss_updates(settings.redis_url)
    except Exception as _sub_exc:
        logger.warning(
            "Section FAISS subscriber start failed (non-fatal): %s", _sub_exc
        )

    if not settings.DISABLE_BUILTIN_WORKER:
        _consumer_task = asyncio.create_task(start_redis_consumer())
    _scheduler_task = asyncio.create_task(session_scheduler())
    yield
    if not settings.DISABLE_BUILTIN_WORKER:
        await stop_redis_consumer()
    if _consumer_task:
        _consumer_task.cancel()
    if _scheduler_task:
        _scheduler_task.cancel()
    await close_redis()
    await engine.dispose()
    # Stop the eviction reaper and drop any resident ML sessions. Without this a
    # reload leaves the old process holding several hundred MB until the OS
    # reaps it.
    from app.core.model_registry import registry as _model_registry

    _model_registry.shutdown()
    logger.info("Server shut down.")


app = FastAPI(
    title="SmartClass Central Server",
    version="2.1.0",
    description="Central attendance aggregation server for SmartClass edge nodes",
    lifespan=lifespan,
    docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
    openapi_url="/openapi.json" if settings.ENVIRONMENT != "production" else None,
)

if Instrumentator:
    Instrumentator().instrument(app).expose(
        app, include_in_schema=False, should_gzip=True
    )

# ── Phase 1 VFSTR routes ────────────────────────────────────────────────────
app.include_router(phase1_router, tags=["Phase 1 — VFSTR"])

# ── Phase 2 Attendance Engine & MOOC routes ─────────────────────────────────
app.include_router(phase2_router)
app.include_router(mooc_router)
app.include_router(dashboard_router)
app.include_router(timetable_router)
app.include_router(filters_router)
app.include_router(frontend_integration_router)
app.include_router(legacy_summary_router)
app.include_router(system_ops_router)
app.include_router(auth_router)
app.include_router(student_portal_router)
app.include_router(parent_portal_router)
app.include_router(audit_router)
app.include_router(webhook_router)
app.include_router(realtime_ws_router)
app.include_router(sessions_router)
app.include_router(agent_router)
app.include_router(enrollment_agent_router)
app.include_router(diagnostics_agent_router)
app.include_router(faiss_agent_router)
# B-5 fix: frontend calls /api/v1/faiss/* — add alias so both prefixes are served
app.include_router(faiss_agent_router, prefix="/api/v1/faiss", tags=["FAISS Lifecycle Agent (alias)"], include_in_schema=False)
app.include_router(langgraph_router)

app.include_router(health_router)
app.include_router(compliance_router)
app.include_router(notifications_router)
app.include_router(grievance_router)
app.include_router(exam_console_router)
app.include_router(timetable_author_router)
app.include_router(campus_config_router)
app.include_router(curriculum_router)
app.include_router(sabbatical_router)
app.include_router(library_gating_router)
app.include_router(placement_router)
app.include_router(hostel_router)
app.include_router(report_router)
app.include_router(faculty_workload_router)

# ── Section-scoped routes ────────────────────────────────────────────────────
app.include_router(section_enrollment_router)
app.include_router(student_enrollment_router)
app.include_router(enrollment_requests_router)
app.include_router(section_attendance_router)

# ── Rate limiter (slowapi) ───────────────────────────────────────────────────
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ── CORS — configured origins only ──────────────────────────────────────────
# Outside development the catch-all origin regex is dropped: reflecting every
# origin while allowing credentials lets any site issue authenticated requests.
_cors_kwargs: dict = {
    "allow_origins": settings.CORS_ORIGINS,
    "allow_credentials": True,
    "allow_methods": ["*"],
    "allow_headers": ["*"],
}
if settings.ENVIRONMENT == "development":
    _cors_kwargs["allow_origin_regex"] = r"https?://(localhost|127\.0\.0\.1)(:\d+)?"

app.add_middleware(CORSMiddleware, **_cors_kwargs)


# ── Security headers ────────────────────────────────────────────────────────
@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Cache-Control"] = "no-store"
    # NOTE: Do NOT set Permissions-Policy, Content-Security-Policy or
    # Strict-Transport-Security on API responses.
    # Permissions-Policy: Chrome 87+ applies it from same-origin fetch responses
    #   to the page context — "camera=()" would permanently block the camera.
    # Content-Security-Policy on API responses is ignored by the page context but
    #   'default-src none' would break any API response rendered as HTML.
    # Strict-Transport-Security on HTTP causes forced-HTTPS redirect on next visit.
    # These headers belong on the HTML document (nginx), not the API.
    return response


# ═══════════════════════════════════════════════════════════════════════════════
#  Edge devices
# ═══════════════════════════════════════════════════════════════════════════════


@app.get("/api/v1/devices", response_model=list[DeviceOut])
async def list_devices(
    # The frontend shell polls this on every page, so refusing `viewer` here
    # produced a 403 toast on all six pages that role can open — which is what
    # made the app look like nothing was loading. Device rows are operational
    # health (status, firmware, heartbeat) and carry no student PII, so
    # read-only access is safe. Device *writes* remain admin-only.
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        text(
            "SELECT device_id, room_id, NULL AS building, NULL AS floor, last_seen, is_active FROM edge_nodes ORDER BY room_id"
        )
    )
    return [DeviceOut(**dict(r)) for r in result.mappings().all()]

