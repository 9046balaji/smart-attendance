import os
import time
import logging
import asyncio

logger = logging.getLogger(__name__)

# ── Agent Instantiation Factories ─────────────────────────────────────────────

def _create_enrollment_agent(api_key=None, model_provider="local", step_callbacks=None):
    """Create the smolagents enrollment operations agent."""
    try:
        from smolagents import ToolCallingAgent
    except ImportError:
        logger.error("smolagents not installed.")
        raise ValueError("Agent framework not installed")

    from app.ai.models import get_llm_model
    from app.ai.prompts import ENROLLMENT_AGENT_INSTRUCTIONS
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

    model = get_llm_model(model_provider, api_key, is_vision=False)

    return ToolCallingAgent(
        tools=tools,
        model=model,
        max_steps=15,
        step_callbacks=step_callbacks,
        instructions=ENROLLMENT_AGENT_INSTRUCTIONS,
    )


def _create_diagnostics_agent(api_key=None, model_provider="local", step_callbacks=None):
    """Create the smolagents diagnostics operations agent."""
    try:
        from smolagents import ToolCallingAgent
    except ImportError:
        logger.error("smolagents not installed.")
        raise ValueError("Agent framework not installed")

    from app.ai.models import get_llm_model
    from app.ai.prompts import DIAGNOSTICS_AGENT_INSTRUCTIONS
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

    model = get_llm_model(model_provider, api_key, is_vision=False)

    return ToolCallingAgent(
        tools=tools,
        model=model,
        max_steps=10,
        step_callbacks=step_callbacks,
        instructions=DIAGNOSTICS_AGENT_INSTRUCTIONS,
    )


def _create_quality_agent(api_key=None, model_provider="local"):
    """Create the smolagents quality agent."""
    try:
        from smolagents import ToolCallingAgent
    except ImportError:
        logger.error("smolagents not installed.")
        raise ValueError("Agent framework not installed")

    from app.ai.models import get_llm_model
    from app.ai.prompts import PHOTO_QUALITY_AGENT_INSTRUCTIONS
    from app.ai.tools.reporting.quality_tools import (
        BlurDetectionTool,
        BrightnessCheckTool,
        FaceDetectionTool,
        ImageResolutionTool,
        OcclusionCheckTool,
        PoseEstimationTool,
    )

    tools = [
        FaceDetectionTool(),
        BlurDetectionTool(),
        BrightnessCheckTool(),
        PoseEstimationTool(),
        OcclusionCheckTool(),
        ImageResolutionTool(),
    ]

    model = get_llm_model(model_provider, api_key, is_vision=True)

    return ToolCallingAgent(
        tools=tools,
        model=model,
        max_steps=12,
        instructions=PHOTO_QUALITY_AGENT_INSTRUCTIONS,
    )


# ── Thread-Pool Workers ───────────────────────────────────────────────────────

def run_enrollment_task(job_id: str, prompt: str, db_url: str) -> None:
    """
    Synchronous function executed in a threadpool.
    Creates its own dedicated asyncio event loop to execute the agent.
    """
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.orm import sessionmaker
    from app.ai.jobs import mark_running, mark_completed, mark_failed
    from app.ai.audit import write_audit_log
    from app.ai.callbacks import create_agent_step_callback

    engine = create_async_engine(db_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _run():
        async with async_session() as db:
            await mark_running(db, job_id)
            t0 = time.monotonic()
            try:
                api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("HF_TOKEN", "")
                provider = "openai" if os.environ.get("OPENAI_API_KEY") else "huggingface"
                cb = create_agent_step_callback(job_id, db_url, "enrollment")
                agent = _create_enrollment_agent(
                    api_key=api_key, model_provider=provider, step_callbacks=[cb]
                )
                result = agent.run(task=prompt)
                duration_ms = int((time.monotonic() - t0) * 1000)

                await mark_completed(db, job_id, str(result))
                await write_audit_log(
                    db,
                    user_id=None,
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

    # Dedicated thread-local loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_run())
    finally:
        loop.close()
        asyncio.set_event_loop(None)


def run_diagnostics_task(job_id: str, prompt: str, db_url: str) -> None:
    """Synchronous function executed in a threadpool with its own async loop."""
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.orm import sessionmaker
    from app.ai.jobs import mark_running, mark_completed, mark_failed
    from app.ai.audit import write_audit_log
    from app.ai.callbacks import create_agent_step_callback

    engine = create_async_engine(db_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _run():
        async with async_session() as db:
            await mark_running(db, job_id)
            t0 = time.monotonic()
            try:
                api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("HF_TOKEN", "")
                provider = "openai" if os.environ.get("OPENAI_API_KEY") else "huggingface"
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
        await engine.dispose()

    # Dedicated thread-local loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_run())
    finally:
        loop.close()
        asyncio.set_event_loop(None)
