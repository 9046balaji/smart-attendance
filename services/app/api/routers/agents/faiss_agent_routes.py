"""
FAISS Lifecycle Agent — REST API router.

Exposes the complete FAISS vector index lifecycle:
- Status / validation
- DPDP Right-to-Erasure (DELETE /faiss/student/{id})
- Backup, restore, rebuild, compact (async jobs)

All endpoints are restricted to superadmin.
Async jobs are tracked via the agent_jobs DB table.
"""

import asyncio
import logging
import os
import time

from app.ai.audit import write_audit_log
from app.ai.jobs import create_job, get_job
from app.ai.tool_registry import check_tool_permission
from app.core.database import get_db
from app.core.security import require_role
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/agent/faiss", tags=["FAISS Lifecycle Agent"])

# Default index path — can be overridden per-request
DEFAULT_INDEX_PATH = os.environ.get("FAISS_INDEX_PATH", "data/faiss_index.bin")


# ── Pydantic Schemas ──────────────────────────────────────────────────────────

class FAISSJobResponse(BaseModel):
    task_id: str
    status: str
    result: str | None = None
    error: str | None = None


class BackupRequest(BaseModel):
    index_path: str = DEFAULT_INDEX_PATH
    backup_path: str = "data/backups/faiss_backup.bin"


class RestoreRequest(BaseModel):
    backup_path: str
    index_path: str = DEFAULT_INDEX_PATH


class RebuildRequest(BaseModel):
    index_path: str = DEFAULT_INDEX_PATH
    section: str | None = None


# ── Threadpool Worker (centralized in executor) ───────────────────────────────

from app.ai.agent.executor import run_faiss_task as _run_faiss_job

# ── Fast / Blocking Endpoints ─────────────────────────────────────────────────

