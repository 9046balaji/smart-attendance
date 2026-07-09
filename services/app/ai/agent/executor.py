"""
Agent Executor — decoupled orchestration engine.

Houses agent factory functions, a wall-clock timeout wrapper,
and a unified generic threadpool worker.  All background agent
execution is routed through ``_run_generic_task`` to eliminate
code duplication between enrollment, diagnostics, and future agents.
"""

import os
import time
import logging
import asyncio
import concurrent.futures

logger = logging.getLogger(__name__)

# Default wall-clock timeout for agent.run() in seconds
_AGENT_TIMEOUT_SECONDS = int(os.environ.get("AGENT_TIMEOUT_SECONDS", "600"))


# ── Wall-Clock Timeout Wrapper ────────────────────────────────────────────────

def _run_agent_with_timeout(agent, prompt, timeout_seconds=None):
    """
    Execute ``agent.run()`` with a hard wall-clock timeout.

    Uses a dedicated single-thread executor so the agent run can be
    interrupted if it exceeds the time limit (e.g. a tool hangs on
    a network call).

    Parameters
    ----------
    agent : ToolCallingAgent
        The configured smolagents agent instance.
    prompt : str
        The task prompt to execute.
    timeout_seconds : int, optional
        Maximum wall-clock seconds.  Defaults to ``_AGENT_TIMEOUT_SECONDS``.

    Returns
    -------
    str
        The agent's final output.

    Raises
    ------
    TimeoutError
        If the agent exceeds the wall-clock limit.
    """
    timeout = timeout_seconds or _AGENT_TIMEOUT_SECONDS
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(agent.run, task=prompt)
        try:
            return future.result(timeout=timeout)
        except concurrent.futures.TimeoutError:
            raise TimeoutError(
                f"Agent exceeded {timeout}s wall-clock limit"
            )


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
    from app.ai.tools.enrollment.macro_tools import ProcessSingleStudentTool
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
        ProcessSingleStudentTool(),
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


def _create_quality_agent(api_key=None, model_provider="local", step_callbacks=None):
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
    from app.ai.tools.reporting.macro_quality import RunAllQualityChecksTool

    tools = [
        FaceDetectionTool(),
        BlurDetectionTool(),
        BrightnessCheckTool(),
        PoseEstimationTool(),
        OcclusionCheckTool(),
        ImageResolutionTool(),
        RunAllQualityChecksTool(),
    ]

    model = get_llm_model(model_provider, api_key, is_vision=True)

    return ToolCallingAgent(
        tools=tools,
        model=model,
        max_steps=12,
        step_callbacks=step_callbacks,
        instructions=PHOTO_QUALITY_AGENT_INSTRUCTIONS,
    )


# ── Unified Thread-Pool Worker ────────────────────────────────────────────────

