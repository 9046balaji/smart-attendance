# /opt/smartclass/src/main_pipeline.py
"""
main_pipeline.py - Edge inference pipeline orchestrator.
"""

import logging
import os
import signal
import time
import uuid
from datetime import datetime
from typing import Optional

import yaml

from capture import MultiCameraCapture, Frame
from detector import SCRFDDetector
from edge_metrics import (
    start_metrics_server,
    update_health_state,
    update_pipeline_metrics,
)
from event_sender import AttendanceEvent, EventSender
from face_align import align_face
from face_quality import FaceQualityScorer
from faiss_search import FAISSIndex
from recognizer import MobileFaceNetRecognizer
from review_queue import ReviewQueue
from tracker import ByteTracker

logger = logging.getLogger(__name__)


class TimetableSession:
    """Tracks current class session from edge timetable config."""

    def __init__(self, timetable_cfg: dict):
        self._cfg = timetable_cfg
        self._enabled = timetable_cfg.get("enabled", False)

    def current_session(self) -> Optional[dict]:
        if not self._enabled:
            return {
                "subject": "FREE_RUN",
                "class_id": "ALL",
                "id": "free_run_" + datetime.now().strftime("%Y%m%d%H%M"),
            }

        now = datetime.now()
        day_name = now.strftime("%a")
        hhmm = now.strftime("%H:%M")

        for sched in self._cfg.get("schedule", []):
            day_range = sched.get("day", "Mon-Fri")
            if not self._day_in_range(day_name, day_range):
                continue
            for period in sched.get("periods", []):
                if period["start"] <= hhmm < period["end"]:
                    return {
                        "subject": period["subject"],
                        "class_id": period["class_id"],
                        "id": f"{period['class_id']}_{period['subject'].replace(' ', '_')}_{now.strftime('%Y-%m-%dT%H:%M')}",
                    }
        return None

    @staticmethod
    def _day_in_range(day: str, day_range: str) -> bool:
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        if "-" in day_range:
            start, end = day_range.split("-")
            s_i = days.index(start) if start in days else 0
            e_i = days.index(end) if end in days else 4
            d_i = days.index(day) if day in days else -1
            return s_i <= d_i <= e_i
        return day in day_range.split(",")


