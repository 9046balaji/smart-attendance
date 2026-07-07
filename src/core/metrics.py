# /opt/smartclass/src/edge_metrics.py
"""
edge_metrics.py — Prometheus Metrics Exporter
SmartClass Attendance v2.0 — Edge Node

Ref: 03_PERFORMANCE_UPGRADE_PLAN.md §4 Monitoring & Alerting
     Exact gauges/counters from Performance Upgrade Plan §Edge Prometheus Exporter

Starts HTTP server on port 9100 (Prometheus scrapes this).
Alert thresholds from Performance Plan §Key Metrics to Track:
  - FPS < 5 for >60s  → alert
  - CPU temp > 80°C   → alert
  - Memory > 85%      → alert
"""

import json
import logging
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer

logger = logging.getLogger(__name__)

try:
    from prometheus_client import REGISTRY, Counter, Gauge, start_http_server

    _PROM_AVAILABLE = True
except ImportError:
    _PROM_AVAILABLE = False
    logger.warning("prometheus_client not installed — metrics disabled.")

try:
    import psutil

    _PSUTIL_AVAILABLE = True
except ImportError:
    _PSUTIL_AVAILABLE = False

try:
    import redis

    _REDIS_AVAILABLE = True
except ImportError:
    _REDIS_AVAILABLE = False

# ── Metric Definitions ────────────────────────────────────────────────────────


def _gauge(name, doc):
    """Create or reuse a Gauge, safe for re-import."""
    try:
        metric = Gauge(name, doc)
        return metric
    except ValueError:
        return REGISTRY._names_to_collectors.get(name)


def _counter(name, doc, labelnames=()):
    """Create or reuse a Counter, safe for re-import."""
    try:
        metric = Counter(name, doc, labelnames=labelnames)
        return metric
    except ValueError:
        return REGISTRY._names_to_collectors.get(name)


if _PROM_AVAILABLE:
    fps_gauge = _gauge("smartclass_edge_fps", "Current pipeline FPS")
    faces_detected_counter = _counter(
        "smartclass_faces_detected_total", "Total faces detected across all frames"
    )
    faces_recognized_counter = _counter(
        "smartclass_faces_recognized_total", "Total confirmed student identifications"
    )
    fallback_recognitions_total = _counter(
        "smartclass_fallback_recognitions_total",
        "Total confirmed recognitions that required fallback threshold",
    )
    recognition_latency_gauge = _gauge(
        "smartclass_recognition_latency_ms", "Last recognition inference latency in ms"
    )
    detection_latency_gauge = _gauge(
        "smartclass_detection_latency_ms", "Last detection inference latency in ms"
    )
    cpu_temp_gauge = _gauge("smartclass_cpu_temp_celsius", "CPU temperature in Celsius")
    memory_usage_gauge = _gauge(
        "smartclass_memory_usage_percent", "System memory usage %"
    )
    offline_queue_gauge = _gauge(
        "smartclass_offline_queue_depth",
        "Number of events pending in SQLite offline queue",
    )
    active_tracks_gauge = _gauge(
        "smartclass_active_tracks", "Number of currently active face tracks"
    )
    pipeline_frames_counter = _counter(
        "smartclass_pipeline_frames_total", "Total frames processed by the pipeline"
    )
    mobile_requests_counter = _counter(
        "smartclass_mobile_requests_total", "Total requests to Mobile Bridge"
    )
    mobile_success_counter = _counter(
        "smartclass_mobile_success_total", "Total successful mobile recognitions"
    )
    mobile_failures_counter = _counter(
        "smartclass_mobile_failures_total", "Total failed mobile recognitions",
        labelnames=("reason",)
    )
else:
    # No-op stubs so the rest of the code doesn't need guards
    class _Noop:
        def set(self, *a, **kw):
            pass

        def inc(self, *a, **kw):
            pass

        def observe(self, *a, **kw):
            pass

        def labels(self, *a, **kw):
            return self

    fps_gauge = _Noop()
    faces_detected_counter = _Noop()
    faces_recognized_counter = _Noop()
    fallback_recognitions_total = _Noop()
    recognition_latency_gauge = _Noop()
    detection_latency_gauge = _Noop()
    cpu_temp_gauge = _Noop()
    memory_usage_gauge = _Noop()
    offline_queue_gauge = _Noop()
    active_tracks_gauge = _Noop()
    pipeline_frames_counter = _Noop()
    mobile_requests_counter = _Noop()
    mobile_success_counter = _Noop()
    mobile_failures_counter = _Noop()


