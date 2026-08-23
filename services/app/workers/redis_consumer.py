"""Background Redis Streams consumer.

Reads attendance events from the Redis stream written by edge EventSender
and persists them in PostgreSQL, mirroring the HTTP webhook path.
"""

import asyncio
import hashlib
import json
import logging

from app.core.config import settings

logger = logging.getLogger(__name__)

_running = False

try:
    import redis.asyncio as aioredis

    _REDIS_AVAILABLE = True
except Exception:
    _REDIS_AVAILABLE = False


def _build_event_hash(evt: dict) -> str:
    ts = float(evt.get("timestamp", 0.0))
    key = "|".join(
        [
            str(evt.get("device_id", "")),
            str(evt.get("room_id", "")),
            str(evt.get("student_id", "")),
            str(evt.get("session_id", "")),
            str(evt.get("camera_id", "")),
            f"{ts:.6f}",
        ]
    )
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


async def _consume(pool) -> None:
    """Core consume loop: XREADGROUP from attendance_stream."""
    stream = settings.redis_stream
    group = settings.redis_consumer_group
    consumer = settings.redis_consumer_name

    # Ensure consumer group exists — only swallow BUSYGROUP (already exists)
    try:
        await pool.xgroup_create(stream, group, id="$", mkstream=True)
        logger.info("Created consumer group %s on stream %s", group, stream)
    except Exception as cg_err:
        if "BUSYGROUP" in str(cg_err):
            logger.debug("Consumer group %s already exists — OK", group)
        else:
            logger.error("Unexpected error creating consumer group: %s", cg_err)
            raise

    logger.info("Redis consumer started — stream=%s group=%s", stream, group)

    while _running:
        try:
            entries = await pool.xreadgroup(
                group, consumer, {stream: ">"}, count=50, block=2000
            )
            if not entries:
                continue

            # Import here to avoid circular dependency
            from app.core.database import async_session_factory
            from app.core.security import verify_event_signature
            from sqlalchemy import text

            async with async_session_factory() as db:
                for _stream_name, messages in entries:
                    for msg_id, fields in messages:
                        try:
                            payload_str = fields.get("payload") or fields.get(
                                b"payload"
                            )
                            if not payload_str:
                                logger.warning(
                                    "Skipping Redis event with empty payload: %s",
                                    msg_id,
                                )
                                await pool.xack(stream, group, msg_id)
                                continue
                            if isinstance(payload_str, bytes):
                                payload_str = payload_str.decode()

                            try:
                                evt = json.loads(payload_str)
                            except Exception as parse_err:
                                logger.error("Corrupt JSON payload in event %s: %s. Pushing to DLQ.", msg_id, parse_err)
                                try:
                                    await pool.xadd("attendance_events_dlq", {"raw_payload": str(payload_str), "error": str(parse_err)})
                                except Exception:
                                    pass
                                await pool.xack(stream, group, msg_id)
                                continue

                            if (
                                evt.get("edge_sig_algo") or "HMAC-SHA256"
                            ) != "HMAC-SHA256":

                                logger.warning(
                                    "Skipping event %s due to unsupported signature algo",
                                    msg_id,
                                )
                                await pool.xack(stream, group, msg_id)
                                continue

                            key_row = await db.execute(
                                text(
                                    """
                                    SELECT api_key
                                    FROM edge_api_keys
                                    WHERE device_id = :device_id AND is_active = TRUE
                                    ORDER BY last_used DESC NULLS LAST, id DESC
                                    LIMIT 1
                                    """
                                ),
                                {"device_id": evt.get("device_id", "")},
                            )
                            edge_key = key_row.scalar()
                            if not edge_key:
                                logger.warning(
                                    "Skipping event %s for unknown device_id=%s",
                                    msg_id,
                                    evt.get("device_id"),
                                )
                                await pool.xack(stream, group, msg_id)
                                continue

                            if not verify_event_signature(
                                payload=evt,
                                key_material=str(edge_key),
                                signature=str(evt.get("edge_signature", "")),
                            ):
                                logger.warning(
                                    "Skipping event %s due to invalid HMAC signature",
                                    msg_id,
                                )
                                await pool.xack(stream, group, msg_id)
                                continue

                            event_hash = evt.get("event_hash") or _build_event_hash(evt)
                            fallback_name = str(
                                evt.get("student_name") or evt["student_id"]
                            )

                            # Resolve UUID for the session
                            from app.api.routers.attendance.webhook_routes import (
                                resolve_session_uuid,
                            )
                            session_uuid = await resolve_session_uuid(
                                db, evt["session_id"], evt["room_id"], evt["device_id"]
                            )

                            await db.execute(
                                text(
                                    """
                                    INSERT INTO students (id, name, is_from_edge_event)
                                    VALUES (:id, :name, TRUE)
                                    ON CONFLICT (id) DO NOTHING
                                """
                                ),
                                {"id": evt["student_id"], "name": fallback_name},
                            )
                            await db.execute(
                                text(
                                    """
                                    INSERT INTO attendance_events
                                        (device_id, room_id, student_id, session_id,
                                         confidence, camera_id, created_at, event_hash)
                                    VALUES
                                        (:device_id, :room_id, :student_id, :session_id,
                                         :confidence, :camera_id, to_timestamp(:ts), :event_hash)
                                    ON CONFLICT (event_hash) DO UPDATE SET
                                        confidence = GREATEST(
                                            COALESCE(attendance_events.confidence, -1),
                                            COALESCE(EXCLUDED.confidence, -1)
                                        )
                                """
                                ),
                                {
                                    "device_id": evt["device_id"],
                                    "room_id": evt["room_id"],
                                    "student_id": evt["student_id"],
                                    "session_id": session_uuid or evt["session_id"],
                                    "confidence": evt.get("confidence"),
                                    "camera_id": evt.get("camera_id"),
                                    "ts": evt["timestamp"],
                                    "event_hash": event_hash,
                                },
                            )

                            # Also upsert into consolidated attendance_records
                            if session_uuid:
                                await db.execute(
                                    text(
                                        """
                                        INSERT INTO attendance_records (
                                            student_id, session_id, status,
                                            marked_via, face_confidence, marked_at, updated_at
                                        )
                                        VALUES (
                                            :student_id, CAST(:session_id AS uuid), 'present',
                                            'face_recognition', :confidence, NOW(), NOW()
                                        )
                                        ON CONFLICT (student_id, session_id) DO UPDATE SET
                                            status = 'present',
                                            marked_via = 'face_recognition',
                                            face_confidence = GREATEST(
                                                COALESCE(attendance_records.face_confidence, 0),
                                                COALESCE(EXCLUDED.face_confidence, 0)
                                            ),
                                            updated_at = NOW()
                                        """
                                    ),
                                    {
                                        "student_id": evt["student_id"],
                                        "session_id": session_uuid,
                                        "confidence": evt.get("confidence"),
                                    },
                                )

                            await db.execute(
                                text(
                                    """
                                    INSERT INTO edge_nodes (device_id, room_id, last_seen)
                                    VALUES (:did, :rid, NOW())
                                    ON CONFLICT (device_id) DO UPDATE SET last_seen = NOW()
                                """
                                ),
                                {"did": evt["device_id"], "rid": evt["room_id"]},
                            )
                            await db.commit()

                            # Notify live dashboards: realtime_ws subscribes to
                            # the "attendance_events" pub/sub channel. Best-effort
                            # and after commit — never block the ack on it.
                            try:
                                await pool.publish(
                                    "attendance_events",
                                    json.dumps(
                                        {
                                            "device_id": evt.get("device_id"),
                                            "room_id": evt.get("room_id"),
                                            "student_id": evt.get("student_id"),
                                            "student_name": evt.get("student_name")
                                            or evt.get("student_id"),
                                            "session_id": evt.get("session_id"),
                                            "confidence": evt.get("confidence"),
                                            "camera_id": evt.get("camera_id"),
                                        }
                                    ),
                                )
                            except Exception:
                                logger.warning(
                                    "attendance_events pub/sub publish failed",
                                    exc_info=True,
                                )

                            # Ack only after this message is fully persisted.
                            await pool.xack(stream, group, msg_id)
                            logger.debug("Acked Redis stream event %s", msg_id)
                        except Exception as msg_exc:
                            await db.rollback()
                            logger.error(
                                "Failed to process Redis event %s: %s", msg_id, msg_exc
                            )
                            continue

        except asyncio.CancelledError:
            break
        except Exception as exc:
            err_msg = str(exc)
            logger.error("Redis consumer error: %s", err_msg)
            if "NOGROUP" in err_msg or "no such key" in err_msg.lower():
                # Self-heal: the stream key or consumer group was lost (Redis flush/failover).
                # Re-create the group starting at '$' (newest) to avoid re-replaying all
                # historical events. Any in-flight messages are acknowledged as lost.
                logger.warning(
                    "Consumer group missing (NOGROUP) — self-healing: re-creating group %s on stream %s",
                    group, stream
                )
                try:
                    await pool.xgroup_create(stream, group, id="$", mkstream=True)
                    logger.info("Consumer group %s successfully re-created after NOGROUP", group)
                except Exception as cg_err:
                    if "BUSYGROUP" in str(cg_err):
                        logger.debug("Group already re-created by another instance — continuing")
                    else:
                        logger.error("Failed to re-create consumer group: %s", cg_err)
            await asyncio.sleep(2)


async def start_redis_consumer() -> None:
    global _running
    if not _REDIS_AVAILABLE:
        logger.warning("redis.asyncio not available — skipping stream consumer")
        return
    # M-7 fix: guard against double-start (e.g. lifespan re-entry or test re-init)
    if _running:
        logger.warning("Redis consumer already running — ignoring duplicate start call")
        return
    _running = True
    try:
        pool = aioredis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )
        await _consume(pool)
    except Exception as exc:
        logger.error("Redis consumer failed to start: %s", exc)
    finally:
        _running = False


async def stop_redis_consumer() -> None:
    global _running
    _running = False


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )
    try:
        asyncio.run(start_redis_consumer())
    except KeyboardInterrupt:
        logger.info("Redis consumer stopped manually.")