class CameraPipeline:
    """Per-camera frame processor."""

    def __init__(
        self,
        camera_id: str,
        detector: SCRFDDetector,
        recognizer: MobileFaceNetRecognizer,
        faiss_index: FAISSIndex,
        event_sender: EventSender,
        pipeline_cfg: dict,
        model_cfg: dict,
        device_id: str,
        room_id: str,
    ):
        self._camera_id = camera_id
        self._detector = detector
        self._recognizer = recognizer
        self._faiss = faiss_index
        self._sender = event_sender
        self._device_id = device_id
        self._room_id = room_id

        self._detect_every_base = int(pipeline_cfg.get("detect_every_n_frames", 3))
        self._recognize_every_base = int(pipeline_cfg.get("recognize_every_m_frames", 5))
        self._idle_no_face_sec = float(pipeline_cfg.get("idle_no_face_sec", 5))
        self._idle_detect_every = int(
            pipeline_cfg.get("idle_detect_every_n_frames", max(self._detect_every_base, 10))
        )
        self._idle_recognize_every = int(
            pipeline_cfg.get("idle_recognize_every_m_frames", max(self._recognize_every_base, 20))
        )
        self._cooldown_sec = float(pipeline_cfg.get("attendance_cooldown_sec", 30))
        self._max_frame_age_sec = float(pipeline_cfg.get("max_frame_age_sec", 0.5))
        self._attempt_min_interval_sec = float(
            pipeline_cfg.get("recognition_attempt_min_interval_sec", 0.75)
        )

        det_cfg = model_cfg.get("detection", {})
        self._conf_threshold = float(det_cfg.get("conf_threshold", 0.45))
        self._nms_threshold = float(det_cfg.get("nms_threshold", 0.4))

        # Multi-scale detection config
        self._multi_scale_enabled = bool(det_cfg.get("multi_scale_enabled", False))
        self._det_scales = det_cfg.get("scales", [0.5, 0.75, 1.0, 1.5])
        self._tile_size = det_cfg.get("tile_size", None)
        self._tile_overlap = float(det_cfg.get("tile_overlap", 0.2))

        recognition_cfg = model_cfg.get("recognition", {})
        self._accept_threshold = float(
            recognition_cfg.get(
                "accept_threshold",
                recognition_cfg.get("primary_threshold", recognition_cfg.get("cosine_threshold", 0.65)),
            )
        )
        self._margin_threshold = float(recognition_cfg.get("margin_threshold", 0.08))

        # Quality scoring config
        self._quality_enabled = bool(pipeline_cfg.get("quality_scoring_enabled", False))
        self._quality_scorer = FaceQualityScorer(
            min_reject=float(pipeline_cfg.get("quality_min_reject", 0.25)),
            min_preferred=float(pipeline_cfg.get("quality_min_preferred", 0.50)),
            min_face_px=int(pipeline_cfg.get("min_face_pixels", 24)),
        ) if self._quality_enabled else None

        # Temporal aggregation config
        self._temporal_enabled = bool(pipeline_cfg.get("temporal_aggregation_enabled", False))
        self._candidate_accept_threshold = float(pipeline_cfg.get("candidate_accept_threshold", 0.45))
        self._candidate_margin_threshold = float(pipeline_cfg.get("candidate_margin_threshold", 0.04))
        self._min_confirm_frames = int(pipeline_cfg.get("min_confirm_frames", 3))
        self._final_similarity_threshold = float(pipeline_cfg.get("final_similarity_threshold", 0.55))
        self._final_margin_threshold = float(pipeline_cfg.get("final_margin_threshold", 0.05))
        self._id_stability_ratio = float(pipeline_cfg.get("id_stability_ratio", 0.70))

        # Review queue config
        self._review_enabled = bool(pipeline_cfg.get("review_queue_enabled", False))
        self._review_queue = ReviewQueue(
            similarity_low=float(pipeline_cfg.get("review_similarity_low", 0.40)),
            similarity_high=float(pipeline_cfg.get("review_similarity_high", 0.55)),
        ) if self._review_enabled else None

        self._tracker = ByteTracker()
        self._frame_num = 0
        self._last_sent: dict[str, float] = {}

        self._fps_counter = 0
        self._fps_ts = time.time()
        self._current_fps = 0.0
        self._last_recognition_ts = 0.0
        self._last_activity_ts = time.time()

    def process(self, frame: Frame, session: Optional[dict]) -> dict:
        self._frame_num += 1
        now = time.time()

        frame_age_sec = max(0.0, now - float(frame.timestamp))
        if frame_age_sec > self._max_frame_age_sec:
            logger.debug(
                "[%s] dropping stale frame=%d age=%.3fs",
                self._camera_id,
                frame.frame_num,
                frame_age_sec,
            )
            return {
                "fps": self._current_fps,
                "detected": 0,
                "recognized": 0,
                "detect_ms": 0.0,
                "recog_ms": 0.0,
                "active_tracks": len(self._tracker.active_tracks),
                "last_recognition_ts": self._last_recognition_ts,
                "clock_valid": self._is_clock_valid(),
                "idle_mode": (now - self._last_activity_ts) >= self._idle_no_face_sec,
                "frame_age_sec": frame_age_sec,
                "stale_dropped": True,
            }

        idle_mode = (now - self._last_activity_ts) >= self._idle_no_face_sec
        detect_every = self._idle_detect_every if idle_mode else self._detect_every_base
        recognize_every = self._idle_recognize_every if idle_mode else self._recognize_every_base

        detect_ms = 0.0
        recog_ms = 0.0
        num_detected = 0
        num_recognized = 0
        clock_valid = self._is_clock_valid()

        if self._frame_num % max(1, detect_every) == 0:
            t_det = time.time()
            if self._multi_scale_enabled:
                detections = self._detector.detect_multiscale(
                    frame.image, self._conf_threshold, self._nms_threshold,
                    scales=self._det_scales, tile_size=self._tile_size,
                    tile_overlap=self._tile_overlap,
                )
            else:
                detections = self._detector.detect(frame.image, self._conf_threshold, self._nms_threshold)
            detect_ms = (time.time() - t_det) * 1000.0
            num_detected = len(detections)
            tracks = self._tracker.update(detections)
        else:
            tracks = self._tracker.predict()

        if self._frame_num % max(1, recognize_every) == 0 and session:
            # Get tracks that need recognition (not yet confirmed)
            unrecognized = [
                t for t in self._tracker.get_unrecognized()
                if not t.temporal_confirmed
            ]
            candidate_tracks = []
            aligned_faces = []
            quality_scores = []

            for track in unrecognized:
                if not self._can_attempt_recognition(track, now):
                    continue
                if not self._is_track_geometry_valid(track):
                    continue
                try:
                    aligned = align_face(frame.image, track)

                    # Quality scoring gate
                    if self._quality_enabled and self._quality_scorer:
                        qr = self._quality_scorer.score(aligned, track.bbox, track.kps)
                        if qr.rejected:
                            logger.debug(
                                "[%s] quality reject track=%d reason=%s score=%.3f",
                                self._camera_id, track.track_id,
                                qr.reject_reason, qr.quality_score,
                            )
                            continue
                        quality_scores.append(qr.quality_score)
                    else:
                        quality_scores.append(1.0)

                    aligned_faces.append(aligned)
                    candidate_tracks.append(track)
                except Exception as exc:
                    logger.debug("Alignment error for track %d: %s", track.track_id, exc)

            if aligned_faces:
                t_rec = time.time()
                
                # Use Ensemble subsystem natively if provided
                if hasattr(self._recognizer, 'process_batch'):
                    face_bbox_kps_batch = [(track.kps, track.bbox) for track in candidate_tracks]
                    batch_results = self._recognizer.process_batch(aligned_faces, self._accept_threshold, face_bbox_kps_batch, top_k=2)
                else:
                    embeddings = self._recognizer.get_embeddings_batch(aligned_faces)
                    batch_results = self._faiss.search_batch(embeddings, top_k=2)
                    
                recog_ms = (time.time() - t_rec) * 1000.0

                for i, (track, result) in enumerate(zip(candidate_tracks, batch_results)):
                    track.last_attempt_ts = now
                    if not result.candidates:
                        track.failed_attempts += 1
                        continue

                    top1 = result.candidates[0]
                    top2_sim = result.candidates[1].cosine_similarity if len(result.candidates) > 1 else -1.0
                    margin = top1.cosine_similarity - top2_sim if len(result.candidates) > 1 else 1.0
                    quality = quality_scores[i] if i < len(quality_scores) else 1.0

                    # ── Temporal Aggregation Path ──────────────────────────
                    if self._temporal_enabled:
                        # Relaxed candidate gate for temporal aggregation
                        if self._passes_recognition_gate(
                            top1_student_id=top1.student_id,
                            top1_similarity=top1.cosine_similarity,
                            top2_similarity=top2_sim,
                            accept_threshold=self._candidate_accept_threshold,
                            margin_threshold=self._candidate_margin_threshold,
                        ):
                            track.add_candidate_vote(
                                top1.student_id, top1.student_name,
                                top1.cosine_similarity, margin, quality,
                            )
                        else:
                            track.failed_attempts += 1
                            # Check review queue for borderline
                            if self._review_enabled and self._review_queue:
                                if self._review_queue.should_review(top1.cosine_similarity):
                                    self._review_queue.add(
                                        track_id=track.track_id,
                                        camera_id=self._camera_id,
                                        quality_score=quality,
                                        candidates=[{
                                            "student_id": c.student_id,
                                            "student_name": c.student_name,
                                            "similarity": c.cosine_similarity,
                                        } for c in result.candidates],
                                        crop=aligned_faces[i] if i < len(aligned_faces) else None,
                                        session_id=session.get("id", ""),
                                    )
                            continue

                        # Evaluate accumulated evidence
                        confirmed, sid, sname, avg_sim, avg_margin = track.evaluate_identity(
                            min_confirm_frames=self._min_confirm_frames,
                            final_similarity_threshold=self._final_similarity_threshold,
                            final_margin_threshold=self._final_margin_threshold,
                            id_stability_ratio=self._id_stability_ratio,
                        )

                        if not confirmed:
                            continue

                        # Temporal confirmation successful
                        track.temporal_confirmed = True
                        track.temporal_student_id = sid
                        track.temporal_student_name = sname
                        track.temporal_confidence = avg_sim
                        track.student_id = sid
                        track.student_name = sname
                        track.recognition_confidence = avg_sim
                        track.is_recognized = True
                        track.recognition_frames = track.total_candidate_votes
                        track.failed_attempts = 0

                        logger.info(
                            "[%s] TEMPORAL CONFIRMED: %s (%s) avg_sim=%.3f avg_margin=%.3f votes=%d",
                            self._camera_id, sname, sid, avg_sim, avg_margin,
                            track.total_candidate_votes,
                        )

                    else:
                        # ── Legacy Single-Frame Path ──────────────────────
                        if not self._passes_recognition_gate(
                            top1_student_id=top1.student_id,
                            top1_similarity=top1.cosine_similarity,
                            top2_similarity=top2_sim,
                            accept_threshold=self._accept_threshold,
                            margin_threshold=self._margin_threshold,
                        ):
                            track.failed_attempts += 1
                            logger.debug(
                                "[%s] reject track=%d top1=%.3f top2=%.3f margin=%.3f",
                                self._camera_id, track.track_id,
                                top1.cosine_similarity, top2_sim, margin,
                            )
                            continue

                        track.student_id = top1.student_id
                        track.student_name = top1.student_name
                        track.recognition_confidence = top1.cosine_similarity
                        track.is_recognized = True
                        track.recognition_frames += 1
                        track.failed_attempts = 0

                    # ── Emit Attendance Event ─────────────────────────────
                    emit_ts = time.time()
                    last = self._last_sent.get(track.student_id, 0.0)
                    if (emit_ts - last) < self._cooldown_sec:
                        continue

                    self._last_sent[track.student_id] = emit_ts
                    if not clock_valid:
                        logger.warning(
                            "[%s] dropping event due to invalid clock student=%s ts=%.2f",
                            self._camera_id, track.student_id, emit_ts,
                        )
                        continue

                    evt = AttendanceEvent(
                        device_id=self._device_id,
                        room_id=self._room_id,
                        student_id=track.student_id,
                        student_name=None,
                        confidence=track.recognition_confidence,
                        timestamp=emit_ts,
                        session_id=session["id"],
                        camera_id=self._camera_id,
                    )
                    self._sender.send(evt)
                    num_recognized += 1
                    self._last_recognition_ts = emit_ts

                    logger.info(
                        "[%s] %s (%s) conf=%.3f margin=%.3f session=%s",
                        self._camera_id, track.student_name, track.student_id,
                        track.recognition_confidence, margin, session["id"],
                    )

        if num_detected > 0 or num_recognized > 0 or len(tracks) > 0:
            self._last_activity_ts = time.time()

        self._fps_counter += 1
        elapsed = time.time() - self._fps_ts
        if elapsed >= 1.0:
            self._current_fps = self._fps_counter / elapsed
            self._fps_counter = 0
            self._fps_ts = time.time()

        return {
            "fps": self._current_fps,
            "detected": num_detected,
            "recognized": num_recognized,
            "detect_ms": detect_ms,
            "recog_ms": recog_ms,
            "active_tracks": len(tracks),
            "last_recognition_ts": self._last_recognition_ts,
            "clock_valid": clock_valid,
            "idle_mode": idle_mode,
            "frame_age_sec": frame_age_sec,
            "stale_dropped": False,
        }

    def _can_attempt_recognition(self, track, now_ts: float) -> bool:
        """Throttle repeated embedding attempts for the same failing track."""
        last = float(getattr(track, "last_attempt_ts", 0.0) or 0.0)
        if last <= 0:
            return True
        return (now_ts - last) >= self._attempt_min_interval_sec

    @staticmethod
    def _passes_recognition_gate(
        top1_student_id: str,
        top1_similarity: float,
        top2_similarity: float,
        accept_threshold: float,
        margin_threshold: float,
    ) -> bool:
        if not top1_student_id:
            return False
        if top1_similarity < accept_threshold:
            return False
        margin = top1_similarity - top2_similarity
        return margin >= margin_threshold

    @staticmethod
    def _is_track_geometry_valid(track) -> bool:
        """Pose/quality gate using keypoint spread rather than bbox ratio heuristics."""
        try:
            x1, y1, x2, y2 = [float(v) for v in track.bbox]
            width = max(x2 - x1, 1e-6)
            height = max(y2 - y1, 1e-6)

            left_eye = track.kps[0]
            right_eye = track.kps[1]
            nose = track.kps[2]

            eye_dx_ratio = abs(float(right_eye[0]) - float(left_eye[0])) / width
            eye_dy_ratio = abs(float(right_eye[1]) - float(left_eye[1])) / height
            eyes_mid_x = (float(left_eye[0]) + float(right_eye[0])) / 2.0
            nose_mid_x_ratio = abs(float(nose[0]) - eyes_mid_x) / width

            return (
                0.18 <= eye_dx_ratio <= 0.60
                and eye_dy_ratio <= 0.12
                and nose_mid_x_ratio <= 0.18
            )
        except Exception:
            return False

    @staticmethod
    def _is_clock_valid() -> bool:
        return datetime.utcnow().year >= 2024