# ── Shared Health State ──────────────────────────────────────────────────────

_health_lock = threading.Lock()
_health_started_ts = time.time()
_health_state = {
    "device_id": "UNKNOWN",
    "room_id": "UNKNOWN",
    "fps": 0.0,
    "active_tracks": 0,
    "queue_depth": 0,
    "faiss_enrolled": 0,
    "last_recognition_ts": 0.0,
    "last_fps_update_ts": 0.0,
    "clock_valid": True,
}

_health_server_instance = None
_heartbeat_instance = None


def _read_health_snapshot() -> dict:
    with _health_lock:
        snap = dict(_health_state)
    snap["uptime_sec"] = int(max(0, time.time() - _health_started_ts))
    return snap


def _is_health_degraded(snapshot: dict) -> bool:
    if not bool(snapshot.get("clock_valid", True)):
        return True
    if (time.time() - float(snapshot.get("last_fps_update_ts", 0.0))) > 30.0:
        return True
    if int(snapshot.get("queue_depth", 0)) > 5000:
        return True
    return False


class HealthServer:
    """Minimal HTTP health endpoint server for liveness and diagnostics."""

    def __init__(self, port: int, device_id: str, room_id: str):
        self._port = int(port)
        with _health_lock:
            _health_state["device_id"] = device_id
            _health_state["room_id"] = room_id

    def start(self) -> None:
        handler_cls = self._build_handler()
        server = HTTPServer(("0.0.0.0", self._port), handler_cls)
        t = threading.Thread(
            target=server.serve_forever, daemon=True, name="health-server"
        )
        t.start()
        logger.info("Health server started on port %d", self._port)

    @staticmethod
    def _build_handler():
        class Handler(BaseHTTPRequestHandler):
            server_version = "SmartClassHealth/1.0"

            def do_GET(self):
                if self.path == "/health":
                    snap = _read_health_snapshot()
                    degraded = _is_health_degraded(snap)
                    body = {
                        "status": "degraded" if degraded else "ok",
                        "device_id": snap["device_id"],
                        "room_id": snap["room_id"],
                        "fps": float(snap["fps"]),
                        "active_tracks": int(snap["active_tracks"]),
                        "queue_depth": int(snap["queue_depth"]),
                        "uptime_sec": int(snap["uptime_sec"]),
                        "faiss_enrolled": int(snap["faiss_enrolled"]),
                        "last_recognition_ts": float(snap["last_recognition_ts"]),
                        "clock_valid": bool(snap.get("clock_valid", True)),
                        "clock_state": (
                            "clock_valid"
                            if bool(snap.get("clock_valid", True))
                            else "clock_invalid"
                        ),
                    }
                    self._write_json(
                        HTTPStatus.SERVICE_UNAVAILABLE if degraded else HTTPStatus.OK,
                        body,
                    )
                    return

                if self.path == "/metrics":
                    if not _PROM_AVAILABLE:
                        self._write_json(
                            HTTPStatus.SERVICE_UNAVAILABLE,
                            {"error": "prometheus_unavailable"},
                        )
                        return
                    from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

                    payload = generate_latest()
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", CONTENT_TYPE_LATEST)
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return

                self._write_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

            def _write_json(self, status: int, body: dict) -> None:
                data = json.dumps(body, ensure_ascii=False).encode("utf-8")
                self.send_response(int(status))
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, fmt: str, *args):
                logger.debug("health_http: " + fmt, *args)

        return Handler


class RedisHeartbeat:
    """Periodic lightweight heartbeat publisher to Redis Streams."""

    def __init__(self, redis_cfg: dict, device_id: str, room_id: str):
        self._redis_cfg = redis_cfg or {}
        self._device_id = device_id
        self._room_id = room_id

    def start(self) -> None:
        t = threading.Thread(target=self._loop, daemon=True, name="redis-heartbeat")
        t.start()

    def _loop(self) -> None:
        if not _REDIS_AVAILABLE:
            return

        host = self._redis_cfg.get("host", "127.0.0.1")
        port = int(self._redis_cfg.get("port", 6379))
        password = self._redis_cfg.get("password", "")
        stream_name = self._redis_cfg.get("heartbeat_stream", "heartbeat_stream")

        while True:
            try:
                snap = _read_health_snapshot()
                fps = float(snap.get("fps", 0.0))
                queue_depth = int(snap.get("queue_depth", 0))
                status = "degraded" if (fps < 5.0 or queue_depth > 1000) else "ok"

                client = redis.Redis(
                    host=host,
                    port=port,
                    password=password,
                    socket_connect_timeout=2,
                    socket_timeout=2,
                    decode_responses=True,
                )
                client.xadd(
                    stream_name,
                    {
                        "device_id": self._device_id,
                        "room_id": self._room_id,
                        "ts": str(time.time()),
                        "fps": str(fps),
                        "queue": str(queue_depth),
                        "status": status,
                    },
                )
            except Exception:
                # Must never crash pipeline if Redis is down.
                pass
            time.sleep(30)


