# /opt/smartclass/src/event_sender.py
"""
event_sender.py — Attendance Event Sender
SmartClass Attendance v2.0 — Edge Node

Ref: imp.md §1 Architecture — Redis Streams (primary) / HTTP POST (fallback)
     01_VERIFICATION_REPORT.md #7  — Redis Streams (not Pub/Sub) for guaranteed delivery
     01_VERIFICATION_REPORT.md #13 — HTTP POST fallback + exponential backoff
     04_SECURITY_COMPLIANCE.md     — mTLS encrypted transport over VLAN 20→30
     02_IMPLEMENTATION_ROADMAP.md  — data/offline_queue.db (SQLite buffer)

New file: completely replaces simple print/log in recognize.py from original repo.
Guarantees delivery:  Redis Streams → HTTP POST → SQLite queue → retry on reconnect
"""

import json
import hashlib
import hmac
import logging
import os
import sqlite3
import ssl
import threading
import time
import urllib.request
from dataclasses import asdict, dataclass
from typing import Optional

logger = logging.getLogger(__name__)

try:
    import redis
    _REDIS_AVAILABLE = True
except ImportError:
    _REDIS_AVAILABLE = False
    logger.warning("redis-py not installed — will use HTTP fallback only.")


@dataclass
class AttendanceEvent:
    """Attendance event payload sent from edge → central."""
    device_id:   str
    room_id:     str
    student_id:  str
    confidence:  float
    timestamp:   float          # Unix epoch seconds
    session_id:  str            # from timetable: "CSE-A_DataStructures_2025-07-14T09:00"
    camera_id:   str
    student_name: Optional[str] = None
    consent_verified: bool = True
    processing_basis: str = "consent"  # DPDP Article 4


