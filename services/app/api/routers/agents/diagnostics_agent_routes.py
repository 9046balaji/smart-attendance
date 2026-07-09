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


# ── Agent Factory ─────────────────────────────────────────────────────────────

def _create_diagnostics_agent(api_key=None, model_provider="local", step_callbacks=None):
    """Create the smolagents diagnostics operations agent."""
    try:
        from smolagents import InferenceClientModel, OpenAIServerModel, ToolCallingAgent
    except ImportError:
        logger.error("smolagents not installed.")
        raise ValueError("Agent framework not installed")

    from app.ai.tools.ops.docker_compose import DockerComposeTool
    from app.ai.tools.ops.health_check import HealthCheckTool
    from app.ai.tools.ops.troubleshooting import TroubleshootingTool
    from app.ai.tools.ops.edge_metrics import EdgeNodeMetricsTool
    from app.ai.tools.ops.prometheus import PrometheusQueryTool
    from app.ai.tools.ops.database import DatabaseMigrationTool
    from app.ai.tools.ops.environment import EnvironmentConfigTool
    from app.ai.tools.ops.cicd_pipeline import CICDPipelineTool

    tools = [
        HealthCheckTool(),
        DockerComposeTool(),
        TroubleshootingTool(),
        EdgeNodeMetricsTool(),
        PrometheusQueryTool(),
        DatabaseMigrationTool(),
        EnvironmentConfigTool(),
        CICDPipelineTool(),
    ]

    if model_provider == "openai" and api_key:
        model = OpenAIServerModel(model_id="gpt-4o", api_key=api_key)
    else:
        model = InferenceClientModel(
            model_id="Qwen/Qwen2.5-72B-Instruct",
            token=api_key or os.environ.get("HF_TOKEN"),
        )

    return ToolCallingAgent(
        tools=tools,
        model=model,
        max_steps=10,
        step_callbacks=step_callbacks,
        instructions=(
            "You are the System Diagnostics and Infrastructure Agent for SmartClass. "
            "Troubleshoot issues, read logs, check docker containers, query Prometheus metrics, "
            "validate environment config, and assess system health. "
            "Always summarise your findings clearly to the system administrator."
        ),
    )


# ── Background Worker ─────────────────────────────────────────────────────────

def _run_diag_task(job_id: str, prompt: str, db_url: str) -> None:
    """Synchronous function executed in a threadpool with its own async loop."""
    import asyncio

    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_async_engine(db_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _run():
        async with async_session() as db:
            await mark_running(db, job_id)
            t0 = time.monotonic()
            try:
                api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("HF_TOKEN", "")
                provider = "openai" if os.environ.get("OPENAI_API_KEY") else "huggingface"
                from app.ai.callbacks import create_agent_step_callback
                cb = create_agent_step_callback(job_id, db_url, "diagnostics")
                agent = _create_diagnostics_agent(
                    api_key=api_key, model_provider=provider, step_callbacks=[cb]
                )
                result = agent.run(task=prompt)
                duration_ms = int((time.monotonic() - t0) * 1000)

                await mark_completed(db, job_id, str(result))
                await write_audit_log(
                    db,
                    user_id=None,
                    role="system",
                    agent="diagnostics",
                    prompt=prompt,
                    duration_ms=duration_ms,
                    result_status="SUCCESS",
                    result_summary=str(result),
                    job_id=job_id,
                )
            except Exception as exc:
                duration_ms = int((time.monotonic() - t0) * 1000)
                logger.error("Diagnostics agent task %s failed: %s", job_id, exc)
                await mark_failed(db, job_id, str(exc))
                await write_audit_log(
                    db,
                    user_id=None,
                    role="system",
                    agent="diagnostics",
                    prompt=prompt,
                    duration_ms=duration_ms,
                    result_status="FAILED",
                    result_summary=str(exc),
                    job_id=job_id,
                )
    # Use a fresh dedicated event loop for this thread
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_run())
    finally:
        loop.close()
        asyncio.set_event_loop(None)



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

            await asyncio.sleep(1.5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
