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

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import (
    require_role,
)
from .config import settings
from .database import engine, get_db
from .rate_limiter import limiter
from .redis_consumer import start_redis_consumer, stop_redis_consumer
from .routers.audit_routes import router as audit_router
from .routers.auth_routes import router as auth_router
from .routers.dashboard_routes import router as dashboard_router
from .routers.filters import router as filters_router
from .routers.frontend_integration import router as frontend_integration_router
from .routers.legacy_summary import router as legacy_summary_router
from .routers.section_attendance_routes import router as section_attendance_router
from .routers.section_enrollment_routes import router as section_enrollment_router
from .routers.sessions_routes import router as sessions_router
from .routers.student_enrollment_routes import router as student_enrollment_router
from .routers.student_portal_routes import router as student_portal_router
from .routers.system_ops import router as system_ops_router
from .routers.timetable_routes import router as timetable_router
from .routers.webhook_routes import router as webhook_router
from .routers.agent_routes import router as agent_router
from .routers.enrollment_agent_routes import router as enrollment_agent_router
from .routers.diagnostics_agent_routes import router as diagnostics_agent_router
from .routers.faiss_agent_routes import router as faiss_agent_router
from .routers.health_routes import router as health_router
from .routers.compliance_routes import router as compliance_router
from .routes_mooc import router as mooc_router
from .routes_phase2 import router as phase2_router
from .routes_v2 import router as phase1_router
from .runtime import close_redis
from .schemas import (
    DeviceOut,
)
from .timetable import session_scheduler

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
    # M-4 fix: preload enrollment ML models before serving requests to avoid
    # blocking the asyncio event loop (1-5 seconds) on the first enrollment request.
    try:
        from .enrollment_sections.enrollment import preload_models

        await asyncio.to_thread(preload_models)
    except Exception as _preload_exc:
        logger.warning("Enrollment model preload skipped (non-fatal): %s", _preload_exc)

    # Q-1 fix: start section FAISS subscriber so section indices rebuild immediately
    # when enrollment.py publishes a new enrollment to the 'faiss_update' channel.
    try:
        from .section_faiss import subscribe_to_faiss_updates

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
app.include_router(student_enrollment_router)
app.include_router(dashboard_router)
app.include_router(timetable_router)
app.include_router(filters_router)
app.include_router(frontend_integration_router)
app.include_router(legacy_summary_router)
app.include_router(system_ops_router)
app.include_router(auth_router)
app.include_router(student_portal_router)
app.include_router(audit_router)
app.include_router(webhook_router)
app.include_router(sessions_router)
app.include_router(agent_router)
app.include_router(enrollment_agent_router)
app.include_router(diagnostics_agent_router)
app.include_router(faiss_agent_router)
app.include_router(health_router)
app.include_router(compliance_router)

# ── Section-scoped routes ────────────────────────────────────────────────────
app.include_router(section_enrollment_router)
app.include_router(section_attendance_router)

# ── Rate limiter (slowapi) ───────────────────────────────────────────────────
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
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        text(
            "SELECT device_id, room_id, building, floor, last_seen, is_active FROM edge_nodes ORDER BY room_id"
        )
    )
    return [DeviceOut(**dict(r)) for r in result.mappings().all()]
