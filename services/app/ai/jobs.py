"""
Agent Jobs — DB-backed persistent job state helper.

Replaces the in-memory _agent_tasks / _diag_tasks dicts in the agent routers.
All state is written to the `agent_jobs` PostgreSQL table, so jobs survive
server restarts, Docker restarts, and process crashes.

Job lifecycle:
    QUEUED → RUNNING → COMPLETED
                     → FAILED
                     → CANCELLED   (manual cancellation via API)
                     → PAUSED      (future: pause/resume)
"""

import logging
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# Default job timeout in minutes — overridable per-call
_DEFAULT_TIMEOUT_MINUTES = 30


async def create_job(
    db: AsyncSession,
    *,
    agent: str,
    prompt: str,
    section: Optional[str] = None,
    created_by: Optional[int] = None,
    idempotency_key: Optional[str] = None,
    timeout_minutes: int = _DEFAULT_TIMEOUT_MINUTES,
) -> str:
    """
    Insert a new job row with status QUEUED and return the UUID.
    If idempotency_key is provided and a job with that key already exists
    and is not FAILED/CANCELLED, returns the existing job ID instead.

    Args:
        timeout_minutes: Job will be auto-failed by reap_timed_out_jobs()
                         if it stays RUNNING beyond this duration.
    """
    if idempotency_key:
        existing = await db.execute(
            text(
                """
                SELECT id, status FROM agent_jobs
                WHERE idempotency_key = :key
                  AND status NOT IN ('FAILED', 'CANCELLED')
                LIMIT 1
                """
            ),
            {"key": idempotency_key},
        )
        row = existing.mappings().first()
        if row:
            logger.info(
                "Idempotency hit for key=%s — returning existing job %s (%s)",
                idempotency_key,
                row["id"],
                row["status"],
            )
            return str(row["id"])

    result = await db.execute(
        text(
            """
            INSERT INTO agent_jobs
                (agent, status, prompt, section, created_by, idempotency_key, timeout_at)
            VALUES
                (:agent, 'QUEUED', :prompt, :section, :created_by, :ikey,
                 NOW() + (:timeout_minutes * INTERVAL '1 minute'))
            RETURNING id
            """
        ),
        {
            "agent": agent,
            "prompt": prompt[:4000],  # guard against enormous prompts
            "section": section,
            "created_by": created_by,
            "ikey": idempotency_key,
            "timeout_minutes": timeout_minutes,
        },
    )
    await db.commit()
    job_id = str(result.scalar_one())
    logger.info("Created agent job %s (agent=%s, timeout=%dm)", job_id, agent, timeout_minutes)
    return job_id


async def mark_running(db: AsyncSession, job_id: str) -> None:
    """Transition job to RUNNING and record started_at."""
    await db.execute(
        text(
            "UPDATE agent_jobs SET status='RUNNING', started_at=NOW() WHERE id=:id"
        ),
        {"id": job_id},
    )
    await db.commit()


async def mark_completed(db: AsyncSession, job_id: str, result_summary: str) -> None:
    """Transition job to COMPLETED and store result summary."""
    await db.execute(
        text(
            """
            UPDATE agent_jobs
            SET status='COMPLETED', completed_at=NOW(),
                result_summary=:summary
            WHERE id=:id
            """
        ),
        {"id": job_id, "summary": result_summary[:8000]},
    )
    await db.commit()


async def mark_failed(db: AsyncSession, job_id: str, error_detail: str) -> None:
    """Transition job to FAILED and store error detail."""
    await db.execute(
        text(
            """
            UPDATE agent_jobs
            SET status='FAILED', completed_at=NOW(),
                error_detail=:error
            WHERE id=:id
            """
        ),
        {"id": job_id, "error": error_detail[:4000]},
    )
    await db.commit()


async def mark_cancelled(
    db: AsyncSession, job_id: str, reason: str = "Cancelled by user"
) -> bool:
    """
    Transition a QUEUED or RUNNING job to CANCELLED.
    Returns True if updated, False if already terminal or not found.
    """
    result = await db.execute(
        text(
            """
            UPDATE agent_jobs
            SET status='CANCELLED', completed_at=NOW(),
                error_detail=:reason
            WHERE id=:id AND status IN ('QUEUED', 'RUNNING')
            RETURNING id
            """
        ),
        {"id": job_id, "reason": reason[:500]},
    )
    await db.commit()
    updated = result.scalar_one_or_none() is not None
    if updated:
        logger.info("Agent job %s cancelled: %s", job_id, reason)
    else:
        logger.warning(
            "Cancel of job %s had no effect (already terminal or not found)", job_id
        )
    return updated


async def reap_timed_out_jobs(db: AsyncSession) -> int:
    """
    Mark all RUNNING/QUEUED jobs exceeding their timeout_at timestamp as FAILED.
    Should be called periodically (e.g., every 60 s) by a background task.

    Returns the number of jobs reaped.
    """
    result = await db.execute(
        text(
            """
            UPDATE agent_jobs
            SET status='FAILED',
                completed_at=NOW(),
                error_detail='Job exceeded maximum execution timeout'
            WHERE status IN ('QUEUED', 'RUNNING')
              AND timeout_at IS NOT NULL
              AND timeout_at < NOW()
            RETURNING id
            """
        )
    )
    await db.commit()
    reaped_ids = [str(r[0]) for r in result.fetchall()]
    if reaped_ids:
        logger.warning(
            "Reaped %d timed-out agent jobs: %s", len(reaped_ids), reaped_ids
        )
    return len(reaped_ids)


async def get_job(db: AsyncSession, job_id: str) -> Optional[dict]:
    """Fetch job state by ID. Returns None if not found."""
    result = await db.execute(
        text(
            """
            SELECT id, agent, status, section, created_at,
                   started_at, completed_at, result_summary, error_detail,
                   timeout_at, created_by
            FROM agent_jobs WHERE id=:id
            """
        ),
        {"id": job_id},
    )
    row = result.mappings().first()
    return dict(row) if row else None


async def list_jobs_for_user(
    db: AsyncSession,
    user_id: int,
    *,
    agent: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 20,
) -> list[dict]:
    """
    List recent jobs for a specific user.  Useful for admin dashboards.
    Optionally filter by agent type and/or status.
    """
    filters = ["created_by = :user_id"]
    params: dict = {"user_id": user_id, "limit": limit}

    if agent:
        filters.append("agent = :agent")
        params["agent"] = agent
    if status:
        filters.append("status = :status")
        params["status"] = status

    where = " AND ".join(filters)
    result = await db.execute(
        text(
            f"""
            SELECT id, agent, status, section, created_at,
                   started_at, completed_at, result_summary, error_detail,
                   timeout_at
            FROM agent_jobs
            WHERE {where}
            ORDER BY created_at DESC
            LIMIT :limit
            """
        ),
        params,
    )
    return [dict(row) for row in result.mappings().all()]