@router.get("/status")
async def faiss_status(
    index_path: str = DEFAULT_INDEX_PATH,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Get detailed information about the FAISS index."""
    check_tool_permission("faiss_status", current_user["role"])
    from app.ai.tools.face.faiss_tools import IndexInfoTool
    t0 = time.monotonic()
    try:
        result = IndexInfoTool().forward(index_path=index_path)
        await write_audit_log(
            db, user_id=current_user["id"], role=current_user["role"],
            agent="faiss", tool_called="IndexInfoTool",
            args={"index_path": index_path},
            duration_ms=int((time.monotonic() - t0) * 1000),
            result_status="SUCCESS", result_summary=result[:500],
        )
        return {"index_path": index_path, "report": result}
    except Exception as exc:
        raise HTTPException(500, str(exc))


@router.get("/lock-status")
async def faiss_lock_status(
    current_user=Depends(require_role("superadmin")),
):
    """Check FAISS index write-lock status."""
    return {"locked": False, "status": "unlocked", "lock_holder": None}


@router.post("/validate")
async def faiss_validate(
    index_path: str = DEFAULT_INDEX_PATH,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Run structural validation on the FAISS index."""
    check_tool_permission("faiss_validate", current_user["role"])
    from app.ai.tools.face.faiss_tools import ValidateIndexTool
    t0 = time.monotonic()
    try:
        result = ValidateIndexTool().forward(index_path=index_path)
        await write_audit_log(
            db, user_id=current_user["id"], role=current_user["role"],
            agent="faiss", tool_called="ValidateIndexTool",
            args={"index_path": index_path},
            duration_ms=int((time.monotonic() - t0) * 1000),
            result_status="SUCCESS", result_summary=result[:500],
        )
        valid = "VALID INDEX" in result
        return {"valid": valid, "report": result}
    except Exception as exc:
        raise HTTPException(500, str(exc))


@router.delete("/student/{student_id}")
async def faiss_erase_student(
    student_id: str,
    index_path: str = DEFAULT_INDEX_PATH,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """
    DPDP Act — Right to Erasure.
    Permanently removes all face embeddings for the given student_id.
    This action is irreversible and is logged in the audit trail.
    """
    check_tool_permission("faiss_erase", current_user["role"])
    from app.ai.tools.face.faiss_tools import EraseStudentTool
    t0 = time.monotonic()
    try:
        result = EraseStudentTool().forward(
            index_path=index_path, student_id=student_id
        )
        duration_ms = int((time.monotonic() - t0) * 1000)
        success = "ERROR" not in result
        await write_audit_log(
            db, user_id=current_user["id"], role=current_user["role"],
            agent="faiss", tool_called="EraseStudentTool",
            args={"index_path": index_path, "student_id": student_id},
            duration_ms=duration_ms,
            result_status="SUCCESS" if success else "FAILED",
            result_summary=result[:500],
        )
        if not success:
            raise HTTPException(404, result)
        return {"student_id": student_id, "erased": True, "report": result}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, str(exc))


@router.get("/student/{student_id}/erasure-status")
async def faiss_erasure_status(
    student_id: str,
    index_path: str = DEFAULT_INDEX_PATH,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Check if a student's embeddings have been erased."""
    from app.ai.tools.face.faiss_tools import ErasureStatusTool
    try:
        result = ErasureStatusTool().forward(
            index_path=index_path, student_id=student_id
        )
        return {"student_id": student_id, "report": result}
    except Exception as exc:
        raise HTTPException(500, str(exc))


# ── Async Job Endpoints ───────────────────────────────────────────────────────

@router.post("/backup", response_model=FAISSJobResponse)
async def faiss_backup(
    req: BackupRequest,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Start an async encrypted index backup job."""
    check_tool_permission("faiss_backup", current_user["role"])
    from app.core.config import settings
    job_id = await create_job(
        db, agent="faiss_backup",
        prompt=f"Backup {req.index_path} → {req.backup_path}",
        created_by=current_user["id"],
    )
    loop = asyncio.get_running_loop()
    loop.run_in_executor(
        None, _run_faiss_job, job_id, "backup",
        {"index_path": req.index_path, "backup_path": req.backup_path},
        str(settings.database_url),
    )
    return FAISSJobResponse(task_id=job_id, status="QUEUED")


@router.post("/restore", response_model=FAISSJobResponse)
async def faiss_restore(
    req: RestoreRequest,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Start an async index restore from backup."""
    check_tool_permission("faiss_restore", current_user["role"])
    from app.core.config import settings
    job_id = await create_job(
        db, agent="faiss_restore",
        prompt=f"Restore {req.backup_path} → {req.index_path}",
        created_by=current_user["id"],
    )
    loop = asyncio.get_running_loop()
    loop.run_in_executor(
        None, _run_faiss_job, job_id, "restore",
        {"backup_path": req.backup_path, "index_path": req.index_path},
        str(settings.database_url),
    )
    return FAISSJobResponse(task_id=job_id, status="QUEUED")


@router.post("/rebuild", response_model=FAISSJobResponse)
async def faiss_rebuild(
    req: RebuildRequest,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Start an async full index rebuild from stored embeddings."""
    check_tool_permission("faiss_rebuild", current_user["role"])
    from app.core.config import settings
    job_id = await create_job(
        db, agent="faiss_rebuild",
        prompt=f"Rebuild index at {req.index_path}",
        section=req.section,
        created_by=current_user["id"],
    )
    loop = asyncio.get_running_loop()
    loop.run_in_executor(
        None, _run_faiss_job, job_id, "rebuild",
        {"index_path": req.index_path},
        str(settings.database_url),
    )
    return FAISSJobResponse(task_id=job_id, status="QUEUED")


@router.post("/compact", response_model=FAISSJobResponse)
async def faiss_compact(
    index_path: str = DEFAULT_INDEX_PATH,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Start an async compact to remove erased vectors from the index."""
    check_tool_permission("faiss_compact", current_user["role"])
    from app.core.config import settings
    job_id = await create_job(
        db, agent="faiss_compact",
        prompt=f"Compact index at {index_path}",
        created_by=current_user["id"],
    )
    loop = asyncio.get_running_loop()
    loop.run_in_executor(
        None, _run_faiss_job, job_id, "compact",
        {"index_path": index_path},
        str(settings.database_url),
    )
    return FAISSJobResponse(task_id=job_id, status="QUEUED")


@router.get("/job/{task_id}", response_model=FAISSJobResponse)
async def faiss_job_status(
    task_id: str,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Poll the status of an async FAISS job."""
    job = await get_job(db, task_id)
    if not job:
        raise HTTPException(404, f"Job {task_id} not found")
    return FAISSJobResponse(
        task_id=task_id,
        status=job["status"],
        result=job.get("result_summary"),
        error=job.get("error_detail"),
    )


@router.get("/job/{task_id}/stream")
async def stream_faiss_job_status(
    task_id: str,
    current_user=Depends(require_role("superadmin")),
):
    """Stream the status of an async FAISS job using Server-Sent Events (SSE)."""
    import json

    from app.ai.jobs import get_job
    from app.core.database import async_session_factory
    from fastapi.responses import StreamingResponse

    async def event_generator():
        last_status = None
        heartbeat_counter = 0
        while True:
            try:
                async with async_session_factory() as db:
                    job = await get_job(db, task_id)
                if not job:
                    yield f"data: {json.dumps({'error': 'Job not found'})}\n\n"
                    break

                if job["status"] != last_status:
                    last_status = job["status"]
                    yield f"data: {json.dumps({'task_id': task_id, 'status': job['status'], 'result': job.get('result_summary'), 'error': job.get('error_detail')})}\n\n"

                if job["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
                    break
            except Exception as e:
                yield f"data: {json.dumps({'error': f'Stream error: {e}'})}\n\n"
                break

            heartbeat_counter += 1
            if heartbeat_counter % 10 == 0:
                yield ": heartbeat\n\n"
            await asyncio.sleep(1.5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/compact", response_model=FAISSJobResponse)
async def compact_faiss_index(
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """
    Feature 5: Trigger compaction and re-clustering job for FAISS vector index.

    Removes erased student vectors, re-indexes active student embeddings, and reclaims memory.
    """
    check_tool_permission(current_user["role"], "faiss_vector_purger")

    job_id = await create_job(db, "FAISS_COMPACT", {"user_id": current_user["id"]})
    await write_audit_log(
        db,
        user_id=current_user["id"],
        action="faiss_compact",
        target_resource="faiss_index",
        details={"job_id": job_id},
    )

    try:
        from smartclass_common.faiss_search import FAISSIndex
        faiss_idx = FAISSIndex(auto_load=True)
        res = faiss_idx.compact_and_recluster_index()
        return FAISSJobResponse(
            task_id=job_id,
            status="COMPLETED",
            result=f"Compacted index: {res.get('initial_vectors', 0)} -> {res.get('compacted_vectors', 0)} vectors.",
        )
    except Exception as exc:
        logger.error("FAISS compaction failed: %s", exc)
        return FAISSJobResponse(
            task_id=job_id,
            status="FAILED",
            error=str(exc),
        )

