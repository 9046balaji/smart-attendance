"""Background Redis Streams consumer.

Reads attendance events from the Redis stream written by edge EventSender
and persists them in PostgreSQL, mirroring the HTTP webhook path.
"""

import asyncio
import json
import logging

from .config import settings

logger = logging.getLogger(__name__)

_running = False

try:
    import redis.asyncio as aioredis
    _REDIS_AVAILABLE = True
except Exception:
    _REDIS_AVAILABLE = False


async def _consume(pool) -> None:
    """Core consume loop: XREADGROUP from attendance_stream."""
    stream = settings.redis_stream
    group = settings.redis_consumer_group
    consumer = settings.redis_consumer_name

    # Ensure consumer group exists
    try:
        await pool.xgroup_create(stream, group, id="0", mkstream=True)
    except Exception:
        pass  # group already exists

    logger.info("Redis consumer started — stream=%s group=%s", stream, group)

    while _running:
        try:
            entries = await pool.xreadgroup(
                group, consumer, {stream: ">"}, count=50, block=2000
            )
            if not entries:
                continue

            # Import here to avoid circular dependency
            from .database import async_session_factory
            from sqlalchemy import text

            async with async_session_factory() as db:
                ids_to_ack = []
                for _stream_name, messages in entries:
                    for msg_id, fields in messages:
                        payload_str = fields.get("payload") or fields.get(b"payload")
                        if not payload_str:
                            ids_to_ack.append(msg_id)
                            continue
                        if isinstance(payload_str, bytes):
                            payload_str = payload_str.decode()

                        evt = json.loads(payload_str)
                        await db.execute(
                            text("""
                                INSERT INTO students (id, name)
                                VALUES (:id, :name)
                                ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name
                            """),
                            {"id": evt["student_id"], "name": evt["student_name"]},
                        )
                        await db.execute(
                            text("""
                                INSERT INTO attendance_events
                                    (device_id, room_id, student_id, session_id,
                                     confidence, camera_id, created_at)
                                VALUES
                                    (:device_id, :room_id, :student_id, :session_id,
                                     :confidence, :camera_id, to_timestamp(:ts))
                            """),
                            {
                                "device_id": evt["device_id"],
                                "room_id": evt["room_id"],
                                "student_id": evt["student_id"],
                                "session_id": evt["session_id"],
                                "confidence": evt.get("confidence"),
                                "camera_id": evt.get("camera_id"),
                                "ts": evt["timestamp"],
                            },
                        )
                        await db.execute(
                            text("""
                                INSERT INTO edge_nodes (device_id, room_id, last_seen)
                                VALUES (:did, :rid, NOW())
                                ON CONFLICT (device_id) DO UPDATE SET last_seen = NOW()
                            """),
                            {"did": evt["device_id"], "rid": evt["room_id"]},
                        )
                        ids_to_ack.append(msg_id)

                await db.commit()

                if ids_to_ack:
                    await pool.xack(stream, group, *ids_to_ack)
                    logger.debug("Acked %d events from Redis stream", len(ids_to_ack))

        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.error("Redis consumer error: %s", exc)
            await asyncio.sleep(5)


async def start_redis_consumer() -> None:
    global _running
    if not _REDIS_AVAILABLE:
        logger.warning("redis.asyncio not available — skipping stream consumer")
        return
    _running = True
    try:
        pool = aioredis.from_url(settings.redis_url, decode_responses=True)
        await _consume(pool)
    except Exception as exc:
        logger.error("Redis consumer failed to start: %s", exc)


async def stop_redis_consumer() -> None:
    global _running
    _running = False
