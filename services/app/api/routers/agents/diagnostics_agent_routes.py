"""
Diagnostics Agent — REST API router.

Exposes infrastructure health, GPU status, and deep troubleshooting endpoints.
Long-running tasks are dispatched to a threadpool and tracked via the
`agent_jobs` DB table (persistent across server restarts).
All endpoints are restricted to superadmin only.
"""

import asyncio
import logging
import os
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.audit import write_audit_log
from app.ai.jobs import create_job, get_job, mark_completed, mark_failed, mark_running
from app.core.security import require_role
from app.core.database import get_db
from app.ai.tool_registry import check_tool_permission

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Diagnostics Agent"])


# ── Pydantic Schemas ──────────────────────────────────────────────────────────

class TroubleshootRequest(BaseModel):
    query: str
    service: str = "all"


class DiagTaskStatusResponse(BaseModel):
    task_id: str
    status: str
    result: str | None = None
    error: str | None = None


# ── Agent Executor Core ───────────────────────────────────────────────────────

from app.ai.agent.executor import _create_diagnostics_agent, run_diagnostics_task as _run_diag_task

# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/api/v1/agent/diagnose/health")
async def agent_diagnose_health(
    target: str = "all",
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Immediately run a health check across all system components."""
    check_tool_permission("diagnose_health", current_user["role"])
    from app.ai.tools.ops.health_check import HealthCheckTool

    t0 = time.monotonic()
    try:
        tool = HealthCheckTool()
        result = tool.forward(target=target)
        duration_ms = int((time.monotonic() - t0) * 1000)
        await write_audit_log(
            db,
            user_id=current_user["id"],
            role=current_user["role"],
            agent="diagnostics",
            tool_called="HealthCheckTool",
            args={"target": target},
            duration_ms=duration_ms,
            result_status="SUCCESS",
            result_summary=result[:500],
        )
        return {"status": "success", "report": result}
    except Exception as exc:
        raise HTTPException(500, f"Health check failed: {exc}")


@router.get("/api/v1/agent/diagnose/gpu")
async def agent_diagnose_gpu(
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Immediately check GPU/CUDA status via the agent."""
    check_tool_permission("diagnose_gpu", current_user["role"])
    prompt = "Check the GPU status using the troubleshooting tool (run nvidia-smi)."
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("HF_TOKEN", "")
    provider = "openai" if os.environ.get("OPENAI_API_KEY") else "huggingface"

    t0 = time.monotonic()
    try:
        agent = _create_diagnostics_agent(api_key=api_key, model_provider=provider)
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(None, agent.run, prompt)
        duration_ms = int((time.monotonic() - t0) * 1000)
        await write_audit_log(
            db,
            user_id=current_user["id"],
            role=current_user["role"],
            agent="diagnostics",
            tool_called="TroubleshootingTool",
            prompt=prompt,
            duration_ms=duration_ms,
            result_status="SUCCESS",
            result_summary=str(result),
        )
        return {"status": "success", "report": str(result)}
    except Exception as exc:
        raise HTTPException(500, f"GPU check failed: {exc}")


@router.post("/api/v1/agent/diagnose/troubleshoot", response_model=DiagTaskStatusResponse)
async def agent_troubleshoot(
    req: TroubleshootRequest,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Start an async deep troubleshooting session via the Agent."""
    check_tool_permission("diagnose_troubleshoot", current_user["role"])
    from app.core.config import settings

    prompt = f"Troubleshooting requested for service '{req.service}'. Query: {req.query}"
    job_id = await create_job(
        db,
        agent="diagnostics",
        prompt=prompt,
        created_by=current_user["id"],
    )

    loop = asyncio.get_running_loop()
    loop.run_in_executor(None, _run_diag_task, job_id, prompt, str(settings.database_url))
    return DiagTaskStatusResponse(task_id=job_id, status="QUEUED")


@router.get("/api/v1/agent/diagnose/task/{task_id}", response_model=DiagTaskStatusResponse)
async def get_diag_task_status(
    task_id: str,
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Poll the status of an async Diagnostic Agent task — reads from DB."""
    job = await get_job(db, task_id)
    if not job:
        raise HTTPException(404, f"Job {task_id} not found")

    return DiagTaskStatusResponse(
        task_id=task_id,
        status=job["status"],
        result=job.get("result_summary"),
        error=job.get("error_detail"),
    )


@router.get("/api/v1/agent/diagnose/task/{task_id}/stream")
async def stream_diag_task_status(
    task_id: str,
    current_user=Depends(require_role("superadmin")),
):
    """Stream the status of an async Diagnostics Agent task using Server-Sent Events (SSE)."""
    import json
    from fastapi.responses import StreamingResponse
    from app.core.database import async_session_factory
    from app.ai.jobs import get_job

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