def _run_generic_task(
    job_id: str,
    prompt: str,
    db_url: str,
    agent_factory,
    agent_name: str,
) -> None:
    """
    Generic synchronous threadpool worker for any agent type.

    Creates a dedicated asyncio event loop, builds the agent via the
    supplied factory, executes it with a wall-clock timeout, and
    writes audit trail + job status updates to the database.

    Parameters
    ----------
    job_id : str
        UUID of the ``agent_jobs`` row.
    prompt : str
        The task prompt to pass to the agent.
    db_url : str
        Async-flavoured database URL.
    agent_factory : callable
        One of ``_create_enrollment_agent``, ``_create_diagnostics_agent``, etc.
    agent_name : str
        Human-readable agent name for audit logging.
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
                cb = create_agent_step_callback(job_id, db_url, agent_name)
                agent = agent_factory(
                    api_key=api_key, model_provider=provider, step_callbacks=[cb]
                )
                result = _run_agent_with_timeout(agent, prompt)
                duration_ms = int((time.monotonic() - t0) * 1000)

                await mark_completed(db, job_id, str(result))
                await write_audit_log(
                    db,
                    user_id=None,
                    role="system",
                    agent=agent_name,
                    prompt=prompt,
                    duration_ms=duration_ms,
                    result_status="SUCCESS",
                    result_summary=str(result),
                    job_id=job_id,
                )
            except TimeoutError as exc:
                duration_ms = int((time.monotonic() - t0) * 1000)
                logger.error("Agent %s task %s timed out: %s", agent_name, job_id, exc)
                await mark_failed(db, job_id, str(exc))
                await write_audit_log(
                    db,
                    user_id=None,
                    role="system",
                    agent=agent_name,
                    prompt=prompt,
                    duration_ms=duration_ms,
                    result_status="TIMEOUT",
                    result_summary=str(exc),
                    job_id=job_id,
                )
            except Exception as exc:
                duration_ms = int((time.monotonic() - t0) * 1000)
                logger.error("%s agent task %s failed: %s", agent_name, job_id, exc)
                await mark_failed(db, job_id, str(exc))
                await write_audit_log(
                    db,
                    user_id=None,
                    role="system",
                    agent=agent_name,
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
        # Clean up synchronous DB connections used by step callbacks
        try:
            from app.ai.agent.memory import dispose_sync_engine
            dispose_sync_engine()
        except Exception:
            pass


# ── Convenience Wrappers (backward-compatible) ────────────────────────────────

def run_enrollment_task(job_id: str, prompt: str, db_url: str) -> None:
    """Run an enrollment agent task in the threadpool."""
    _run_generic_task(job_id, prompt, db_url, _create_enrollment_agent, "enrollment")


def run_diagnostics_task(job_id: str, prompt: str, db_url: str) -> None:
    """Run a diagnostics agent task in the threadpool."""
    _run_generic_task(job_id, prompt, db_url, _create_diagnostics_agent, "diagnostics")


def run_faiss_task(
    job_id: str, operation: str, kwargs: dict, db_url: str
) -> None:
    """
    Generic threadpool worker for long-running FAISS operations.

    Unlike the agent workers above, FAISS operations are deterministic
    (no LLM involved), so they call ``_execute_faiss_operation`` directly.
    """
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.orm import sessionmaker
    from app.ai.jobs import mark_running, mark_completed, mark_failed
    from app.ai.audit import write_audit_log

    engine = create_async_engine(db_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _run():
        async with async_session() as db:
            await mark_running(db, job_id)
            t0 = time.monotonic()
            try:
                result = _execute_faiss_operation(operation, kwargs)
                duration_ms = int((time.monotonic() - t0) * 1000)
                await mark_completed(db, job_id, result)
                await write_audit_log(
                    db, user_id=None, role="system", agent="faiss",
                    tool_called=operation, args=kwargs,
                    duration_ms=duration_ms, result_status="SUCCESS",
                    result_summary=result[:500], job_id=job_id,
                )
            except Exception as exc:
                duration_ms = int((time.monotonic() - t0) * 1000)
                logger.error("FAISS job %s (%s) failed: %s", job_id, operation, exc)
                await mark_failed(db, job_id, str(exc))
                await write_audit_log(
                    db, user_id=None, role="system", agent="faiss",
                    tool_called=operation, args=kwargs,
                    duration_ms=duration_ms, result_status="FAILED",
                    result_summary=str(exc)[:500], job_id=job_id,
                )
        await engine.dispose()

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_run())
    finally:
        loop.close()
        asyncio.set_event_loop(None)


def _execute_faiss_operation(operation: str, kwargs: dict) -> str:
    """Dispatch FAISS operations synchronously (runs inside threadpool)."""
    from app.ai.tools.face.faiss_tools import (
        EraseStudentTool,
        RebuildIndexTool,
        ValidateIndexTool,
    )

    if operation == "backup":
        return _faiss_backup(kwargs["index_path"], kwargs["backup_path"])
    elif operation == "restore":
        return _faiss_restore(kwargs["backup_path"], kwargs["index_path"])
    elif operation == "rebuild":
        tool = RebuildIndexTool()
        return tool.forward(index_path=kwargs["index_path"])
    elif operation == "compact":
        return _faiss_compact(kwargs["index_path"])
    else:
        raise ValueError(f"Unknown FAISS operation: {operation}")


def _faiss_backup(index_path: str, backup_path: str) -> str:
    """Copy the encrypted index file to a backup location."""
    import shutil
    from pathlib import Path

    src = Path(index_path)
    dst = Path(backup_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not src.exists():
        raise FileNotFoundError(f"Index not found at {index_path}")
    shutil.copy2(src, dst)
    map_src = Path(str(index_path).replace(".bin", "_map.json"))
    if map_src.exists():
        shutil.copy2(map_src, str(backup_path).replace(".bin", "_map.json"))
    return (
        f"BACKUP COMPLETE\nSource: {index_path}\n"
        f"Destination: {backup_path}\nSize: {dst.stat().st_size} bytes"
    )


def _faiss_restore(backup_path: str, index_path: str) -> str:
    """Restore an index from a backup, overwriting the current index."""
    import shutil
    from pathlib import Path

    src = Path(backup_path)
    dst = Path(index_path)
    if not src.exists():
        raise FileNotFoundError(f"Backup not found at {backup_path}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    map_src = Path(str(backup_path).replace(".bin", "_map.json"))
    if map_src.exists():
        shutil.copy2(map_src, str(index_path).replace(".bin", "_map.json"))
    return f"RESTORE COMPLETE\nSource: {backup_path}\nDestination: {index_path}"


def _faiss_compact(index_path: str) -> str:
    """Remove vectors for students marked as erased, reclaiming index space."""
    from smartclass_common.faiss_search import FAISSIndex

    fi = FAISSIndex(index_path=index_path, auto_load=True)
    info_before = fi.get_info()
    erased_ids = [
        s["id"] for s in fi._student_map.get("students", [])
        if s.get("erased", False)
    ]
    if erased_ids:
        fi.remove_students(erased_ids)
        fi.save()
    info_after = fi.get_info()
    removed = info_before["ntotal"] - info_after["ntotal"]
    return (
        f"COMPACT COMPLETE\n"
        f"Vectors before: {info_before['ntotal']}\n"
        f"Vectors after:  {info_after['ntotal']}\n"
        f"Removed: {removed} erased vectors"
    )
