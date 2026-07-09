"""
Agent Job Scheduler — background reaper for timed-out and zombie jobs.

Provides a long-running asyncio coroutine that periodically scans the
``agent_jobs`` table for rows exceeding their ``timeout_at`` timestamp
and transitions them to FAILED.  Designed to be launched as a FastAPI
lifespan background task.
"""

import asyncio
import logging

logger = logging.getLogger(__name__)


async def start_reaper_loop(interval_seconds: int = 60) -> None:
    """
    Background coroutine that reaps timed-out agent jobs periodically.

    Should be started as an ``asyncio.create_task`` inside the FastAPI
    lifespan context manager so it runs for the lifetime of the server.

    Parameters
    ----------
    interval_seconds : int
        Seconds between reaper sweeps (default 60).
    """
    from app.ai.agent.state import reap_timed_out_jobs
    from app.core.database import async_session_factory

    logger.info(
        "Agent job reaper started (interval=%ds)",
        interval_seconds,
    )

    while True:
        try:
            async with async_session_factory() as db:
                count = await reap_timed_out_jobs(db)
                if count:
                    logger.warning("Reaped %d timed-out agent jobs", count)
        except asyncio.CancelledError:
            logger.info("Agent job reaper shutting down")
            break
        except Exception as exc:
            logger.error("Reaper cycle failed: %s", exc)

        try:
            await asyncio.sleep(interval_seconds)
        except asyncio.CancelledError:
            logger.info("Agent job reaper shutting down")
            break
