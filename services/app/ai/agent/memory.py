import logging
import os
import json
from typing import Any
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger(__name__)

# Cache the synchronous session maker to avoid recreating it on every callback step
_sync_session_factory = None

def _get_sync_session(db_url: str):
    global _sync_session_factory
    if _sync_session_factory is None:
        # Translate async driver url to sync postgres URL
        sync_url = db_url.replace("postgresql+asyncpg://", "postgresql://")
        engine = create_engine(
            sync_url,
            pool_pre_ping=True,
            pool_recycle=1800,
        )
        _sync_session_factory = sessionmaker(bind=engine)
    return _sync_session_factory()


def dispose_sync_engine():
    """Dispose the cached synchronous engine to release DB connections.

    Should be called at the end of each threadpool worker to prevent
    connection pool leaks in long-running containers.
    """
    global _sync_session_factory
    if _sync_session_factory is not None:
        try:
            _sync_session_factory.kw["bind"].dispose()
        except Exception:
            pass
        _sync_session_factory = None


def create_agent_step_callback(job_id: str, db_url: str, agent_name: str):
    """
    Returns a step callback function configured for a specific job and database.
    """
    from smolagents import ActionStep

    def step_callback(step: Any, agent: Any) -> None:
        # Check if the step log is an ActionStep (which has tool execution details)
        if not isinstance(step, ActionStep):
            return

        # Extract step metrics
        step_num = getattr(step, "step_number", 0)
        tool_called = None
        args = None
        if step.tool_calls:
            tool_called = step.tool_calls[0].name
            args = step.tool_calls[0].arguments

        # Calculate duration
        duration_ms = 0
        if step.timing and step.timing.start_time and step.timing.end_time:
            duration_ms = int((step.timing.end_time - step.timing.start_time) * 1000)

        # Result info
        result_status = "SUCCESS"
        result_summary = ""
        if step.error:
            result_status = "FAILED"
            result_summary = str(step.error)
        else:
            result_summary = str(step.action_output or "")

        # Truncate values to fit schema limits
        prompt_summary = f"Step {step_num} of agent run"
        prompt_summary = prompt_summary[:500]
        result_text = result_summary[:500]

        # Arguments sanitization matching audit.py
        safe_args = {}
        if args and isinstance(args, dict):
            for k, v in args.items():
                if isinstance(v, (bytes, bytearray)):
                    safe_args[k] = "[IMAGE_REDACTED]"
                elif isinstance(v, list) and len(v) > 64:
                    safe_args[k] = "[EMBEDDING_REDACTED]"
                elif isinstance(v, str) and len(v) > 512:
                    safe_args[k] = v[:512] + "...[truncated]"
                else:
                    safe_args[k] = v
        args_summary = json.dumps(safe_args, default=str) if safe_args else None

        # Write to database using synchronous connection
        try:
            with _get_sync_session(db_url) as session:
                # 1. Write an audit log entry for this step
                session.execute(
                    text(
                        """
                        INSERT INTO agent_audit_log
                            (user_id, role, agent, tool_called, prompt_summary,
                             args_summary, duration_ms, result_status, result_summary, job_id)
                        VALUES
                            (:user_id, :role, :agent, :tool_called, :prompt_summary,
                             :args_summary, :duration_ms, :result_status, :result_summary,
                             :job_id)
                        """
                    ),
                    {
                        "user_id": None,
                        "role": "system",
                        "agent": agent_name,
                        "tool_called": tool_called,
                        "prompt_summary": prompt_summary,
                        "args_summary": args_summary,
                        "duration_ms": duration_ms,
                        "result_status": result_status,
                        "result_summary": result_text,
                        "job_id": job_id,
                    },
                )

                # 2. Update the active agent job's result_summary to show progress in real-time
                progress_msg = f"Step {step_num}: Called '{tool_called or 'unknown'}' -> {result_status}"
                if step.error:
                    progress_msg += f" ({result_text[:50]})"
                session.execute(
                    text(
                        "UPDATE agent_jobs SET result_summary = :progress WHERE id = :id"
                    ),
                    {"progress": progress_msg[:8000], "id": job_id},
                )
                session.commit()
        except Exception as exc:
            logger.error("Failed to execute step callback DB write: %s", exc)

    return step_callback
