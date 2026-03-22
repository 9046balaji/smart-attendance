# /opt/smartclass/src/main_pipeline.py
"""
main_pipeline.py — Edge Inference Pipeline Orchestrator
SmartClass Attendance v2.0 — Edge Node

Ref: 02_IMPLEMENTATION_ROADMAP.md §Phase 0 — main orchestrator replaces recognize.py
     03_PERFORMANCE_UPGRADE_PLAN.md §Strategy 4 — Adaptive frame skipping
     imp.md §3 Core Requirements — RTSP capture → SCRFD → ByteTrack → MobileFaceNet → FAISS → event
     04_SECURITY_COMPLIANCE.md — DPDP Act: raw video never leaves edge node; processed in-memory only

Pipeline per frame:
  [MultiCameraCapture] → detect every N frames (SCRFD)
                       → track every frame  (ByteTrack Kalman predict)
                       → recognize every M frames for unrecognized tracks (MobileFaceNet + FAISS)
                       → emit AttendanceEvent (EventSender)
                       → Prometheus metrics

Timetable auto start/stop: sessions begin/end per edge_config.yaml schedule.
"""

import json
import logging
import math
import os
import signal
import sys
import threading
import time
import uuid
from datetime import datetime
from typing import Optional

import cv2
import numpy as np
import yaml

# Local imports (all in src/)
from capture       import MultiCameraCapture, Frame
from detector      import SCRFDDetector
from face_align    import align_face
from tracker       import ByteTracker
from recognizer    import MobileFaceNetRecognizer
from faiss_search  import FAISSIndex
from event_sender  import EventSender, AttendanceEvent
from edge_metrics  import (start_metrics_server, update_pipeline_metrics,
                            update_queue_depth, increment_fallback_recognitions,
                            update_health_state)

logger = logging.getLogger(__name__)


# ── Timetable helper ──────────────────────────────────────────────────────────

class TimetableSession:
    """Tracks the current class session from edge_config.yaml timetable."""

    def __init__(self, timetable_cfg: dict):
        self._cfg     = timetable_cfg
        self._tz      = timetable_cfg.get("timezone", "Asia/Kolkata")
        self._enabled = timetable_cfg.get("enabled", False)

    def current_session(self) -> Optional[dict]:
        """Return current period dict or None if outside class hours."""
        if not self._enabled:
            return {"subject": "FREE_RUN", "class_id": "ALL",
                    "id": "free_run_" + datetime.now().strftime("%Y%m%d%H%M")}

        now  = datetime.now()
        day_name = now.strftime("%a")  # Mon, Tue, …
        hhmm = now.strftime("%H:%M")

        for sched in self._cfg.get("schedule", []):
            day_range = sched.get("day", "Mon-Fri")
            if not self._day_in_range(day_name, day_range):
                continue
            for period in sched.get("periods", []):
                if period["start"] <= hhmm < period["end"]:
                    return {
                        "subject":  period["subject"],
                        "class_id": period["class_id"],
                        "id": f"{period['class_id']}_{period['subject'].replace(' ', '_')}"
                              f"_{now.strftime('%Y-%m-%dT%H:%M')}",
                    }
        return None

    @staticmethod
    def _day_in_range(day: str, day_range: str) -> bool:
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        if "-" in day_range:
            start, end = day_range.split("-")
            s_i = days.index(start) if start in days else 0
            e_i = days.index(end)   if end   in days else 4
            d_i = days.index(day)   if day   in days else -1
            return s_i <= d_i <= e_i
        return day in day_range.split(",")


# ── Per-camera pipeline ───────────────────────────────────────────────────────

