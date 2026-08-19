"""
LangGraph Async Checkpointer Core Utility.

Provides asynchronous connection pooling and AsyncPostgresSaver initialization
using `psycopg_pool.AsyncConnectionPool` with `autocommit=True` and `row_factory=dict_row`.
Reusable across all state graphs in `services/app/ai/agents/`.
"""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)

_checkpointer_pool = None
_checkpointer_instance = None


def get_connection_string() -> str:
    """Convert SQLAlchemy database URL to standard psycopg connection string."""
    db_url = getattr(settings, "DATABASE_URL", "postgresql://smartclass:smartclass@localhost:5432/smartclass")
    return db_url.replace("postgresql+asyncpg://", "postgresql://")


@asynccontextmanager
async def get_checkpointer() -> AsyncGenerator[Any, None]:
    """
    Async context manager yielding an operational AsyncPostgresSaver checkpointer.
    Establishes connection pool with `autocommit=True` and `row_factory=dict_row`.
    Falls back gracefully to `MemorySaver` if database connection fails or in test mode.
    """
    global _checkpointer_pool, _checkpointer_instance

    if _checkpointer_instance is not None:
        yield _checkpointer_instance
        return

    try:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        from psycopg.rows import dict_row
        from psycopg_pool import AsyncConnectionPool

        conn_str = get_connection_string()
        _checkpointer_pool = AsyncConnectionPool(
            conn_str,
            max_size=20,
            kwargs={"autocommit": True, "row_factory": dict_row}
        )
        await _checkpointer_pool.open()

        checkpointer = AsyncPostgresSaver(_checkpointer_pool)
        await checkpointer.setup()
        _checkpointer_instance = checkpointer

        logger.info("LangGraph AsyncPostgresSaver checkpointer pool initialized successfully")
        yield _checkpointer_instance

    except Exception as exc:
        logger.warning("Could not initialize AsyncPostgresSaver (%s). Falling back to MemorySaver.", exc)
        from langgraph.checkpoint.memory import MemorySaver
        memory_saver = MemorySaver()
        yield memory_saver


async def close_checkpointer_pool() -> None:
    """Close the underlying psycopg connection pool on shutdown."""
    global _checkpointer_pool, _checkpointer_instance
    if _checkpointer_pool is not None:
        await _checkpointer_pool.close()
        _checkpointer_pool = None
        _checkpointer_instance = None
        logger.info("LangGraph checkpointer connection pool closed.")
