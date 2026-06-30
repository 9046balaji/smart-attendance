"""Reliability tests for edge EventSender fallback and offline queue behavior."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from src.core.event_sender import AttendanceEvent, EventSender


def _event() -> AttendanceEvent:
    return AttendanceEvent(
        device_id="EDGE-A101",
        room_id="A101",
        student_id="241FA18001",
        confidence=0.88,
        timestamp=1742600000.123456,
        session_id="A101_DS_2026-04-01T09:00",
        camera_id="cam-1",
    )


def _count_pending(db_path: Path) -> int:
    con = sqlite3.connect(str(db_path), check_same_thread=False)
    count = con.execute("SELECT COUNT(*) FROM pending_events").fetchone()[0]
    con.close()
    return int(count)


def _latest_payload(db_path: Path) -> dict:
    con = sqlite3.connect(str(db_path), check_same_thread=False)
    row = con.execute(
        "SELECT payload FROM pending_events ORDER BY id DESC LIMIT 1"
    ).fetchone()
    con.close()
    assert row is not None
    return json.loads(row[0])


def test_send_falls_back_to_sqlite_when_redis_and_http_fail(
    monkeypatch, tmp_path: Path
) -> None:
    db_path = tmp_path / "offline_queue.db"

    monkeypatch.setattr(EventSender, "_start_retry_thread", lambda self: None)
    sender = EventSender(
        {
            "api_key": "edge-api-key",
            "offline_queue": {"db_path": str(db_path), "max_pending": 10},
            "http_fallback": {"url": "http://example.invalid"},
        },
        device_id="EDGE-A101",
    )

    monkeypatch.setattr(sender, "_try_redis", lambda payload: False)
    monkeypatch.setattr(sender, "_try_http", lambda payload: False)

    sender.send(_event())

    assert _count_pending(db_path) == 1
    payload = _latest_payload(db_path)
    assert payload["student_id"] == "241FA18001"
    assert payload["edge_sig_algo"] == "HMAC-SHA256"
    assert isinstance(payload.get("edge_signature"), str)
    assert len(payload["edge_signature"]) > 10


def test_send_uses_redis_primary_and_skips_http(monkeypatch, tmp_path: Path) -> None:
    db_path = tmp_path / "offline_queue.db"
    calls = {"redis": 0, "http": 0}

    monkeypatch.setattr(EventSender, "_start_retry_thread", lambda self: None)
    sender = EventSender(
        {
            "api_key": "edge-api-key",
            "offline_queue": {"db_path": str(db_path), "max_pending": 10},
            "http_fallback": {"url": "http://example.invalid"},
        },
        device_id="EDGE-A101",
    )

    def _redis_ok(payload: str) -> bool:
        calls["redis"] += 1
        return True

    def _http_should_not_run(payload: str) -> bool:
        calls["http"] += 1
        return True

    monkeypatch.setattr(sender, "_try_redis", _redis_ok)
    monkeypatch.setattr(sender, "_try_http", _http_should_not_run)

    sender.send(_event())

    assert calls["redis"] == 1
    assert calls["http"] == 0
    assert _count_pending(db_path) == 0


def test_send_uses_http_when_redis_fails(monkeypatch, tmp_path: Path) -> None:
    db_path = tmp_path / "offline_queue.db"
    calls = {"redis": 0, "http": 0}

    monkeypatch.setattr(EventSender, "_start_retry_thread", lambda self: None)
    sender = EventSender(
        {
            "api_key": "edge-api-key",
            "offline_queue": {"db_path": str(db_path), "max_pending": 10},
            "http_fallback": {"url": "http://example.invalid"},
        },
        device_id="EDGE-A101",
    )

    def _redis_fail(payload: str) -> bool:
        calls["redis"] += 1
        return False

    def _http_ok(payload: str) -> bool:
        calls["http"] += 1
        return True

    monkeypatch.setattr(sender, "_try_redis", _redis_fail)
    monkeypatch.setattr(sender, "_try_http", _http_ok)

    sender.send(_event())

    assert calls["redis"] == 1
    assert calls["http"] == 1
    assert _count_pending(db_path) == 0


def test_sqlite_queue_respects_max_pending(monkeypatch, tmp_path: Path) -> None:
    db_path = tmp_path / "offline_queue.db"

    monkeypatch.setattr(EventSender, "_start_retry_thread", lambda self: None)
    sender = EventSender(
        {
            "api_key": "edge-api-key",
            "offline_queue": {"db_path": str(db_path), "max_pending": 1},
        },
        device_id="EDGE-A101",
    )

    sender._sqlite_enqueue('{"i":1}')
    sender._sqlite_enqueue('{"i":2}')

    assert _count_pending(db_path) == 1


def test_retry_thread_drains_queued_events_when_transport_recovers(
    monkeypatch, tmp_path: Path
) -> None:
    db_path = tmp_path / "offline_queue.db"

    # Use a mutable dict to control success dynamically and avoid race conditions.
    transport_success = {"value": False}

    monkeypatch.setattr(
        EventSender, "_try_redis", lambda self, payload: transport_success["value"]
    )
    monkeypatch.setattr(EventSender, "_try_http", lambda self, payload: False)

    sender = EventSender(
        {
            "api_key": "edge-api-key",
            "offline_queue": {
                "db_path": str(db_path),
                "max_pending": 10,
                "retry_interval_sec": 0.05,
                "max_backoff_sec": 0.1,
            },
        },
        device_id="EDGE-A101",
    )

    sender._sqlite_enqueue('{"queued":true}')
    # Ensure it remains pending because transport is set to fail.
    assert _count_pending(db_path) == 1

    # Now enable transport success so retry thread can drain it.
    transport_success["value"] = True

    deadline = time.time() + 1.5
    while time.time() < deadline and _count_pending(db_path) > 0:
        time.sleep(0.05)

    assert _count_pending(db_path) == 0