# ── System Metrics Collector ──────────────────────────────────────────────────


def _collect_system_metrics() -> None:
    """Background thread: update CPU temp + memory every 5 s."""
    while True:
        try:
            if _PSUTIL_AVAILABLE:
                memory_usage_gauge.set(psutil.virtual_memory().percent)

                temps = (
                    psutil.sensors_temperatures()
                    if hasattr(psutil, "sensors_temperatures")
                    else {}
                )
                for key in ("cpu_thermal", "coretemp", "k10temp", "acpitz"):
                    if temps.get(key):
                        cpu_temp_gauge.set(temps[key][0].current)
                        break
        except Exception:
            pass
        time.sleep(5)


def start_metrics_server(
    port: int = 9100,
    health_port: int = 8081,
    device_id: str = "UNKNOWN",
    room_id: str = "UNKNOWN",
    redis_cfg: dict | None = None,
) -> None:
    """Start Prometheus HTTP endpoint and background system metrics collector."""
    if not _PROM_AVAILABLE:
        logger.info("Prometheus metrics disabled (prometheus_client not installed).")
    else:
        start_http_server(port)
        logger.info("Prometheus metrics server started on port %d", port)

    t = threading.Thread(
        target=_collect_system_metrics, daemon=True, name="sys-metrics"
    )
    t.start()

    # Also expose a simple JSON /health endpoint and Redis heartbeat.
    start_health_server(
        port=health_port,
        device_id=device_id,
        room_id=room_id,
        redis_cfg=redis_cfg or {},
    )


def start_health_server(
    port: int, device_id: str, room_id: str, redis_cfg: dict
) -> None:
    """Start health HTTP server and Redis heartbeat publisher once."""
    global _health_server_instance, _heartbeat_instance

    with _health_lock:
        _health_state["device_id"] = device_id
        _health_state["room_id"] = room_id

    if _health_server_instance is None:
        _health_server_instance = HealthServer(port, device_id, room_id)
        _health_server_instance.start()

    if _heartbeat_instance is None:
        _heartbeat_instance = RedisHeartbeat(redis_cfg, device_id, room_id)
        _heartbeat_instance.start()


def update_pipeline_metrics(
    fps: float,
    num_faces: int,
    num_recognized: int,
    detect_ms: float,
    recog_ms: float,
    active_tracks: int,
) -> None:
    """
    Called by main_pipeline.py every frame.
    Ref: Performance Upgrade Plan §Edge Prometheus Exporter
    """
    fps_gauge.set(fps)
    faces_detected_counter.inc(num_faces)
    faces_recognized_counter.inc(num_recognized)
    detection_latency_gauge.set(detect_ms)
    recognition_latency_gauge.set(recog_ms)
    active_tracks_gauge.set(active_tracks)
    pipeline_frames_counter.inc()


def update_queue_depth(depth: int) -> None:
    offline_queue_gauge.set(depth)
    with _health_lock:
        _health_state["queue_depth"] = int(depth)


def increment_fallback_recognitions(count: int = 1) -> None:
    fallback_recognitions_total.inc(count)


def update_health_state(
    fps: float,
    queue_depth: int,
    active_tracks: int,
    faiss_enrolled: int,
    last_recognition_ts: float,
    clock_valid: bool = True,
) -> None:
    """Update health snapshot used by /health and Redis heartbeat."""
    now = time.time()
    with _health_lock:
        _health_state["fps"] = float(fps)
        _health_state["queue_depth"] = int(queue_depth)
        _health_state["active_tracks"] = int(active_tracks)
        _health_state["faiss_enrolled"] = int(faiss_enrolled)
        _health_state["last_recognition_ts"] = float(last_recognition_ts)
        _health_state["clock_valid"] = bool(clock_valid)
        _health_state["last_fps_update_ts"] = now
