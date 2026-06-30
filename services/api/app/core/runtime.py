"""Shared runtime state for API process-wide resources."""

from __future__ import annotations

import redis.asyncio as aioredis

from app.core.config import settings

_redis_pool = None


async def get_redis():
    """Return a shared async Redis connection (lazy-init)."""
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _redis_pool


async def close_redis() -> None:
    """Close shared Redis pool if initialized."""
    global _redis_pool
    if _redis_pool is not None:
        await _redis_pool.close()
        _redis_pool = None
