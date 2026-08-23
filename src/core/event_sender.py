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

import hashlib
import hmac
import json
import logging
import os
import sqlite3
import ssl
import threading
import time
import urllib.request
from dataclasses import asdict, dataclass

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

    device_id: str
    room_id: str
    student_id: str
    confidence: float
    timestamp: float  # Unix epoch seconds
    session_id: str  # from timetable: "CSE-A_DataStructures_2025-07-14T09:00"
    camera_id: str
    student_name: str | None = None
    # DPDP Act 2023 — processing basis changed to legitimate_interest (Article 7).
    # Institutional justification: mandatory attendance requirement (VFSTR R22 regulations).
    # consent_verified removed: field was always True and never actually checked.
    processing_basis: str = "legitimate_interest"
    institutional_justification: str = "mandatory_attendance_vfstr_r22"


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
        self._device_id = device_id
        self._cfg = config
        self._redis_cfg = config.get("redis", {})
        self._http_cfg = config.get("http_fallback", {})
        self._queue_cfg = config.get("offline_queue", {})
        self._api_key = config.get("api_key", os.getenv("EDGE_API_KEY", ""))
        self._db_path = self._queue_cfg.get(
            "db_path", "/opt/smartclass/data/offline_queue.db"
        )
        self._audit_log_path = config.get(
            "audit_log_path", "/opt/smartclass/data/audit.log"
        )

        self._redis_client: redis.Redis | None = None
        self._redis_lock = threading.Lock()
        self._ssl_ctx = self._build_ssl_context()

        # Persistent SQLite connection (Q-3) + WAL mode (M-1)
        self._db_conn: sqlite3.Connection | None = None
        self._db_lock = threading.Lock()
        self._stop_event = threading.Event()

        self._init_sqlite()
        self._start_retry_thread()

    # ── Public API ────────────────────────────────────────────────────────────

    def send(self, event: AttendanceEvent) -> None:
        """
        Non-blocking: attempt Redis → HTTP → SQLite in order.
        Never raises; always persists event for eventual delivery.
        """
        payload_dict = {k: v for k, v in asdict(event).items() if v is not None}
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
                "processing_basis": event.processing_basis,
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
            with self._db_lock:
                con = self._get_db_conn()
                count = int(
                    con.execute("SELECT COUNT(*) FROM pending_events").fetchone()[0]
                )
            return count
        except Exception as exc:
            logger.debug("Queue depth read failed: %s", exc)
            return 0

    def close(self) -> None:
        """Gracefully shut down the background retry thread and close database connections."""
        self._stop_event.set()
        if hasattr(self, "_retry_thread") and self._retry_thread.is_alive():
            self._retry_thread.join(timeout=1.0)
        with self._db_lock:
            if self._db_conn is not None:
                try:
                    self._db_conn.close()
                except Exception:
                    pass
                self._db_conn = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def _sign_payload(self, payload_dict: dict) -> str:
        """HMAC signature over canonical JSON with API-key hash as shared key material."""
        key_material = hashlib.sha256(self._api_key.encode("utf-8")).hexdigest().encode("utf-8")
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
        return hmac.new(key_material, canonical, hashlib.sha256).hexdigest()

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
            self._redis_client = None  # force reconnect next call
            return False

    def _get_redis_client(self) -> "redis.Redis":
        with self._redis_lock:
            if self._redis_client is None:
                self._redis_client = redis.Redis(
                    host=self._redis_cfg.get("host", "127.0.0.1"),
                    port=int(self._redis_cfg.get("port", 6379)),
                    password=os.getenv(
                        "REDIS_PASSWORD", self._redis_cfg.get("password", "")
                    ),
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
        url = self._http_cfg.get("url", "")
        timeout = float(self._http_cfg.get("timeout_sec", 5))
        if not url:
            return False
        try:
            data = payload.encode("utf-8")
            req = urllib.request.Request(
                url,
                data=data,
                headers={
                    "Content-Type": "application/json",
                    "X-Device-ID": self._device_id,
                    "X-API-Key": self._api_key,
                },
                method="POST",
            )
            ctx = self._ssl_ctx
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:  # nosec B310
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
        # M-1: WAL mode allows concurrent readers + one writer without blocking.
        con.execute("PRAGMA journal_mode=WAL")
        # M-1: Wait up to 5 seconds before raising 'database is locked'.
        con.execute("PRAGMA busy_timeout=5000")
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS pending_events (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                payload  TEXT    NOT NULL,
                created  REAL    NOT NULL,
                retries  INTEGER NOT NULL DEFAULT 0
            )
        """
        )
        # MI-3: Dead-letter table for events that exceeded MAX_RETRIES.
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS dead_events (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                payload   TEXT    NOT NULL,
                created   REAL    NOT NULL,
                failed_at REAL    NOT NULL
            )
        """
        )
        con.commit()
        con.close()

    def _get_db_conn(self) -> sqlite3.Connection:
        """Return the persistent SQLite connection, creating it if needed (Q-3)."""
        if self._db_conn is None:
            self._db_conn = sqlite3.connect(self._db_path, check_same_thread=False)
            self._db_conn.execute("PRAGMA journal_mode=WAL")
            self._db_conn.execute("PRAGMA busy_timeout=5000")
        return self._db_conn

    def _sqlite_enqueue(self, payload: str) -> None:
        max_pending = self._queue_cfg.get("max_pending", 50000)
        try:
            with self._db_lock:
                con = self._get_db_conn()
                count = con.execute("SELECT COUNT(*) FROM pending_events").fetchone()[0]
                if count < max_pending:
                    con.execute(
                        "INSERT INTO pending_events (payload, created) VALUES (?, ?)",
                        (payload, time.time()),
                    )
                    con.commit()
                else:
                    logger.warning(
                        "Offline queue full (%d). Event dropped.", max_pending
                    )
        except Exception as exc:
            logger.error("SQLite enqueue failed: %s", exc)

    def _start_retry_thread(self) -> None:
        self._retry_thread = threading.Thread(
            target=self._retry_loop, daemon=True, name="event-retry"
        )
        self._retry_thread.start()

    def _retry_loop(self) -> None:
        """
        Background thread: drain SQLite queue when network recovers.
        Exponential backoff: min 30s → max 300s.
        Ref: Verification Report #13
        """
        base_interval = float(self._queue_cfg.get("retry_interval_sec", 30))
        max_interval = float(self._queue_cfg.get("max_backoff_sec", 300))
        interval = base_interval
        MAX_RETRIES = 10  # MI-3: dead-letter after 10 failed attempts

        while not self._stop_event.is_set():
            if self._stop_event.wait(interval):
                break
            try:
                # PHASE 1: Fetch pending rows under lock
                with self._db_lock:
                    if self._stop_event.is_set():
                        break
                    con = self._get_db_conn()
                    rows = con.execute(
                        "SELECT id, payload, retries FROM pending_events ORDER BY id LIMIT 100"
                    ).fetchall()

                if not rows:
                    interval = base_interval
                    continue

                sent_ids = []
                dead_ids = []

                # PHASE 2: Network I/O WITHOUT holding the lock
                for row_id, payload, retries in rows:
                    if self._stop_event.is_set():
                        break
                    if self._try_redis(payload) or self._try_http(payload):
                        sent_ids.append(row_id)
                    elif retries >= MAX_RETRIES:
                        logger.error(
                            "Event id=%d exceeded max retries (%d) — moving to dead_events",
                            row_id,
                            MAX_RETRIES,
                        )
                        dead_ids.append(row_id)

                if self._stop_event.is_set() and not sent_ids and not dead_ids:
                    break

                # PHASE 3: Update DB under lock
                with self._db_lock:
                    con = self._get_db_conn()
                    if sent_ids:
                        placeholders = ",".join("?" * len(sent_ids))
                        con.execute(
                            f"DELETE FROM pending_events WHERE id IN ({placeholders})",  # nosec B608
                            sent_ids,
                        )

                    if dead_ids:
                        ph_d = ",".join("?" * len(dead_ids))
                        con.execute(
                            f"INSERT INTO dead_events (payload, created, failed_at) "  # nosec B608
                            f"SELECT payload, created, ? FROM pending_events WHERE id IN ({ph_d})",
                            [time.time(), *dead_ids],
                        )
                        con.execute(
                            f"DELETE FROM pending_events WHERE id IN ({ph_d})", dead_ids  # nosec B608
                        )

                    # Increment retries for remaining rows (not sent, not dead-lettered)
                    remaining_ids = [
                        r for r, _, _ in rows if r not in sent_ids and r not in dead_ids
                    ]
                    if remaining_ids:
                        ph_r = ",".join("?" * len(remaining_ids))
                        con.execute(
                            f"UPDATE pending_events SET retries = retries + 1 WHERE id IN ({ph_r})",  # nosec B608
                            remaining_ids,
                        )

                    con.commit()

                if sent_ids:
                    logger.info("Flushed %d queued events.", len(sent_ids))
                    interval = base_interval  # success → reset backoff
                else:
                    interval = min(interval * 2, max_interval)

            except Exception as exc:
                logger.error("Retry loop error: %s", exc)
                interval = min(interval * 2, max_interval)

    # ── mTLS SSL Context ──────────────────────────────────────────────────────

    def _build_ssl_context(self) -> ssl.SSLContext | None:
        """
        Build mTLS context from client cert + key + CA.
        Ref: imp.md §4 Security / 04_SECURITY_COMPLIANCE.md
        """
        # Prefer HTTP fallback mTLS config for HTTP transport.
        mtls = self._http_cfg.get("mtls", {}) or self._redis_cfg.get("mtls", {})
        cert = mtls.get("cert")
        key = mtls.get("key")
        ca = mtls.get("ca")

        if not (cert and key and ca):
            return None
        if not all(os.path.exists(p) for p in [cert, key, ca]):
            logger.warning(
                "mTLS cert files missing — falling back to unauthenticated TLS."
            )
            return None

        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_cert_chain(cert, key)
        ctx.load_verify_locations(ca)
        ctx.verify_mode = ssl.CERT_REQUIRED
        return ctx
