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

import logging
import time
import threading

logger = logging.getLogger(__name__)

try:
    from prometheus_client import (
        Gauge, Counter, start_http_server, REGISTRY, CollectorRegistry
    )
    _PROM_AVAILABLE = True
except ImportError:
    _PROM_AVAILABLE = False
    logger.warning("prometheus_client not installed — metrics disabled.")

try:
    import psutil
    _PSUTIL_AVAILABLE = True
except ImportError:
    _PSUTIL_AVAILABLE = False

# ── Metric Definitions ────────────────────────────────────────────────────────

def _gauge(name, doc):
    """Create or reuse a Gauge, safe for re-import."""
    try:
        metric = Gauge(name, doc)
        return metric
    except ValueError:
        pass  # metric already registered — safe on re-import

def _counter(name, doc):
    """Create or reuse a Counter, safe for re-import."""
    try:
        metric = Counter(name, doc)
        return metric
    except ValueError:
        pass  # metric already registered — safe on re-import

if _PROM_AVAILABLE:
    fps_gauge = _gauge(
        "smartclass_edge_fps",
        "Current pipeline FPS"
    )
    faces_detected_counter = _counter(
        "smartclass_faces_detected_total",
        "Total faces detected across all frames"
    )
    faces_recognized_counter = _counter(
        "smartclass_faces_recognized_total",
        "Total confirmed student identifications"
    )
    fallback_recognitions_total = _counter(
        "smartclass_fallback_recognitions_total",
        "Total confirmed recognitions that required fallback threshold"
    )
    recognition_latency_gauge = _gauge(
        "smartclass_recognition_latency_ms",
        "Last recognition inference latency in ms"
    )
    detection_latency_gauge = _gauge(
        "smartclass_detection_latency_ms",
        "Last detection inference latency in ms"
    )
    cpu_temp_gauge = _gauge(
        "smartclass_cpu_temp_celsius",
        "CPU temperature in Celsius"
    )
    memory_usage_gauge = _gauge(
        "smartclass_memory_usage_percent",
        "System memory usage %"
    )
    offline_queue_gauge = _gauge(
        "smartclass_offline_queue_depth",
        "Number of events pending in SQLite offline queue"
    )
    active_tracks_gauge = _gauge(
        "smartclass_active_tracks",
        "Number of currently active face tracks"
    )
    pipeline_frames_counter = _counter(
        "smartclass_pipeline_frames_total",
        "Total frames processed by the pipeline"
    )
else:
    # No-op stubs so the rest of the code doesn't need guards
    class _Noop:
        def set(self, *a, **kw): pass
        def inc(self, *a, **kw): pass
        def observe(self, *a, **kw): pass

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


# ── System Metrics Collector ──────────────────────────────────────────────────

def _collect_system_metrics() -> None:
    """Background thread: update CPU temp + memory every 5 s."""
    while True:
        try:
            if _PSUTIL_AVAILABLE:
                memory_usage_gauge.set(psutil.virtual_memory().percent)

                temps = psutil.sensors_temperatures() if hasattr(psutil, "sensors_temperatures") else {}
                for key in ("cpu_thermal", "coretemp", "k10temp", "acpitz"):
                    if key in temps and temps[key]:
                        cpu_temp_gauge.set(temps[key][0].current)
                        break
        except Exception:
            pass
        time.sleep(5)


def start_metrics_server(port: int = 9100) -> None:
    """Start Prometheus HTTP endpoint and background system metrics collector."""
    if not _PROM_AVAILABLE:
        logger.info("Prometheus metrics disabled (prometheus_client not installed).")
        return

    start_http_server(port)
    logger.info("Prometheus metrics server started on port %d", port)

    t = threading.Thread(target=_collect_system_metrics, daemon=True, name="sys-metrics")
    t.start()


def update_pipeline_metrics(fps: float,
                             num_faces: int,
                             num_recognized: int,
                             detect_ms: float,
                             recog_ms: float,
                             active_tracks: int) -> None:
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


def increment_fallback_recognitions(count: int = 1) -> None:
    fallback_recognitions_total.inc(count)
