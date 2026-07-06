"""
Enrollment Operations Agent — REST API router.

Exposes structured endpoints that trigger the SmolAgents enrollment pipeline.
Long-running tasks are dispatched to a threadpool and tracked via the
`agent_jobs` DB table (persistent across server restarts).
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

router = APIRouter(tags=["Enrollment Agent"])


# ── Pydantic Schemas ──────────────────────────────────────────────────────────

class EnrollRequest(BaseModel):
    csv_path: str
    section: str
    prompt_addendum: str = ""
    idempotency_key: str | None = None   # Phase 2b: prevents double-enrollment on retry


class RetryRequest(BaseModel):
    section: str
    prompt_addendum: str = ""


class TaskStatusResponse(BaseModel):
    task_id: str
    status: str
    result: str | None = None
    error: str | None = None


# ── Agent Factory ─────────────────────────────────────────────────────────────

def _create_enrollment_agent(api_key=None, model_provider="local"):
    """Create the smolagents enrollment operations agent."""
    try:
        from smolagents import InferenceClientModel, OpenAIServerModel, ToolCallingAgent
    except ImportError:
        logger.error("smolagents not installed.")
        raise ValueError("Agent framework not installed")

    from app.ai.tools.enrollment.tools_enrollment import BatchEnrollStudentsTool, ImportCSVTool
    from app.ai.tools.face.tools_face import (
        AlignFaceTool,
        AssessPhotoQualityTool,
        DetectEnrollmentFaceTool,
        ExtractEmbeddingTool,
        GenerateAugmentationsTool,
        UpdateFAISSIndexTool,
        UploadPhotoTool,
    )
    from app.ai.tools.reporting.tools_reporting import GetEnrollmentStatusTool
    from app.ai.tools.reporting.tools_validation import ValidateCSVFormatTool, VerifyEnrollmentTool

    tools = [
        ImportCSVTool(),
        ValidateCSVFormatTool(),
        UploadPhotoTool(),
        DetectEnrollmentFaceTool(),
        AssessPhotoQualityTool(),
        AlignFaceTool(),
        ExtractEmbeddingTool(),
        GenerateAugmentationsTool(),
        UpdateFAISSIndexTool(),
        VerifyEnrollmentTool(),
        BatchEnrollStudentsTool(),
        GetEnrollmentStatusTool(),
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
        max_steps=15,
        instructions=(
            "You are the Student Enrollment Operations Agent for SmartClass. "
            "Orchestrate enrollment operations using your tools. "
            "Always explain your actions clearly and summarise the final results."
        ),
    )


# ── Background Worker ─────────────────────────────────────────────────────────

def _run_enrollment_task(job_id: str, prompt: str, db_url: str) -> None:
    """
    Synchronous function executed in a threadpool.
    Connects its own DB session (asyncio can't be used inside run_in_executor).
    """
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
                agent = _create_enrollment_agent(api_key=api_key, model_provider=provider)
                result = agent.run(task=prompt)
                duration_ms = int((time.monotonic() - t0) * 1000)

                await mark_completed(db, job_id, str(result))
                await write_audit_log(
                    db,
                    user_id=None,  # threadpool context — user resolved at dispatch
                    role="system",
                    agent="enrollment",
                    prompt=prompt,
                    duration_ms=duration_ms,
                    result_status="SUCCESS",
                    result_summary=str(result),
                    job_id=job_id,
                )
            except Exception as exc:
                duration_ms = int((time.monotonic() - t0) * 1000)
                logger.error("Enrollment agent task %s failed: %s", job_id, exc)
                await mark_failed(db, job_id, str(exc))
                await write_audit_log(
                    db,
                    user_id=None,
                    role="system",
                    agent="enrollment",
                    prompt=prompt,
                    duration_ms=duration_ms,
                    result_status="FAILED",
                    result_summary=str(exc),
                    job_id=job_id,
                )
        await engine.dispose()

    asyncio.run(_run())


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/api/v1/agent/enroll", response_model=TaskStatusResponse)
async def agent_enroll(
    req: EnrollRequest,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Start a bulk enrollment task via the Agent. Returns a task_id for polling."""
    check_tool_permission("enroll_batch", current_user["role"])
    from app.core.config import settings

    prompt = (
        f"Please run a bulk enrollment for section '{req.section}'. "
        f"The CSV file is located at '{req.csv_path}'. "
        f"Additional instructions: {req.prompt_addendum}"
    )

    job_id = await create_job(
        db,
        agent="enrollment",
        prompt=prompt,
        section=req.section,
        created_by=current_user["id"],
        idempotency_key=req.idempotency_key,
    )

    # Check if idempotency returned an existing non-FAILED job
    existing = await get_job(db, job_id)
    if existing and existing["status"] not in ("QUEUED",):
        return TaskStatusResponse(
            task_id=job_id,
            status=existing["status"],
            result=existing.get("result_summary"),
            error=existing.get("error_detail"),
        )

    # Dispatch to threadpool
    loop = asyncio.get_running_loop()
    loop.run_in_executor(
        None,
        _run_enrollment_task,
        job_id,
        prompt,
        str(settings.database_url),
    )
    return TaskStatusResponse(task_id=job_id, status="QUEUED")


@router.post("/api/v1/agent/retry", response_model=TaskStatusResponse)
async def agent_retry(
    req: RetryRequest,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Start a retry task for failed enrollments via the Agent."""
    check_tool_permission("retry_enrollment", current_user["role"])
    from app.core.config import settings

    prompt = (
        f"Please find and retry any failed enrollments for section '{req.section}'. "
        f"Additional instructions: {req.prompt_addendum}"
    )
    job_id = await create_job(
        db,
        agent="enrollment_retry",
        prompt=prompt,
        section=req.section,
        created_by=current_user["id"],
    )

    loop = asyncio.get_running_loop()
    loop.run_in_executor(None, _run_enrollment_task, job_id, prompt, str(settings.database_url))
    return TaskStatusResponse(task_id=job_id, status="QUEUED")


@router.get("/api/v1/agent/task/{task_id}", response_model=TaskStatusResponse)
async def get_agent_task_status(
    task_id: str,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Poll the status of an async Agent job — reads from DB, survives restarts."""
    job = await get_job(db, task_id)
    if not job:
        raise HTTPException(404, f"Job {task_id} not found")

    return TaskStatusResponse(
        task_id=task_id,
        status=job["status"],
        result=job.get("result_summary"),
        error=job.get("error_detail"),
    )


@router.get("/api/v1/agent/enroll-status")
async def agent_get_enroll_status(
    section: str,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Quickly ask the agent for the current enrollment statistics."""
    check_tool_permission("enrollment_status", current_user["role"])
    prompt = f"Get the current enrollment status/statistics for section '{section}'."
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("HF_TOKEN", "")
    provider = "openai" if os.environ.get("OPENAI_API_KEY") else "huggingface"

    t0 = time.monotonic()
    try:
        agent = _create_enrollment_agent(api_key=api_key, model_provider=provider)
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(None, agent.run, prompt)
        duration_ms = int((time.monotonic() - t0) * 1000)

        await write_audit_log(
            db,
            user_id=current_user["id"],
            role=current_user["role"],
            agent="enrollment",
            tool_called="GetEnrollmentStatusTool",
            prompt=prompt,
            duration_ms=duration_ms,
            result_status="SUCCESS",
            result_summary=str(result),
        )
        return {"section": section, "agent_response": str(result)}
    except Exception as exc:
        raise HTTPException(500, f"Agent failed: {exc}")
