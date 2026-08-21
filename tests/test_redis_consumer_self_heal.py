"""
Test suite for Finding B-4: Redis consumer group self-healing recovery.

Verifies that redis_consumer._consume() correctly:
  1. Creates the group on startup (swallowing BUSYGROUP)
  2. Raises on unexpected startup errors
  3. Self-heals a lost NOGROUP error in the retry loop
  4. Handles BUSYGROUP in runtime recovery (race-condition between workers)
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch


# Patch settings before importing the module under test
import pytest


@pytest.fixture()
def mock_settings(monkeypatch):
    settings = MagicMock()
    settings.redis_stream = "attendance_stream"
    settings.redis_consumer_group = "api_consumers"
    settings.redis_consumer_name = "worker_1"
    monkeypatch.setattr("app.workers.redis_consumer.settings", settings)
    return settings


def _make_pool(xgroup_create_side_effect=None, xreadgroup_side_effect=None):
    """Build a mock aioredis pool for testing."""
    pool = AsyncMock()
    pool.xgroup_create = AsyncMock(side_effect=xgroup_create_side_effect)
    pool.xreadgroup = AsyncMock(side_effect=xreadgroup_side_effect or [asyncio.CancelledError()])
    pool.xack = AsyncMock()
    return pool


def test_startup_swallows_busygroup(mock_settings):
    """xgroup_create raising BUSYGROUP on startup should be silently swallowed."""
    from redis.exceptions import ResponseError

    busygroup_err = ResponseError("BUSYGROUP Consumer Group name already exists")
    pool = _make_pool(xgroup_create_side_effect=busygroup_err)

    async def run():
        from app.workers.redis_consumer import _consume
        await _consume(pool)

    asyncio.run(run())
    pool.xgroup_create.assert_called_once()


def test_startup_raises_on_unexpected_error(mock_settings):
    """xgroup_create raising a non-BUSYGROUP error on startup should propagate."""
    from redis.exceptions import ConnectionError as RedisConnectionError

    pool = _make_pool(xgroup_create_side_effect=RedisConnectionError("Connection refused"))

    async def run():
        from app.workers.redis_consumer import _consume
        with pytest.raises(RedisConnectionError):
            await _consume(pool)

    asyncio.run(run())


def test_nogroup_runtime_recovery(mock_settings):
    """When XREADGROUP raises NOGROUP in the loop, the group is re-created."""
    from redis.exceptions import ResponseError

    nogroup_err = ResponseError("NOGROUP No such key or consumer group")
    call_count = {"n": 0}

    async def xreadgroup_side(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise nogroup_err
        raise asyncio.CancelledError()

    pool = AsyncMock()
    pool.xgroup_create = AsyncMock()
    pool.xreadgroup = AsyncMock(side_effect=xreadgroup_side)

    async def run():
        import app.workers.redis_consumer as mod
        mod._running = True
        from app.workers.redis_consumer import _consume
        await _consume(pool)
        mod._running = False

    asyncio.run(run())
    # Should have been called: 1 at startup + 1 during recovery
    assert pool.xgroup_create.call_count >= 2


def test_busygroup_in_runtime_recovery_is_safe(mock_settings):
    """If another worker re-creates the group first (BUSYGROUP) during recovery, log and continue."""
    from redis.exceptions import ResponseError

    nogroup_err = ResponseError("NOGROUP No such key or consumer group")
    busygroup_err = ResponseError("BUSYGROUP Consumer Group name already exists")
    call_count = {"n": 0}

    async def xreadgroup_side(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise nogroup_err
        raise asyncio.CancelledError()

    pool = AsyncMock()
    # First call succeeds (startup), second call returns BUSYGROUP (recovery race)
    pool.xgroup_create = AsyncMock(side_effect=[None, busygroup_err])
    pool.xreadgroup = AsyncMock(side_effect=xreadgroup_side)

    async def run():
        import app.workers.redis_consumer as mod
        mod._running = True
        from app.workers.redis_consumer import _consume
        await _consume(pool)
        mod._running = False

    # Should NOT raise
    asyncio.run(run())
    assert pool.xgroup_create.call_count >= 2
