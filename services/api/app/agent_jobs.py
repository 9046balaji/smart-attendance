"""
Agent Jobs — DB-backed persistent job state helper.

Replaces the in-memory _agent_tasks / _diag_tasks dicts in the agent routers.
All state is written to the `agent_jobs` PostgreSQL table, so jobs survive
server restarts, Docker restarts, and process crashes.

Job lifecycle:
    QUEUED → RUNNING → COMPLETED
                     → FAILED
                     → CANCELLED   (future: manual cancellation)
                     → PAUSED      (future: pause/resume)
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def create_job(
    db: AsyncSession,
    *,
    agent: str,
    prompt: str,
    section: Optional[str] = None,
    created_by: Optional[int] = None,
    idempotency_key: Optional[str] = None,
) -> str:
    """
    Insert a new job row with status QUEUED and return the UUID.
    If idempotency_key is provided and a job with that key already exists
    and is not FAILED/CANCELLED, returns the existing job ID instead.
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
            INSERT INTO agent_jobs (agent, status, prompt, section, created_by, idempotency_key)
            VALUES (:agent, 'QUEUED', :prompt, :section, :created_by, :ikey)
            RETURNING id
            """
        ),
        {
            "agent": agent,
            "prompt": prompt[:4000],  # guard against enormous prompts
            "section": section,
            "created_by": created_by,
            "ikey": idempotency_key,
        },
    )
    await db.commit()
    job_id = str(result.scalar_one())
    logger.info("Created agent job %s (agent=%s)", job_id, agent)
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


async def get_job(db: AsyncSession, job_id: str) -> Optional[dict]:
    """Fetch job state by ID. Returns None if not found."""
    result = await db.execute(
        text(
            """
            SELECT id, agent, status, section, created_at,
                   started_at, completed_at, result_summary, error_detail
            FROM agent_jobs WHERE id=:id
            """
        ),
        {"id": job_id},
    )
    row = result.mappings().first()
    return dict(row) if row else None
