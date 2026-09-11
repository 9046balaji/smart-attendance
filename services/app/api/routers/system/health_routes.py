"""
System Health — detailed health check endpoint.

GET /api/v1/health/detailed
Checks: DB, Redis, FAISS index file, active model registry entries.
Returns structured JSON suitable for monitoring dashboards.
"""

import logging
import os
import time
from pathlib import Path

from app.core.database import get_db
from app.core.security import require_role
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])

DEFAULT_INDEX_PATH = os.environ.get("FAISS_INDEX_PATH", "data/faiss_index.bin")


@router.get("/api/v1/health/detailed")
async def detailed_health(
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """
    Detailed system health report.
    Checks database, Redis, FAISS index file, and model registry.
    """
    report = {}
    overall = "healthy"

    # ── Database ──────────────────────────────────────────────────────────────
    t0 = time.monotonic()
    try:
        await db.execute(text("SELECT 1"))
        report["database"] = {
            "status": "ok",
            "latency_ms": round((time.monotonic() - t0) * 1000, 1),
        }
    except Exception as exc:
        report["database"] = {"status": "error", "detail": str(exc)}
        overall = "degraded"

    # ── Redis ─────────────────────────────────────────────────────────────────
    try:
        import redis as redis_lib
        redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379")
        r = redis_lib.from_url(redis_url, socket_timeout=2)
        t0 = time.monotonic()
        r.ping()
        report["redis"] = {
            "status": "ok",
            "latency_ms": round((time.monotonic() - t0) * 1000, 1),
        }
    except Exception as exc:
        report["redis"] = {"status": "error", "detail": str(exc)}
        overall = "degraded"

    # ── FAISS Index ───────────────────────────────────────────────────────────
    faiss_path = Path(DEFAULT_INDEX_PATH)
    if faiss_path.exists():
        report["faiss_index"] = {
            "status": "ok",
            "path": str(faiss_path),
            "size_mb": round(faiss_path.stat().st_size / (1024 * 1024), 2),
        }
    else:
        report["faiss_index"] = {"status": "missing", "path": str(faiss_path)}
        overall = "degraded"

    # ── Model Registry ────────────────────────────────────────────────────────
    try:
        result = await db.execute(
            text(
                "SELECT model_name, version, model_type, is_active "
                "FROM model_registry WHERE is_active = TRUE ORDER BY model_name"
            )
        )
        models = [dict(r) for r in result.mappings()]
        report["model_registry"] = {"status": "ok", "active_models": models}
    except Exception as exc:
        report["model_registry"] = {"status": "error", "detail": str(exc)}

    # ── Resident ML models (in-process) ───────────────────────────────────────
    # Distinct from "model_registry" above, which is the database table of
    # approved model versions. This reports what THIS worker currently holds in
    # memory, so an operator can see whether a model is loaded, borrowed, or has
    # been evicted for being idle. Reads counters only — never triggers a load.
    #
    # Note this is per-worker: with uvicorn --workers 4 the request is answered
    # by whichever worker received it, so repeated calls can legitimately differ.
    try:
        from app.core.model_registry import registry as _resident

        report["resident_models"] = {"status": "ok", "models": _resident.stats()}
    except Exception as exc:
        report["resident_models"] = {"status": "error", "detail": str(exc)}

    # ── Edge Nodes ────────────────────────────────────────────────────────────
    try:
        result = await db.execute(
            text(
                "SELECT COUNT(*) as total, "
                "SUM(CASE WHEN is_active THEN 1 ELSE 0 END) as active "
                "FROM edge_nodes"
            )
        )
        row = result.mappings().first()
        report["edge_nodes"] = {
            "status": "ok",
            "total": int(row["total"] or 0),
            "active": int(row["active"] or 0),
        }
    except Exception as exc:
        report["edge_nodes"] = {"status": "error", "detail": str(exc)}

    return {"overall": overall, "checks": report}