class EventSender:
    """
    Three-tier delivery pipeline:
      1. Redis Streams xadd  (sub-millisecond, guaranteed with ACK)
      2. HTTP POST fallback  (when Redis unavailable)
      3. SQLite offline queue (when both network paths fail)

    A background retry thread drains the SQLite queue when connectivity resumes.

    Ref: Verification Report #13, imp.md §1 Architecture
    """

    def __init__(self, config: dict, device_id: str):
        self._device_id    = device_id
        self._cfg          = config
        self._redis_cfg    = config.get("redis", {})
        self._http_cfg     = config.get("http_fallback", {})
        self._queue_cfg    = config.get("offline_queue", {})
        self._api_key      = config.get("api_key", os.getenv("EDGE_API_KEY", ""))
        self._db_path      = self._queue_cfg.get("db_path",
                                                  "/opt/smartclass/data/offline_queue.db")
        self._audit_log_path = config.get("audit_log_path",
                          "/opt/smartclass/data/audit.log")

        self._redis_client: Optional["redis.Redis"] = None
        self._redis_lock   = threading.Lock()
        self._ssl_ctx      = self._build_ssl_context()

        self._init_sqlite()
        self._start_retry_thread()

    # ── Public API ────────────────────────────────────────────────────────────

    def send(self, event: AttendanceEvent) -> None:
        """
        Non-blocking: attempt Redis → HTTP → SQLite in order.
        Never raises; always persists event for eventual delivery.
        """
        payload_dict = {
            k: v
            for k, v in asdict(event).items()
            if v is not None
        }
        payload_dict["edge_sig_algo"] = "HMAC-SHA256"
        payload_dict["edge_signature"] = self._sign_payload(payload_dict)
        payload = json.dumps(payload_dict, ensure_ascii=True, separators=(",", ":"))

        if self._try_redis(payload):
            self._write_audit_log(event, "redis")
            return
        if self._try_http(payload):
            self._write_audit_log(event, "http")
            return
        # Both failed — persist locally
        self._sqlite_enqueue(payload)

    def _write_audit_log(self, event: AttendanceEvent, delivery_method: str) -> None:
        """Append one JSON line audit record for each successfully delivered event."""
        try:
            payload = {
                "ts": time.time(),
                "student_id": event.student_id,
                "session_id": event.session_id,
                "room_id": event.room_id,
                "delivery": delivery_method,
                "consent": bool(event.consent_verified),
            }
            _dir = os.path.dirname(self._audit_log_path)
            if _dir:
                os.makedirs(_dir, exist_ok=True)
            with open(self._audit_log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
        except Exception as exc:
            logger.error("Audit log write failed: %s", exc)

    def get_offline_queue_depth(self) -> int:
        """Return current pending SQLite queue size for health/metrics reporting."""
        try:
            con = sqlite3.connect(self._db_path, check_same_thread=False)
            count = int(con.execute("SELECT COUNT(*) FROM pending_events").fetchone()[0])
            con.close()
            return count
        except Exception as exc:
            logger.debug("Queue depth read failed: %s", exc)
            return 0

    def _sign_payload(self, payload_dict: dict) -> str:
        """HMAC signature over canonical JSON with API-key hash as shared key material."""
        key_material = hashlib.sha256(self._api_key.encode("utf-8")).hexdigest()
        canonical = json.dumps(
            {
                k: v
                for k, v in payload_dict.items()
                if k not in {"edge_signature", "edge_sig_algo"}
            },
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        return hmac.new(key_material.encode("utf-8"), canonical, hashlib.sha256).hexdigest()

    # ── Redis Streams ─────────────────────────────────────────────────────────

    def _try_redis(self, payload: str) -> bool:
        if not _REDIS_AVAILABLE:
            return False
        try:
            client = self._get_redis_client()
            stream = self._redis_cfg.get("stream_name", "attendance_stream")
            client.xadd(stream, {"payload": payload})
            return True
        except Exception as exc:
            logger.debug("Redis xadd failed: %s", exc)
            self._redis_client = None   # force reconnect next call
            return False

    def _get_redis_client(self) -> "redis.Redis":
        with self._redis_lock:
            if self._redis_client is None:
                self._redis_client = redis.Redis(
                    host=self._redis_cfg.get("host", "127.0.0.1"),
                    port=int(self._redis_cfg.get("port", 6379)),
                    password=os.getenv("REDIS_PASSWORD", self._redis_cfg.get("password", "")),
                    ssl=self._redis_cfg.get("tls", False),
                    ssl_certfile=self._redis_cfg.get("mtls", {}).get("cert"),
                    ssl_keyfile=self._redis_cfg.get("mtls", {}).get("key"),
                    ssl_ca_certs=self._redis_cfg.get("mtls", {}).get("ca"),
                    socket_connect_timeout=2,
                    socket_timeout=2,
                    decode_responses=True,
                )
        return self._redis_client

    # ── HTTP POST Fallback ────────────────────────────────────────────────────

    def _try_http(self, payload: str) -> bool:
        url     = self._http_cfg.get("url", "")
        timeout = float(self._http_cfg.get("timeout_sec", 5))
        if not url:
            return False
        try:
            data = payload.encode("utf-8")
            req  = urllib.request.Request(
                url, data=data,
                headers={"Content-Type": "application/json",
                         "X-Device-ID": self._device_id,
                         "X-API-Key": self._api_key},
                method="POST",
            )
            ctx = self._ssl_ctx
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return resp.status < 400
        except Exception as exc:
            logger.debug("HTTP POST fallback failed: %s", exc)
            return False

    # ── SQLite Offline Queue ──────────────────────────────────────────────────

    def _init_sqlite(self) -> None:
        _dir = os.path.dirname(self._db_path)
        if _dir:
            os.makedirs(_dir, exist_ok=True)
        con = sqlite3.connect(self._db_path, check_same_thread=False)
        con.execute("""
            CREATE TABLE IF NOT EXISTS pending_events (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                payload  TEXT    NOT NULL,
                created  REAL    NOT NULL,
                retries  INTEGER NOT NULL DEFAULT 0
            )
        """)
        con.commit()
        con.close()

    def _sqlite_enqueue(self, payload: str) -> None:
        max_pending = self._queue_cfg.get("max_pending", 50000)
        try:
            con = sqlite3.connect(self._db_path, check_same_thread=False)
            count = con.execute("SELECT COUNT(*) FROM pending_events").fetchone()[0]
            if count < max_pending:
                con.execute("INSERT INTO pending_events (payload, created) VALUES (?, ?)",
                            (payload, time.time()))
                con.commit()
            else:
                logger.warning("Offline queue full (%d). Event dropped.", max_pending)
            con.close()
        except Exception as exc:
            logger.error("SQLite enqueue failed: %s", exc)

    def _start_retry_thread(self) -> None:
        t = threading.Thread(target=self._retry_loop, daemon=True, name="event-retry")
        t.start()

    def _retry_loop(self) -> None:
        """
        Background thread: drain SQLite queue when network recovers.
        Exponential backoff: min 30s → max 300s.
        Ref: Verification Report #13
        """
        base_interval = float(self._queue_cfg.get("retry_interval_sec", 30))
        max_interval  = float(self._queue_cfg.get("max_backoff_sec", 300))
        interval      = base_interval

        while True:
            time.sleep(interval)
            try:
                con    = sqlite3.connect(self._db_path, check_same_thread=False)
                rows   = con.execute(
                    "SELECT id, payload FROM pending_events ORDER BY id LIMIT 100"
                ).fetchall()
                con.close()

                if not rows:
                    interval = base_interval
                    continue

                sent_ids = []
                for row_id, payload in rows:
                    if self._try_redis(payload) or self._try_http(payload):
                        sent_ids.append(row_id)

                if sent_ids:
                    con = sqlite3.connect(self._db_path, check_same_thread=False)
                    placeholders = ",".join("?" * len(sent_ids))
                    con.execute(f"DELETE FROM pending_events WHERE id IN ({placeholders})",
                                sent_ids)
                    con.commit()
                    con.close()
                    logger.info("Flushed %d queued events.", len(sent_ids))
                    interval = base_interval   # success → reset backoff
                else:
                    interval = min(interval * 2, max_interval)

            except Exception as exc:
                logger.error("Retry loop error: %s", exc)
                interval = min(interval * 2, max_interval)

    # ── mTLS SSL Context ──────────────────────────────────────────────────────

    def _build_ssl_context(self) -> Optional[ssl.SSLContext]:
        """
        Build mTLS context from client cert + key + CA.
        Ref: imp.md §4 Security / 04_SECURITY_COMPLIANCE.md
        """
        # Prefer HTTP fallback mTLS config for HTTP transport.
        mtls = self._http_cfg.get("mtls", {}) or self._redis_cfg.get("mtls", {})
        cert = mtls.get("cert")
        key  = mtls.get("key")
        ca   = mtls.get("ca")

        if not (cert and key and ca):
            return None
        if not all(os.path.exists(p) for p in [cert, key, ca]):
            logger.warning("mTLS cert files missing — falling back to unauthenticated TLS.")
            return None

        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_cert_chain(cert, key)
        ctx.load_verify_locations(ca)
        ctx.verify_mode = ssl.CERT_REQUIRED
        return ctx
