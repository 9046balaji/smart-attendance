"""
Edge Node Diagnostics Agent - Diagnostic Tools & Simulated State

Contains the EdgeNodeState simulation class and all 9 diagnostic tool functions
for troubleshooting face recognition pipelines on classroom edge devices.
"""

import random
from datetime import datetime, timedelta

# ============================================================================
# SIMULATED EDGE NODE STATE
# ============================================================================


class EdgeNodeState:
    """Simulates the state of an edge node for demonstration purposes."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.fps = round(random.uniform(18, 28), 1)
        self.detection_latency = round(random.uniform(12, 45), 1)
        self.recognition_latency = round(random.uniform(25, 80), 1)
        self.active_tracks = random.randint(0, 15)
        self.cpu_temp = round(random.uniform(55, 78), 1)
        self.memory_usage = round(random.uniform(45, 85), 1)
        self.offline_queue_depth = random.randint(0, 50)
        self.events_sent = random.randint(100, 5000)
        self.events_failed = random.randint(0, 25)
        self.faces_detected = random.randint(50, 2000)
        self.faces_recognized = random.randint(30, 1800)
        self.recognition_confidence_avg = round(random.uniform(0.65, 0.95), 3)
        self.faiss_index_size = random.randint(50, 500)
        self.model_loaded = True
        self.redis_connected = random.choice([True, True, True, False])
        self.camera_active = True
        self.last_event_time = datetime.now() - timedelta(
            seconds=random.randint(1, 300)
        )

        # Configuration
        self.config = {
            "pipeline": {
                "detect_every_n_frames": 3,
                "recognize_every_n_frames": 5,
                "idle_mode": {"enabled": True, "timeout_seconds": 30, "fps_target": 5},
            },
            "models": {
                "detector": {
                    "path": "models/scrfd_2.5g.onnx",
                    "conf_threshold": 0.5,
                    "nms_threshold": 0.4,
                    "input_size": [640, 640],
                    "execution_provider": "CPUExecutionProvider",
                },
                "recognizer": {
                    "path": "models/mobilefacenet_v2.onnx",
                    "embedding_dim": 512,
                    "input_size": [112, 112],
                },
            },
            "faiss": {
                "index_path": "data/student_index.faiss",
                "cosine_threshold": 0.45,
                "nprobe": 10,
                "use_gpu": False,
            },
            "tracker": {
                "track_thresh": 0.5,
                "track_buffer": 30,
                "match_thresh": 0.8,
                "max_time_lost": 60,
            },
            "identity": {
                "min_evidence_count": 3,
                "consensus_threshold": 0.75,
                "cooldown_seconds": 300,
                "max_evidence_age_seconds": 10,
            },
            "cameras": [
                {
                    "id": "cam_01",
                    "source": "/dev/video0",
                    "type": "usb",
                    "resolution": [1280, 720],
                    "fps": 30,
                }
            ],
            "redis": {
                "host": "192.168.1.100",
                "port": 6379,
                "stream_key": "smartclass:attendance",
                "max_retries": 3,
            },
            "http_fallback": {
                "url": "https://api.smartclass.edu/v1/attendance",
                "timeout_seconds": 5,
                "batch_size": 10,
            },
            "offline_queue": {
                "db_path": "data/offline_queue.db",
                "max_size_mb": 100,
                "retry_interval_seconds": 60,
            },
            "quality_gate": {
                "min_face_size": 80,
                "min_quality_score": 0.3,
                "max_blur_score": 100,
                "min_brightness": 40,
                "max_brightness": 220,
            },
        }

        # Simulated error log
        self.errors = [
            {
                "timestamp": "2024-03-15T10:23:45",
                "level": "WARN",
                "component": "recognizer",
                "message": "Low quality face crop rejected (quality=0.18)",
            },
            {
                "timestamp": "2024-03-15T10:24:12",
                "level": "ERROR",
                "component": "event_sender",
                "message": "Redis connection timeout after 5s",
            },
            {
                "timestamp": "2024-03-15T10:25:01",
                "level": "WARN",
                "component": "tracker",
                "message": "Track #47 lost after 60 frames without update",
            },
        ]

    def get_metrics(self):
        # Slightly vary metrics each call
        return {
            "smartclass_edge_fps": round(self.fps + random.uniform(-2, 2), 1),
            "smartclass_detection_latency_ms": round(
                self.detection_latency + random.uniform(-5, 5), 1
            ),
            "smartclass_recognition_latency_ms": round(
                self.recognition_latency + random.uniform(-10, 10), 1
            ),
            "smartclass_tracking_active_tracks": max(
                0, self.active_tracks + random.randint(-3, 3)
            ),
            "smartclass_cpu_temp_celsius": round(
                self.cpu_temp + random.uniform(-2, 2), 1
            ),
            "smartclass_memory_usage_percent": round(
                self.memory_usage + random.uniform(-3, 3), 1
            ),
            "smartclass_offline_queue_depth": max(
                0, self.offline_queue_depth + random.randint(-5, 5)
            ),
            "smartclass_events_sent_total": self.events_sent + random.randint(0, 10),
            "smartclass_events_failed_total": self.events_failed + random.randint(0, 2),
            "smartclass_faces_detected_total": self.faces_detected
            + random.randint(0, 20),
            "smartclass_faces_recognized_total": self.faces_recognized
            + random.randint(0, 15),
            "smartclass_recognition_confidence_avg": round(
                self.recognition_confidence_avg + random.uniform(-0.05, 0.05), 3
            ),
        }

    def get_pipeline_status(self):
        return {
            "status": "running" if self.camera_active else "stopped",
            "uptime_hours": round(random.uniform(1, 72), 1),
            "camera_active": self.camera_active,
            "detector_loaded": self.model_loaded,
            "recognizer_loaded": self.model_loaded,
            "faiss_index_loaded": True,
            "faiss_index_vectors": self.faiss_index_size,
            "redis_connected": self.redis_connected,
            "current_fps": round(self.fps + random.uniform(-2, 2), 1),
            "active_tracks": max(0, self.active_tracks + random.randint(-2, 2)),
            "last_recognition_event": self.last_event_time.isoformat(),
        }

    def get_error_log(self, n=10):
        return self.errors[-n:]

    def check_detection(self):
        return {
            "model": "SCRFD-2.5G",
            "model_path": self.config["models"]["detector"]["path"],
            "model_loaded": self.model_loaded,
            "execution_provider": self.config["models"]["detector"][
                "execution_provider"
            ],
            "conf_threshold": self.config["models"]["detector"]["conf_threshold"],
            "nms_threshold": self.config["models"]["detector"]["nms_threshold"],
            "input_size": self.config["models"]["detector"]["input_size"],
            "avg_latency_ms": round(self.detection_latency + random.uniform(-3, 3), 1),
            "detections_per_frame_avg": round(random.uniform(0.5, 5.0), 2),
            "false_positive_rate_estimate": round(random.uniform(0.01, 0.08), 3),
        }

    def check_recognition(self):
        return {
            "model": "MobileFaceNet-v2",
            "model_path": self.config["models"]["recognizer"]["path"],
            "model_loaded": self.model_loaded,
            "embedding_dim": self.config["models"]["recognizer"]["embedding_dim"],
            "faiss_threshold": self.config["faiss"]["cosine_threshold"],
            "avg_latency_ms": round(
                self.recognition_latency + random.uniform(-5, 5), 1
            ),
            "avg_confidence": round(self.recognition_confidence_avg, 3),
            "quality_gate_rejection_rate": round(random.uniform(0.1, 0.4), 2),
            "faces_below_threshold": random.randint(5, 50),
            "index_vectors": self.faiss_index_size,
        }

    def check_tracking(self):
        return {
            "algorithm": "ByteTrack",
            "active_tracks": max(0, self.active_tracks + random.randint(-2, 2)),
            "track_thresh": self.config["tracker"]["track_thresh"],
            "track_buffer": self.config["tracker"]["track_buffer"],
            "match_thresh": self.config["tracker"]["match_thresh"],
            "tracks_created_last_minute": random.randint(2, 20),
            "tracks_lost_last_minute": random.randint(1, 10),
            "avg_track_duration_frames": random.randint(30, 200),
            "id_switch_rate": round(random.uniform(0.01, 0.1), 3),
        }

    def check_event_transmission(self):
        return {
            "redis_connected": self.redis_connected,
            "redis_host": self.config["redis"]["host"],
            "redis_stream_key": self.config["redis"]["stream_key"],
            "events_sent_total": self.events_sent,
            "events_failed_total": self.events_failed,
            "offline_queue_depth": self.offline_queue_depth,
            "http_fallback_available": True,
            "last_successful_event": self.last_event_time.isoformat(),
            "avg_delivery_latency_ms": round(random.uniform(5, 50), 1),
        }

    def check_identity_engine(self):
        return {
            "min_evidence_count": self.config["identity"]["min_evidence_count"],
            "consensus_threshold": self.config["identity"]["consensus_threshold"],
            "cooldown_seconds": self.config["identity"]["cooldown_seconds"],
            "pending_identities": random.randint(0, 5),
            "resolved_last_minute": random.randint(0, 15),
            "avg_evidence_per_resolution": round(random.uniform(3, 8), 1),
            "avg_confidence_at_resolution": round(random.uniform(0.78, 0.95), 3),
            "cooldown_blocked_events": random.randint(0, 10),
        }


# ============================================================================
# TOOL REGISTRY
# ============================================================================


def build_tools_registry(edge_state: EdgeNodeState) -> dict:
    """Build the tools dictionary for a given EdgeNodeState instance."""
    return {
        "get_pipeline_status": {
            "description": "Get overall pipeline status including component health",
            "fn": edge_state.get_pipeline_status,
        },
        "get_metrics": {
            "description": "Get current Prometheus metrics from the edge node",
            "fn": edge_state.get_metrics,
        },
        "check_detection": {
            "description": "Check face detection subsystem (SCRFD model status and performance)",
            "fn": edge_state.check_detection,
        },
        "check_recognition": {
            "description": "Check face recognition subsystem (MobileFaceNet, FAISS index)",
            "fn": edge_state.check_recognition,
        },
        "check_tracking": {
            "description": "Check ByteTrack face tracking subsystem",
            "fn": edge_state.check_tracking,
        },
        "check_event_transmission": {
            "description": "Check event delivery (Redis Streams, HTTP fallback, offline queue)",
            "fn": edge_state.check_event_transmission,
        },
        "check_identity_engine": {
            "description": "Check identity evidence engine status",
            "fn": edge_state.check_identity_engine,
        },
        "get_error_log": {
            "description": "Get recent error log entries",
            "fn": edge_state.get_error_log,
        },
        "get_config": {
            "description": "Get current edge_config.yaml configuration",
            "fn": lambda: edge_state.config,
        },
    }


# ============================================================================
# TOOL SELECTION LOGIC
# ============================================================================


def determine_tools_to_call(message: str) -> list:
    """
    Determine which diagnostic tools to call based on user message.

    NOTE: This is a RULE-BASED system using keyword matching, NOT an LLM agent.
    Despite the system prompt claiming LLM capabilities, this function uses
    simple keyword rules to select tools. For true LLM-based tool selection,
    this would need to be replaced with a smolagents ToolCallingAgent.
    """
    message_lower = message.lower()
    tools_to_call = []

    # Status/overview queries
    if any(
        w in message_lower
        for w in ["status", "overview", "health", "running", "working"]
    ):
        tools_to_call.append("get_pipeline_status")
        tools_to_call.append("get_metrics")

    # FPS/Performance queries
    if any(
        w in message_lower
        for w in [
            "fps",
            "slow",
            "performance",
            "speed",
            "bottleneck",
            "optimize",
            "latency",
        ]
    ):
        tools_to_call.append("get_metrics")
        tools_to_call.append("get_pipeline_status")

    # Detection queries
    if any(
        w in message_lower
        for w in [
            "detect",
            "scrfd",
            "no faces",
            "false positive",
            "bounding box",
            "camera",
        ]
    ):
        tools_to_call.append("check_detection")

    # Recognition queries
    if any(
        w in message_lower
        for w in [
            "recogni",
            "embed",
            "faiss",
            "identity",
            "threshold",
            "mobilefacenet",
            "confidence",
            "not recognized",
            "never recognized",
        ]
    ):
        tools_to_call.append("check_recognition")

    # Tracking queries
    if any(
        w in message_lower
        for w in ["track", "bytetrack", "id switch", "lost", "duplicate"]
    ):
        tools_to_call.append("check_tracking")

    # Event/transmission queries
    if any(
        w in message_lower
        for w in [
            "event",
            "redis",
            "queue",
            "transmit",
            "send",
            "offline",
            "http",
            "delivery",
        ]
    ):
        tools_to_call.append("check_event_transmission")

    # Identity engine queries
    if any(
        w in message_lower
        for w in ["evidence", "consensus", "cooldown", "identity engine", "fusion"]
    ):
        tools_to_call.append("check_identity_engine")

    # Error queries
    if any(
        w in message_lower
        for w in ["error", "fail", "crash", "exception", "log", "warn"]
    ):
        tools_to_call.append("get_error_log")

    # Config queries
    if any(
        w in message_lower
        for w in ["config", "setting", "parameter", "yaml", "threshold"]
    ):
        tools_to_call.append("get_config")

    # Default: get metrics and status if nothing specific matched
    if not tools_to_call:
        tools_to_call.append("get_pipeline_status")
        tools_to_call.append("get_metrics")

    return list(dict.fromkeys(tools_to_call))  # deduplicate preserving order


# ============================================================================
# FAULT INJECTION
# ============================================================================


def inject_fault(edge_state: EdgeNodeState, fault_type: str) -> str:
    """Inject a simulated fault for testing diagnostics."""
    if fault_type == "Low FPS":
        edge_state.fps = round(random.uniform(1, 5), 1)
        edge_state.detection_latency = round(random.uniform(80, 150), 1)
        edge_state.recognition_latency = round(random.uniform(150, 300), 1)
        return "⚠️ Injected: Low FPS condition (heavy processing load)"
    elif fault_type == "Redis Disconnect":
        edge_state.redis_connected = False
        edge_state.offline_queue_depth = random.randint(50, 200)
        return "⚠️ Injected: Redis disconnected, events queuing locally"
    elif fault_type == "No Recognitions":
        edge_state.recognition_confidence_avg = 0.25
        edge_state.faces_recognized = 0
        edge_state.config["faiss"]["cosine_threshold"] = 0.85
        return "⚠️ Injected: Recognition threshold too high, no matches"
    elif fault_type == "High Temperature":
        edge_state.cpu_temp = round(random.uniform(82, 95), 1)
        edge_state.fps = round(random.uniform(5, 12), 1)
        return "⚠️ Injected: CPU thermal throttling"
    elif fault_type == "Tracking Chaos":
        edge_state.active_tracks = random.randint(30, 50)
        edge_state.config["tracker"]["track_thresh"] = 0.2
        return "⚠️ Injected: Too many ghost tracks (low threshold)"
    return "Unknown fault type"
