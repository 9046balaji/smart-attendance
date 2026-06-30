"""Tests for webhook/Redis ingestion idempotency and payload signatures."""

import os

import pytest

os.environ.setdefault("JWT_SECRET_KEY", "x" * 64)

pytest.importorskip("pwdlib")

from services.api.app.core.security import compute_event_signature, verify_event_signature
from services.api.app.workers.redis_consumer import _build_event_hash as redis_event_hash
from services.api.app.api.routers.attendance.webhook_routes import (
    _build_event_hash as webhook_event_hash,
)


class _Event:
    def __init__(self, **kwargs):
        self.device_id = kwargs["device_id"]
        self.room_id = kwargs["room_id"]
        self.student_id = kwargs["student_id"]
        self.session_id = kwargs["session_id"]
        self.camera_id = kwargs.get("camera_id")
        self.timestamp = kwargs["timestamp"]


def test_event_hash_stable_across_retry_payload_variations() -> None:
    base = {
        "device_id": "EDGE-A101",
        "room_id": "A101",
        "student_id": "241FA18001",
        "session_id": "session-123",
        "camera_id": "cam-1",
        "timestamp": 1742600000.123456,
        "confidence": 0.72,
    }

    retry = {**base, "confidence": 0.93, "student_name": "Should Be Ignored"}

    h1 = redis_event_hash(base)
    h2 = redis_event_hash(retry)
    assert h1 == h2


def test_webhook_and_redis_hash_functions_are_consistent() -> None:
    event = _Event(
        device_id="EDGE-A101",
        room_id="A101",
        student_id="241FA18001",
        session_id="session-123",
        camera_id="cam-1",
        timestamp=1742600000.123456,
    )
    as_dict = {
        "device_id": event.device_id,
        "room_id": event.room_id,
        "student_id": event.student_id,
        "session_id": event.session_id,
        "camera_id": event.camera_id,
        "timestamp": event.timestamp,
    }

    assert webhook_event_hash(event) == redis_event_hash(as_dict)


def test_payload_signature_roundtrip() -> None:
    payload = {
        "device_id": "EDGE-A101",
        "room_id": "A101",
        "student_id": "241FA18001",
        "session_id": "session-123",
        "camera_id": "cam-1",
        "confidence": 0.81,
        "timestamp": 1742600000.123456,
    }
    key_material = "abc123hashedapikey"

    sig = compute_event_signature(payload, key_material)
    assert verify_event_signature(payload, key_material, sig)

    tampered = dict(payload)
    tampered["student_id"] = "241FA18099"
    assert not verify_event_signature(tampered, key_material, sig)