class CameraPipeline:
    """
    Processes frames from a single camera.
    Adaptive frame skipping per Performance Upgrade Plan §Strategy 4.
    """

    def __init__(self,
                 camera_id: str,
                 detector: SCRFDDetector,
                 recognizer: MobileFaceNetRecognizer,
                 faiss_index: FAISSIndex,
                 event_sender: EventSender,
                 pipeline_cfg: dict,
                 model_cfg: dict,
                 device_id: str,
                 room_id: str):
        self._camera_id   = camera_id
        self._detector    = detector
        self._recognizer  = recognizer
        self._faiss       = faiss_index
        self._sender      = event_sender
        self._device_id   = device_id
        self._room_id     = room_id

        # Frame skip config (Performance Upgrade Plan §Strategy 4)
        self._detect_every   = pipeline_cfg.get("detect_every_n_frames", 3)
        self._recognize_every = pipeline_cfg.get("recognize_every_m_frames", 5)
        self._cooldown_sec   = pipeline_cfg.get("attendance_cooldown_sec", 30)
        self._conf_threshold = model_cfg.get("detection", {}).get("conf_threshold", 0.45)
        self._nms_threshold  = model_cfg.get("detection", {}).get("nms_threshold", 0.4)

        recognition_cfg = model_cfg.get("recognition", {})
        self._primary_threshold = recognition_cfg.get(
            "primary_threshold",
            recognition_cfg.get("cosine_threshold", 0.65),
        )
        self._fallback_threshold = recognition_cfg.get("fallback_threshold", 0.55)
        self._fallback_min_consecutive = int(recognition_cfg.get("fallback_min_consecutive", 2))
        self._pose_skip_angle_deg = float(recognition_cfg.get("pose_skip_angle_deg", 45))

        # edge_config.yaml recognition block (documented keys):
        # recognition:
        #   primary_threshold: 0.65
        #   fallback_threshold: 0.55
        #   fallback_min_consecutive: 2
        #   pose_skip_angle_deg: 45

        self._tracker    = ByteTracker()
        self._frame_num  = 0

        # Deduplication: student_id → last event timestamp
        self._last_sent: dict[str, float] = {}

        # Metrics accumulators
        self._fps_counter = 0
        self._fps_ts      = time.time()
        self._current_fps = 0.0
        self._last_recognition_ts = 0.0

    def process(self, frame: Frame, session: Optional[dict]) -> dict:
        """
        Process one frame. Returns per-frame stats dict.
        """
        self._frame_num += 1
        t_start = time.time()
        detect_ms = 0.0
        recog_ms  = 0.0
        num_detected = 0
        num_recognized = 0

        # ── Detection (every N frames) ─────────────────────────────────────
        if self._frame_num % self._detect_every == 0:
            t_det = time.time()
            detections = self._detector.detect(
                frame.image, self._conf_threshold, self._nms_threshold
            )
            detect_ms   = (time.time() - t_det) * 1000
            num_detected = len(detections)
            tracks       = self._tracker.update(detections)
        else:
            tracks = self._tracker.predict()

        # ── Recognition (every M frames, only unrecognized confirmed tracks) ─
        if self._frame_num % self._recognize_every == 0 and session:
            unrecognized = self._tracker.get_unrecognized()
            for track in unrecognized:
                t_rec = time.time()
                try:
                    aligned = align_face(frame.image, track)
                    embedding = self._recognizer.get_embedding(aligned)
                    result    = self._faiss.search(embedding)
                    recog_ms  = (time.time() - t_rec) * 1000

                    primary_matched = (
                        result.matched or
                        (result.student_id and result.cosine_similarity >= self._primary_threshold)
                    )

                    if primary_matched:
                        track.student_id             = result.student_id
                        track.student_name           = result.student_name
                        track.recognition_confidence = result.cosine_similarity
                        track.is_recognized          = True
                        track.recognition_frames    += 1
                        track.pending_fallback_id = None
                        track.pending_fallback_name = None
                        track.pending_fallback_frames = 0

                        # Emit attendance event (with cooldown dedup)
                        now = time.time()
                        last = self._last_sent.get(result.student_id, 0)
                        if (now - last) >= self._cooldown_sec:
                            self._last_sent[result.student_id] = now
                            evt = AttendanceEvent(
                                device_id=self._device_id,
                                room_id=self._room_id,
                                student_id=result.student_id,
                                student_name=result.student_name,
                                confidence=result.cosine_similarity,
                                timestamp=now,
                                session_id=session["id"],
                                camera_id=self._camera_id,
                            )
                            self._sender.send(evt)
                            num_recognized += 1
                            self._last_recognition_ts = now
                            logger.info(
                                "[%s] %s (%s) conf=%.3f session=%s",
                                self._camera_id, result.student_name,
                                result.student_id, result.cosine_similarity, session["id"]
                            )
                    else:
                        # Second pass only for near-frontal faces to reduce profile-face false positives.
                        pose_angle = self._estimate_horizontal_pose_angle_deg(track)
                        if pose_angle > self._pose_skip_angle_deg:
                            track.pending_fallback_id = None
                            track.pending_fallback_name = None
                            track.pending_fallback_frames = 0
                            logger.debug(
                                "[%s] fallback skipped track=%d pose=%.1f > %.1f",
                                self._camera_id,
                                track.track_id,
                                pose_angle,
                                self._pose_skip_angle_deg,
                            )
                            continue

                        fallback_matched = (
                            bool(result.student_id) and
                            result.cosine_similarity >= self._fallback_threshold
                        )
                        if not fallback_matched:
                            track.pending_fallback_id = None
                            track.pending_fallback_name = None
                            track.pending_fallback_frames = 0
                            continue

                        if track.pending_fallback_id == result.student_id:
                            track.pending_fallback_frames += 1
                        else:
                            track.pending_fallback_id = result.student_id
                            track.pending_fallback_name = result.student_name
                            track.pending_fallback_frames = 1

                        if track.pending_fallback_frames >= self._fallback_min_consecutive:
                            track.student_id = result.student_id
                            track.student_name = result.student_name
                            track.recognition_confidence = result.cosine_similarity
                            track.is_recognized = True
                            track.recognition_frames += 1

                            track.pending_fallback_id = None
                            track.pending_fallback_name = None
                            track.pending_fallback_frames = 0

                            # Record fallback confirmation in metrics.
                            increment_fallback_recognitions()

                            now = time.time()
                            last = self._last_sent.get(result.student_id, 0)
                            if (now - last) >= self._cooldown_sec:
                                self._last_sent[result.student_id] = now
                                evt = AttendanceEvent(
                                    device_id=self._device_id,
                                    room_id=self._room_id,
                                    student_id=result.student_id,
                                    student_name=result.student_name,
                                    confidence=result.cosine_similarity,
                                    timestamp=now,
                                    session_id=session["id"],
                                    camera_id=self._camera_id,
                                )
                                self._sender.send(evt)
                                num_recognized += 1
                                self._last_recognition_ts = now
                                logger.info(
                                    "[%s][fallback] %s (%s) conf=%.3f session=%s",
                                    self._camera_id,
                                    result.student_name,
                                    result.student_id,
                                    result.cosine_similarity,
                                    session["id"],
                                )
                except Exception as exc:
                    logger.debug("Recognition error for track %d: %s", track.track_id, exc)

        # ── FPS ────────────────────────────────────────────────────────────
        self._fps_counter += 1
        elapsed = time.time() - self._fps_ts
        if elapsed >= 1.0:
            self._current_fps = self._fps_counter / elapsed
            self._fps_counter = 0
            self._fps_ts      = time.time()

        return {
            "fps":          self._current_fps,
            "detected":     num_detected,
            "recognized":   num_recognized,
            "detect_ms":    detect_ms,
            "recog_ms":     recog_ms,
            "active_tracks": len(tracks),
            "last_recognition_ts": self._last_recognition_ts,
        }

    @staticmethod
    def _estimate_horizontal_pose_angle_deg(track) -> float:
        """
        Estimate yaw-like horizontal pose angle using SCRFD 5-point landmarks.

        Heuristic: the eye x-distance shrinks as yaw increases.
        We normalize by face width and compare against an expected frontal ratio.
        """
        try:
            x1, _, x2, _ = track.bbox
            face_width = max(float(x2 - x1), 1e-6)
            left_eye_x = float(track.kps[0][0])
            right_eye_x = float(track.kps[1][0])
            eye_dx = abs(right_eye_x - left_eye_x)

            # Typical frontal ratio is around 0.35 for aligned face detections.
            frontal_eye_ratio = 0.35
            ratio = max(0.0, min((eye_dx / face_width) / frontal_eye_ratio, 1.0))
            return math.degrees(math.acos(ratio))
        except Exception:
            return 90.0


