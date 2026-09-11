"""
FastAPI WebSocket Router for Real-time Attendance Event Streaming.

Subscribes to Redis pub/sub channel `attendance_events` and streams live
recognition event payloads to connected browser clients with 30s heartbeat ping/pong.
"""

import asyncio
import json
import logging
from typing import Any

from app.core.runtime import get_redis
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Realtime WebSocket Stream"])


class AttendanceConnectionManager:
    """Manages active WebSocket connections for live attendance events."""

    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info("WebSocket client connected. Total active: %d", len(self.active_connections))

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info("WebSocket client disconnected. Remaining: %d", len(self.active_connections))

    async def broadcast(self, message: dict[str, Any]):
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as exc:
                logger.warning("Failed to send WebSocket message to client: %s", exc)
                disconnected.append(connection)

        for conn in disconnected:
            self.disconnect(conn)


manager = AttendanceConnectionManager()


@router.websocket("/ws/attendance")
async def websocket_attendance_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint streaming real-time recognition events.

    Clients connect to `/api/v1/ws/attendance` to receive instant updates.
    Sends 30s ping/pong heartbeat messages to keep connection alive.
    """
    await manager.connect(websocket)
    # get_redis() is an async factory — it must be awaited. Calling it without
    # await handed back a coroutine, so `.pubsub()` raised
    # "'coroutine' object has no attribute 'pubsub'" and every WS connection
    # died immediately, silently disabling the live feed.
    redis_client = await get_redis()
    pubsub = None
    # Bound before the try so `finally` can always cancel them, even if the
    # subscribe below raises before they are created.
    listener_task: asyncio.Task | None = None
    heartbeat_task: asyncio.Task | None = None

    try:
        # Subscribe to Redis pub/sub channel for live events
        pubsub = redis_client.pubsub()
        await pubsub.subscribe("attendance_events")

        async def listen_redis():
            async for message in pubsub.listen():
                if message and message.get("type") == "message":
                    try:
                        raw_data = message.get("data")
                        if isinstance(raw_data, bytes):
                            raw_data = raw_data.decode("utf-8")
                        event_data = json.loads(raw_data)
                        await manager.broadcast({
                            "type": "ATTENDANCE_EVENT",
                            "event": event_data,
                        })
                    except Exception as exc:
                        logger.warning("Error parsing Redis pubsub message: %s", exc)

        async def heartbeat():
            # A client that goes away mid-sleep makes send_json raise
            # WebSocketDisconnect. Unhandled, that killed the task and left its
            # exception unretrieved, so every disconnect logged an asyncio
            # "Task exception was never retrieved" traceback. Disconnect is the
            # normal way this loop ends, not an error.
            try:
                while True:
                    await asyncio.sleep(30)
                    await websocket.send_json({"type": "HEARTBEAT", "status": "alive"})
            except (WebSocketDisconnect, RuntimeError):
                return
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # pragma: no cover - defensive
                logger.debug("Heartbeat stopped: %s", exc)

        # Run listener and heartbeat concurrently. Both are cancelled in the
        # `finally` block below when the connection ends.
        listener_task = asyncio.create_task(listen_redis())
        heartbeat_task = asyncio.create_task(heartbeat())

        # Wait for client disconnect or message
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as exc:
        logger.warning("WebSocket handler exception: %s", exc)
        manager.disconnect(websocket)
    finally:
        # Both tasks used to outlive the connection: nothing cancelled them, so
        # every connect/disconnect cycle leaked a heartbeat loop and a Redis
        # listener still holding a closed pubsub. Reconnects accumulated them.
        pending = [t for t in (heartbeat_task, listener_task) if t is not None]
        for task in pending:
            if not task.done():
                task.cancel()
        if pending:
            # gather(return_exceptions=True) retrieves each task's outcome — so
            # a task that already failed no longer logs "Task exception was
            # never retrieved" — while still letting a cancellation of *this*
            # coroutine propagate, which a bare `except CancelledError: pass`
            # around each await would have swallowed during server shutdown.
            await asyncio.gather(*pending, return_exceptions=True)

        if pubsub:
            try:
                await pubsub.unsubscribe("attendance_events")
            except Exception:
                pass
            try:
                # Releases the connection back to the pool; unsubscribe alone
                # leaves it checked out.
                await pubsub.aclose()
            except AttributeError:
                try:
                    await pubsub.close()
                except Exception:
                    pass
            except Exception:
                pass