class EdgePipeline:
    """Top-level pipeline coordinator for one edge node."""

    def __init__(self, config_path: str):
        with open(config_path, "r", encoding="utf-8") as f:
            self._cfg = yaml.safe_load(f)

        id_file = self._cfg["device"].get("id_file", "/opt/smartclass/config/device_id.txt")
        self._device_id = self._load_device_id(id_file)
        self._room_id = self._cfg["device"].get("room_id", "UNKNOWN")

        logger.info("EdgePipeline init: device=%s room=%s", self._device_id, self._room_id)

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
            handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S",
                )
            )
            logging.getLogger().addHandler(handler)
        logging.getLogger().setLevel(log_level)

        ort_cfg = self._cfg.get("onnxruntime", {})
        self._detector = SCRFDDetector(self._cfg["models"]["detection"]["path"], ort_cfg)
        self._recognizer = MobileFaceNetRecognizer(self._cfg["models"]["recognition"]["path"], ort_cfg)
        self._faiss = FAISSIndex(
            self._cfg["faiss"]["index_path"],
            self._cfg["faiss"]["student_map_path"],
            self._cfg["models"]["recognition"].get(
                "primary_threshold", self._cfg["models"]["recognition"].get("cosine_threshold", 0.65)
            ),
            expected_model=os.path.basename(self._cfg["models"]["recognition"]["path"]),
            expected_embedding_dim=self._cfg["models"]["recognition"].get("embedding_dim", 512),
        )
        section_index_path = self._cfg.get("faiss", {}).get("section_index_path")
        section_map_path = self._cfg.get("faiss", {}).get("section_student_map_path")
        if section_index_path and section_map_path:
            self._faiss.load_section_scope(section_index_path, section_map_path)

        self._sender = EventSender(self._cfg.get("central", {}), self._device_id)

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
        self._capture = MultiCameraCapture(self._cfg["cameras"])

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
            for cam in self._cfg["cameras"]
            if cam.get("enabled", True)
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
        signal.signal(signal.SIGINT, self._shutdown)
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
                continue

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
                clock_valid=stats.get("clock_valid", True),
            )

        self._capture.stop()
        logger.info("EdgePipeline stopped.")

    def _shutdown(self, signum, frame) -> None:
        logger.info("Shutdown signal received (%d).", signum)
        self._running = False

    @staticmethod
    def _load_device_id(id_file: str) -> str:
        if os.path.exists(id_file):
            with open(id_file, "r", encoding="utf-8") as f:
                return f.read().strip()

        device_id = "EDGE-" + str(uuid.uuid4())[:8].upper()
        id_dir = os.path.dirname(id_file)
        if id_dir:
            os.makedirs(id_dir, exist_ok=True)
        with open(id_file, "w", encoding="utf-8") as f:
            f.write(device_id)
        logger.info("Generated new device ID: %s -> %s", device_id, id_file)
        return device_id


if __name__ == "__main__":
    import argparse

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    parser = argparse.ArgumentParser(description="SmartClass Edge Node")
    parser.add_argument("--config", default="/opt/smartclass/config/edge_config.yaml", help="Path to edge_config.yaml")
    args = parser.parse_args()

    pipeline = EdgePipeline(args.config)
    pipeline.run()