# ── Main pipeline ─────────────────────────────────────────────────────────────

class EdgePipeline:
    """Top-level pipeline coordinator for one edge node."""

    def __init__(self, config_path: str):
        with open(config_path, "r") as f:
            self._cfg = yaml.safe_load(f)

        # Device ID
        id_file = self._cfg["device"].get("id_file",
                                           "/opt/smartclass/config/device_id.txt")
        self._device_id = self._load_device_id(id_file)
        self._room_id   = self._cfg["device"].get("room_id", "UNKNOWN")

        logger.info("EdgePipeline init: device=%s room=%s", self._device_id, self._room_id)

        # Configure logging from config
        log_cfg = self._cfg.get("logging", {})
        log_level = getattr(logging, log_cfg.get("level", "INFO").upper(), logging.INFO)
        log_file = log_cfg.get("file")
        if log_file:
            os.makedirs(os.path.dirname(log_file), exist_ok=True)
            from logging.handlers import RotatingFileHandler
            handler = RotatingFileHandler(
                log_file,
                maxBytes=log_cfg.get("max_bytes", 10485760),
                backupCount=log_cfg.get("backup_count", 5),
            )
            handler.setFormatter(logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            ))
            logging.getLogger().addHandler(handler)
        logging.getLogger().setLevel(log_level)

        # Shared model instances (one detector + one recognizer for all cameras)
        ort_cfg = self._cfg.get("onnxruntime", {})
        self._detector  = SCRFDDetector(
            self._cfg["models"]["detection"]["path"], ort_cfg
        )
        self._recognizer = MobileFaceNetRecognizer(
            self._cfg["models"]["recognition"]["path"], ort_cfg
        )
        self._faiss = FAISSIndex(
            self._cfg["faiss"]["index_path"],
            self._cfg["faiss"]["student_map_path"],
            self._cfg["models"]["recognition"].get(
                "primary_threshold",
                self._cfg["models"]["recognition"].get("cosine_threshold", 0.65),
            ),
        )
        self._sender = EventSender(
            self._cfg.get("central", {}),
            self._device_id,
        )
        self._mobile_bridge = None

        mobile_cfg = self._cfg.get("mobile_bridge", {})
        if mobile_cfg.get("enabled", False):
            from mobile_bridge import MobileBridge

            self._mobile_bridge = MobileBridge(
                config=mobile_cfg,
                detector=self._detector,
                recognizer=self._recognizer,
                faiss_index=self._faiss,
                event_sender=self._sender,
                device_id=self._device_id,
            )
            self._mobile_bridge.start(port=mobile_cfg.get("port", 8080))

        self._timetable = TimetableSession(self._cfg.get("timetable", {}))
        self._capture   = MultiCameraCapture(self._cfg["cameras"])

        pipeline_cfg = self._cfg.get("pipeline", {})
        self._camera_pipelines: dict[str, CameraPipeline] = {
            cam["id"]: CameraPipeline(
                camera_id=cam["id"],
                detector=self._detector,
                recognizer=self._recognizer,
                faiss_index=self._faiss,
                event_sender=self._sender,
                pipeline_cfg=pipeline_cfg,
                model_cfg=self._cfg.get("models", {}),
                device_id=self._device_id,
                room_id=self._room_id,
            )
            for cam in self._cfg["cameras"] if cam.get("enabled", True)
        }

        if self._cfg.get("metrics", {}).get("enabled", True):
            metrics_cfg = self._cfg["metrics"]
            start_metrics_server(
                port=metrics_cfg.get("port", 9100),
                health_port=metrics_cfg.get("health_port", 8081),
                device_id=self._device_id,
                room_id=self._room_id,
                redis_cfg=self._cfg.get("central", {}).get("redis", {}),
            )

        self._running = True
        signal.signal(signal.SIGINT,  self._shutdown)
        if hasattr(signal, "SIGTERM"):
            signal.signal(signal.SIGTERM, self._shutdown)

    def run(self) -> None:
        logger.info("Starting camera capture...")
        self._capture.start()
        logger.info("Pipeline running. Press Ctrl+C to stop.")

        while self._running:
            frame = self._capture.get_frame(timeout=0.5)
            if frame is None:
                continue

            session = self._timetable.current_session()
            if session is None:
                continue    # Outside class hours — do not mark attendance

            cam_pipe = self._camera_pipelines.get(frame.camera_id)
            if cam_pipe is None:
                continue

            stats = cam_pipe.process(frame, session)
            update_pipeline_metrics(
                fps=stats["fps"],
                num_faces=stats["detected"],
                num_recognized=stats["recognized"],
                detect_ms=stats["detect_ms"],
                recog_ms=stats["recog_ms"],
                active_tracks=stats["active_tracks"],
            )
            update_health_state(
                fps=stats["fps"],
                queue_depth=0,
                active_tracks=stats["active_tracks"],
                faiss_enrolled=self._faiss.total_enrolled,
                last_recognition_ts=stats["last_recognition_ts"],
            )

        self._capture.stop()
        logger.info("EdgePipeline stopped.")

    def _shutdown(self, signum, frame) -> None:
        logger.info("Shutdown signal received (%d).", signum)
        self._running = False

    @staticmethod
    def _load_device_id(id_file: str) -> str:
        if os.path.exists(id_file):
            with open(id_file) as f:
                return f.read().strip()
        device_id = "EDGE-" + str(uuid.uuid4())[:8].upper()
        os.makedirs(os.path.dirname(id_file), exist_ok=True)
        with open(id_file, "w") as f:
            f.write(device_id)
        logger.info("Generated new device ID: %s → %s", device_id, id_file)
        return device_id


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    parser = argparse.ArgumentParser(description="SmartClass Edge Node")
    parser.add_argument("--config", default="/opt/smartclass/config/edge_config.yaml",
                        help="Path to edge_config.yaml")
    args = parser.parse_args()

    pipeline = EdgePipeline(args.config)
    pipeline.run()
