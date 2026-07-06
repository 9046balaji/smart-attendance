"""
TC-06 to TC-11 — src/core/event_sender.py
Covers: HMAC _sign_payload determinism/mutation, dead-letter escalation,
        audit log fields, close() cleanup, offline queue depth.
"""
import json
import sqlite3
import time
from pathlib import Path

import pytest

from src.core.event_sender import AttendanceEvent, EventSender


def _make_event(**kwargs) -> AttendanceEvent:
    defaults = dict(
        device_id="EDGE-B01",
        room_id="B101",
        student_id="241FA18099",
        confidence=0.91,
        timestamp=1742700000.0,
        session_id="B101_DS_2026-04-02T10:00",
        camera_id="cam-2",
    )
    defaults.update(kwargs)
    return AttendanceEvent(**defaults)


def _make_sender(tmp_path: Path, monkeypatch, **extra_cfg) -> EventSender:
    """Create a no-retry EventSender backed by tmp SQLite."""
    db_path = tmp_path / "q.db"
    cfg = {
        "api_key": "test-key-abc",
        "offline_queue": {"db_path": str(db_path), "max_pending": 100},
        **extra_cfg,
    }
    monkeypatch.setattr(EventSender, "_start_retry_thread", lambda self: None)
    return EventSender(cfg, device_id="EDGE-B01")


def _count_table(db_path: Path, table: str) -> int:
    con = sqlite3.connect(str(db_path))
    n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # nosec
    con.close()
    return int(n)


# ── TC-06 ─────────────────────────────────────────────────────────────────────

def test_sign_payload_is_deterministic(monkeypatch, tmp_path):
    """TC-06: Same payload dict + same api_key → identical HMAC hex."""
    sender = _make_sender(tmp_path, monkeypatch)
    payload = {"student_id": "S01", "room_id": "A1", "timestamp": 1234567890.0}
    sig1 = sender._sign_payload(dict(payload))
    sig2 = sender._sign_payload(dict(payload))
    assert sig1 == sig2
    assert len(sig1) == 64  # SHA-256 hex digest


def test_sign_payload_changes_when_payload_mutates(monkeypatch, tmp_path):
    """TC-07: Changing any field produces a different signature."""
    sender = _make_sender(tmp_path, monkeypatch)
    base = {"student_id": "S01", "room_id": "A1", "timestamp": 1234567890.0}
    sig_base = sender._sign_payload(dict(base))

    mutated = dict(base)
    mutated["student_id"] = "S99"
    sig_mutated = sender._sign_payload(mutated)
    assert sig_base != sig_mutated


def test_sign_payload_excludes_signature_fields(monkeypatch, tmp_path):
    """TC-06b: edge_signature and edge_sig_algo are excluded from signing material."""
    sender = _make_sender(tmp_path, monkeypatch)
    payload = {"student_id": "S01", "edge_signature": "old-sig", "edge_sig_algo": "HMAC-SHA256"}
    # Signature should not change if we strip the signature fields that are excluded
    sig_with = sender._sign_payload(dict(payload))
    sig_without = sender._sign_payload({"student_id": "S01"})
    assert sig_with == sig_without


# ── TC-08 ─────────────────────────────────────────────────────────────────────

def test_dead_letter_after_max_retries(monkeypatch, tmp_path):
    """TC-08: Events that fail 10 retry attempts move to dead_events."""
    db_path = tmp_path / "q.db"
    # Both transports always fail
    monkeypatch.setattr(EventSender, "_try_redis", lambda self, p: False)
    monkeypatch.setattr(EventSender, "_try_http", lambda self, p: False)

    sender = EventSender(
        {
            "api_key": "key",
            "offline_queue": {
                "db_path": str(db_path),
                "max_pending": 100,
                "retry_interval_sec": 0.01,
                "max_backoff_sec": 0.02,
            },
        },
        device_id="EDGE-B01",
    )

    # Seed one event directly into the queue with 10 retries already exhausted
    with sender._db_lock:
        con = sender._get_db_conn()
        con.execute(
            "INSERT INTO pending_events (payload, created, retries) VALUES (?, ?, ?)",
            ('{"dead":true}', time.time(), 10),
        )
        con.commit()

    # Give the retry thread one cycle to pick it up
    deadline = time.time() + 2.0
    while time.time() < deadline and _count_table(db_path, "dead_events") == 0:
        time.sleep(0.05)

    sender.close()
    assert _count_table(db_path, "dead_events") >= 1
    assert _count_table(db_path, "pending_events") == 0


# ── TC-09 ─────────────────────────────────────────────────────────────────────

def test_write_audit_log_writes_correct_fields(monkeypatch, tmp_path):
    """TC-09: _write_audit_log appends a valid JSON line with expected keys."""
    audit_path = tmp_path / "audit.log"
    sender = _make_sender(tmp_path, monkeypatch, audit_log_path=str(audit_path))
    event = _make_event()

    sender._write_audit_log(event, delivery_method="redis")

    assert audit_path.exists()
    line = audit_path.read_text(encoding="utf-8").strip()
    record = json.loads(line)
    assert record["student_id"] == "241FA18099"
    assert record["session_id"] == "B101_DS_2026-04-02T10:00"
    assert record["delivery"] == "redis"
    assert record["processing_basis"] == "legitimate_interest"
    assert isinstance(record["ts"], float)


# ── TC-10 ─────────────────────────────────────────────────────────────────────

def test_close_stops_retry_thread(tmp_path):
    """TC-10: close() signals the retry thread and joins within timeout."""
    db_path = tmp_path / "q.db"
    sender = EventSender(
        {"api_key": "k", "offline_queue": {"db_path": str(db_path), "max_pending": 10,
                                            "retry_interval_sec": 10}},
        device_id="EDGE-B01",
    )
    assert sender._retry_thread.is_alive()
    sender.close()
    # After close, the thread should have terminated
    sender._retry_thread.join(timeout=2.0)
    assert not sender._retry_thread.is_alive()


# ── TC-11 ─────────────────────────────────────────────────────────────────────

def test_offline_queue_depth_returns_correct_count(monkeypatch, tmp_path):
    """TC-11: get_offline_queue_depth() tracks SQLite pending_events count."""
    sender = _make_sender(tmp_path, monkeypatch)
    assert sender.get_offline_queue_depth() == 0

    sender._sqlite_enqueue('{"a":1}')
    sender._sqlite_enqueue('{"b":2}')
    sender._sqlite_enqueue('{"c":3}')
    assert sender.get_offline_queue_depth() == 3
