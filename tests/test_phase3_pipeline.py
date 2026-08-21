import os
import queue
import time
import pytest
from unittest.mock import AsyncMock, MagicMock
from src.tracking.capture import MultiCameraCapture, RTSPCameraThread


def test_camera_capture_simulator_mode():
    q = queue.Queue()
    cam_cfg = {"id": "cam-sim-1", "url": "simulator", "enabled": True}
    thread = RTSPCameraThread(cam_cfg, q)
    thread.start()

    time.sleep(0.5)
    thread.stop()

    assert not q.empty()
    frame = q.get_nowait()
    assert frame.camera_id == "cam-sim-1"
    assert frame.image is not None
    assert frame.image.shape[0] > 0


@pytest.mark.asyncio
async def test_redis_consumer_nogroup_recovery():
    from app.workers.redis_consumer import _consume

    mock_pool = AsyncMock()
    # First call to xreadgroup raises NOGROUP ResponseError
    mock_pool.xreadgroup.side_effect = [
        Exception("NOGROUP No such key 'attendance_stream' or consumer group"),
        AsyncMock(return_value=[]),
    ]

    import app.workers.redis_consumer as rc
    rc._running = True

    # Run _consume in a task and let it process
    async def cancel_after_delay():
        await asyncio.sleep(0.5)
        rc._running = False

    import asyncio
    await asyncio.gather(_consume(mock_pool), cancel_after_delay())

    # Verify xgroup_create was called to recover from NOGROUP
    assert mock_pool.xgroup_create.called
