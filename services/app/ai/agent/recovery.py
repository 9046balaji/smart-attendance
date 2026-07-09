"""
Agent Job Recovery — startup orphan detection and cleanup.

When a server process crashes or a container is killed mid-execution,
agent jobs can be left in RUNNING or QUEUED state permanently.  This
module provides a one-shot recovery routine that marks all such orphaned
rows as FAILED with a clear error message.

Must be called **once** during application startup, before the reaper
loop begins.
"""

import logging
from typing import List

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def recover_orphaned_jobs(db: AsyncSession) -> int:
    """
    Mark any RUNNING or QUEUED jobs as FAILED on startup.

    Returns the number of orphaned jobs recovered.  This prevents users
    from being permanently blocked by the 3-job concurrency limit after
    an unclean shutdown.
    """
    result = await db.execute(
        text(
            """
            UPDATE agent_jobs
            SET status   = 'FAILED',
                completed_at = NOW(),
                error_detail = 'Server restarted — job was orphaned mid-execution'
            WHERE status IN ('RUNNING', 'QUEUED')
            RETURNING id
            """
        )
    )
    await db.commit()
    orphans: List[str] = [str(r[0]) for r in result.fetchall()]
    if orphans:
        logger.warning(
            "Recovered %d orphaned agent jobs on startup: %s",
            len(orphans),
            orphans,
        )
    else:
        logger.info("No orphaned agent jobs found on startup")
    return len(orphans)
