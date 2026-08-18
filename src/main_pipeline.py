# /opt/smartclass/src/main_pipeline.py
"""
main_pipeline.py - Edge inference pipeline orchestrator.
"""

import logging
import os
import signal
import time
import uuid
from datetime import datetime, timezone

import cv2
import numpy as np
import yaml

from src.core.event_sender import AttendanceEvent, EventSender
from src.core.metrics import (
    start_metrics_server,
    update_health_state,
    update_pipeline_metrics,
)
from src.decision.evidence import IdentityEvidenceEngine
from src.decision.review_queue import ReviewQueue
from src.recognition.recognizer import MobileFaceNetRecognizer
from src.tracking.capture import Frame, MultiCameraCapture
from src.tracking.tracker import ByteTracker
from src.vision.alignment import align_face
from src.vision.detector import SCRFDDetector
from src.vision.enhancement import enhance_face as _enhance_face
from src.vision.faiss_search import FAISSIndex
from src.vision.liveness import TemporalLivenessChecker
from src.vision.quality import FaceQualityScorer

logger = logging.getLogger(__name__)


class TimetableSession:
    """Tracks current class session from edge timetable config."""

    def __init__(self, timetable_cfg: dict):
        self._cfg = timetable_cfg
        self._enabled = timetable_cfg.get("enabled", False)

    def current_session(self) -> dict | None:
        if not self._enabled:
            # Q-5 fix: stable session_id for the whole day in FREE_RUN mode
            session_date = datetime.now().strftime("%Y-%m-%d")
            return {
                "subject": "FREE_RUN",
                "class_id": "ALL",
                "id": f"free_run_{session_date}",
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
                    # Q-5 fix: use period's scheduled START time (stable for entire period duration)
                    # instead of now.strftime('%H:%M') which changes every minute and can split
                    # events from the same class session across two session_ids at minute boundaries.
                    session_date = now.strftime("%Y-%m-%d")
                    return {
                        "subject": period["subject"],
                        "class_id": period["class_id"],
                        "id": f"{period['class_id']}_{period['subject'].replace(' ', '_')}_{session_date}T{period['start']}",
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
        recognizer: object,
        faiss_index: FAISSIndex,
        event_sender: EventSender,
        pipeline_cfg: dict,
        model_cfg: dict,
        device_id: str,
        room_id: str,
        attendance_last_sent: dict[str, float],
    ):
        self._camera_id = camera_id
        self._detector = detector
        self._recognizer = recognizer
        self._faiss = faiss_index
        self._sender = event_sender
        self._device_id = device_id
        self._room_id = room_id

        self._detect_every_base = int(pipeline_cfg.get("detect_every_n_frames", 3))
        self._recognize_every_base = int(
            pipeline_cfg.get("recognize_every_m_frames", 5)
        )
        self._idle_no_face_sec = float(pipeline_cfg.get("idle_no_face_sec", 5))
        self._idle_detect_every = int(
            pipeline_cfg.get(
                "idle_detect_every_n_frames", max(self._detect_every_base, 10)
            )
        )
        self._idle_recognize_every = int(
            pipeline_cfg.get(
                "idle_recognize_every_m_frames", max(self._recognize_every_base, 20)
            )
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
                recognition_cfg.get(
                    "primary_threshold", recognition_cfg.get("cosine_threshold", 0.65)
                ),
            )
        )
        self._margin_threshold = float(recognition_cfg.get("margin_threshold", 0.08))

        # Quality scoring config
        self._quality_enabled = bool(pipeline_cfg.get("quality_scoring_enabled", False))
        self._quality_scorer = (
            FaceQualityScorer(
                min_reject=float(pipeline_cfg.get("quality_min_reject", 0.25)),
                min_preferred=float(pipeline_cfg.get("quality_min_preferred", 0.50)),
                min_face_px=int(pipeline_cfg.get("min_face_pixels", 24)),
            )
            if self._quality_enabled
            else None
        )

        # Anti-Spoofing Liveness
        self._liveness = TemporalLivenessChecker(min_frames=5, min_motion_variance=1.5)

        # Temporal aggregation config
        self._temporal_enabled = bool(
            pipeline_cfg.get("temporal_aggregation_enabled", False)
        )
        self._candidate_accept_threshold = float(
            pipeline_cfg.get("candidate_accept_threshold", 0.45)
        )
        self._candidate_margin_threshold = float(
            pipeline_cfg.get("candidate_margin_threshold", 0.04)
        )
        self._min_confirm_frames = int(pipeline_cfg.get("min_confirm_frames", 3))
        self._final_similarity_threshold = float(
            pipeline_cfg.get("final_similarity_threshold", 0.55)
        )
        self._final_margin_threshold = float(
            pipeline_cfg.get("final_margin_threshold", 0.05)
        )
        self._id_stability_ratio = float(pipeline_cfg.get("id_stability_ratio", 0.70))

        # Review queue config
        self._review_enabled = bool(pipeline_cfg.get("review_queue_enabled", False))
        self._review_queue = (
            ReviewQueue(
                similarity_low=float(pipeline_cfg.get("review_similarity_low", 0.40)),
                similarity_high=float(pipeline_cfg.get("review_similarity_high", 0.55)),
            )
            if self._review_enabled
            else None
        )

        self._tracker = ByteTracker()
        self._identity_engine = IdentityEvidenceEngine(
            base_threshold=self._accept_threshold, max_evidence_age=5.0, cleanup_interval=5.0
        )
        self._frame_num = 0
        self._last_sent = attendance_last_sent

        self._fps_counter = 0
        self._fps_ts = time.time()
        self._current_fps = 0.0
        self._last_recognition_ts = 0.0
        self._last_activity_ts = time.time()

    def process(self, frame: Frame, session: dict | None) -> dict:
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
        recognize_every = (
            self._idle_recognize_every if idle_mode else self._recognize_every_base
        )

        detect_ms = 0.0
        recog_ms = 0.0
        num_detected = 0
        num_recognized = 0
        clock_valid = self._is_clock_valid()
        detect_ran = False

        if self._frame_num % max(1, detect_every) == 0:
            detect_ran = True
            t_det = time.time()
            if self._multi_scale_enabled:
                detections = self._detector.detect_multiscale(
                    frame.image,
                    self._conf_threshold,
                    self._nms_threshold,
                    scales=self._det_scales,
                    tile_size=self._tile_size,
                    tile_overlap=self._tile_overlap,
                )
            else:
                detections = self._detector.detect(
                    frame.image, self._conf_threshold, self._nms_threshold
                )
            detect_ms = (time.time() - t_det) * 1000.0
            num_detected = len(detections)
            tracks = self._tracker.update(detections)
        else:
            tracks = self._tracker.predict()

        if self._frame_num % max(1, recognize_every) == 0 and session:
            # Get tracks that need recognition (not yet confirmed)
            unrecognized = [
                t for t in self._tracker.get_unrecognized() if not t.temporal_confirmed
            ]
            candidate_tracks = []
            aligned_faces = []
            quality_scores = []

            for track in unrecognized:
                if not self._can_attempt_recognition(track, now):
                    continue
                if not self._is_track_geometry_valid(track):
                    continue

                # Zero-Shot Liveness Gate (Anti-Spoofing)
                liveness_res = self._liveness.verify_liveness(track.bbox_history)
                if not liveness_res.is_live:
                    if liveness_res.reason == "insufficient_frames":
                        # Issue #15: Wait for more track frames before investing GPU cycles.
                        # Do not count as a failed attempt yet.
                        continue
                    else:
                        logger.debug(
                            "[%s] Liveness reject track=%d reason=%s",
                            self._camera_id,
                            track.track_id,
                            liveness_res.reason,
                        )
                        # Issue #15: Record failure. If it hits max retries, the track is dropped.
                        track.failed_attempts += 1
                        continue

                try:
                    aligned = None
                    if detect_ran and getattr(track, "age", 1) == 0:
                        # Use freshly observed keypoints only on detection frames.
                        aligned = align_face(frame.image, track)
                        track.last_aligned_face = aligned
                        track.last_aligned_ts = now
                    else:
                        # Between detections, reuse the latest aligned crop rather than warping
                        # current pixels with stale keypoints.
                        aligned = getattr(track, "last_aligned_face", None)
                        aligned_ts = float(
                            getattr(track, "last_aligned_ts", 0.0) or 0.0
                        )
                        if aligned is None:
                            continue
                        if (now - aligned_ts) > max(1.5, self._max_frame_age_sec * 3.0):
                            continue

                    # Quality scoring gate (FIQA equivalent including Pose + Blur)
                    if self._quality_enabled and self._quality_scorer:
                        if detect_ran and getattr(track, "age", 1) == 0:
                            qr = self._quality_scorer.score(
                                aligned, track.bbox, track.kps
                            )
                            if qr.rejected:
                                logger.debug(
                                    "[%s] quality reject track=%d reason=%s score=%.3f",
                                    self._camera_id,
                                    track.track_id,
                                    qr.reject_reason,
                                    qr.quality_score,
                                )
                                track.failed_attempts += 1
                                continue
                            track.last_quality_score = float(qr.quality_score)
                        quality_scores.append(
                            float(getattr(track, "last_quality_score", 1.0))
                        )
                    else:
                        quality_scores.append(1.0)

                    # RC-5 fix: conditional enhancement for dark/blurry crops before embedding
                    _pipe_gray = cv2.cvtColor(
                        aligned.astype(np.uint8), cv2.COLOR_BGR2GRAY
                    )
                    if (
                        _pipe_gray.mean() < 60
                        or cv2.Laplacian(_pipe_gray, cv2.CV_64F).var() < 15
                    ):
                        aligned = _enhance_face(aligned)

                    aligned_faces.append(aligned)
                    candidate_tracks.append(track)
                except Exception as exc:
                    logger.debug(
                        "Alignment error for track %d: %s", track.track_id, exc
                    )

            if aligned_faces:
                t_rec = time.time()

                # Use Ensemble subsystem natively if provided
                if hasattr(self._recognizer, "process_batch"):
                    face_bbox_kps_batch = [
                        (track.kps, track.bbox) for track in candidate_tracks
                    ]
                    batch_results = self._recognizer.process_batch(
                        aligned_faces,
                        self._accept_threshold,
                        face_bbox_kps_batch,
                        top_k=5,
                    )
                else:
                    embeddings = self._recognizer.get_embeddings_batch(aligned_faces)
                    batch_results = self._faiss.search_batch(embeddings, top_k=5)

                recog_ms = (time.time() - t_rec) * 1000.0

                # Issue #1 defensive check: ensure alignment prior to zipping
                assert len(candidate_tracks) == len(
                    batch_results
                ), "Track and batch result lengths diverged"

                for i, (track, result) in enumerate(
                    zip(candidate_tracks, batch_results, strict=False)
                ):
                    track.last_attempt_ts = now
                    if not result.candidates:
                        track.failed_attempts += 1
                        continue

                    top1_similarity = self._candidate_similarity(result.candidates[0])
                    if (
                        self._review_enabled
                        and self._review_queue
                        and self._review_queue.should_review(top1_similarity)
                    ):
                        self._review_queue.add(
                            track_id=track.track_id,
                            camera_id=self._camera_id,
                            quality_score=(
                                quality_scores[i] if i < len(quality_scores) else 1.0
                            ),
                            candidates=[
                                self._candidate_to_dict(c) for c in result.candidates
                            ],
                            crop=aligned_faces[i] if i < len(aligned_faces) else None,
                            session_id=session.get("id", ""),
                        )

                    # Add evidence to global identity pool with quality metrics and rolling embedding
                    q_blur = getattr(track, "blur_var", 100.0)
                    q_yaw = getattr(track, "yaw", 0.0)
                    q_pitch = getattr(track, "pitch", 0.0)
                    emb = embeddings[i] if i < len(embeddings) else None

                    self._identity_engine.add_evidence(
                        result.candidates,
                        track.track_id,
                        track.bbox,
                        quality_metrics={
                            "laplacian_blur_var": q_blur,
                            "yaw_angle": q_yaw,
                            "pitch_angle": q_pitch,
                        },
                        embedding=emb,
                    )

            # Evaluate global identity pool
            confirmed_identities = self._identity_engine.evaluate()

            for sid, avg_sim, count, track_ids in confirmed_identities:
                # Issue attendance event for each confirmed sid
                emit_ts = time.time()
                last = self._last_sent.get(sid, 0.0)
                if (emit_ts - last) < self._cooldown_sec:
                    continue

                self._last_sent[sid] = emit_ts

                # Rolling Profile Vector Refresh (Continuous Lifelong Learning)
                if avg_sim >= 0.65 and count >= 3:
                    best_emb = self._identity_engine.get_best_embedding(sid)
                    if best_emb is not None and hasattr(self._faiss, "update_student_vector"):
                        self._faiss.update_student_vector(sid, best_emb)

                self._identity_engine.clear_identity(sid)

                if not clock_valid:
                    logger.warning(
                        "[%s] dropping event due to invalid clock student=%s ts=%.2f",
                        self._camera_id,
                        sid,
                        emit_ts,
                    )
                    continue

                # Ensure tracks associated with this sid now stop extracting
                for track in self._tracker.active_tracks:
                    if int(track.track_id) in track_ids:
                        track.temporal_confirmed = True
                        track.temporal_student_id = sid

                student_name = self._faiss.get_student_name(sid) or None

                evt = AttendanceEvent(
                    device_id=self._device_id,
                    room_id=self._room_id,
                    student_id=sid,
                    student_name=student_name,
                    confidence=avg_sim,
                    timestamp=emit_ts,
                    session_id=session["id"],
                    camera_id=self._camera_id,
                )
                self._sender.send(evt)
                num_recognized += 1
                self._last_recognition_ts = emit_ts

                logger.info(
                    "[%s] GLOBAL FUSION ID CONFIRMED: %s conf=%.3f count=%d session=%s",
                    self._camera_id,
                    sid,
                    avg_sim,
                    count,
                    session["id"],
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
        """
        Sanity-check the system clock against a dynamic sliding window.
        Catches RTC battery failures that reset the clock to 1970 or 2000.
        """
        # Issue #11: dynamic year window instead of hardcoded 2025-2028
        try:
            ref_year = datetime.fromtimestamp(os.path.getmtime(__file__)).year
        except Exception:
            ref_year = 2026
        year = datetime.now(timezone.utc).year
        return (ref_year - 1) <= year <= (ref_year + 3)

    @staticmethod
    def _candidate_similarity(candidate) -> float:
        if isinstance(candidate, dict):
            val = candidate.get("cosine_similarity", candidate.get("similarity", 0.0))
            try:
                return float(val)
            except (TypeError, ValueError):
                return 0.0

        val = getattr(candidate, "cosine_similarity", None)
        if val is None:
            val = getattr(candidate, "similarity", 0.0)
        try:
            return float(val)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _candidate_to_dict(candidate) -> dict:
        if isinstance(candidate, dict):
            sid = candidate.get("student_id") or candidate.get("id", "")
            name = candidate.get("student_name") or candidate.get("name", "")
        else:
            sid = getattr(candidate, "student_id", None) or getattr(candidate, "id", "")
            name = getattr(candidate, "student_name", None) or getattr(
                candidate, "name", ""
            )
        return {
            "student_id": sid,
            "student_name": name,
            "similarity": CameraPipeline._candidate_similarity(candidate),
        }


class EdgePipeline:
    """Top-level pipeline coordinator for one edge node."""

    def __init__(self, config_path: str):
        with open(config_path, encoding="utf-8") as f:
            self._cfg = yaml.safe_load(f)

        id_file = self._cfg["device"].get(
            "id_file", "/opt/smartclass/config/device_id.txt"
        )
        self._device_id = self._load_device_id(id_file)
        self._room_id = self._cfg["device"].get("room_id", "UNKNOWN")

        logger.info(
            "EdgePipeline init: device=%s room=%s", self._device_id, self._room_id
        )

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
        self._detector = SCRFDDetector(
            self._cfg["models"]["detection"]["path"], ort_cfg
        )
        self._base_recognizer = MobileFaceNetRecognizer(
            self._cfg["models"]["recognition"]["path"],
            ort_cfg,
        )
        self._recognizer: object = self._base_recognizer
        self._faiss = FAISSIndex(
            self._cfg["faiss"]["index_path"],
            self._cfg["faiss"]["student_map_path"],
            self._cfg["models"]["recognition"].get(
                "primary_threshold",
                self._cfg["models"]["recognition"].get("cosine_threshold", 0.65),
            ),
            expected_model=os.path.basename(self._cfg["models"]["recognition"]["path"]),
            expected_embedding_dim=self._cfg["models"]["recognition"].get(
                "embedding_dim", 512
            ),
        )
        section_index_path = self._cfg.get("faiss", {}).get("section_index_path")
        section_map_path = self._cfg.get("faiss", {}).get("section_student_map_path")
        if section_index_path and section_map_path:
            self._faiss.load_section_scope(section_index_path, section_map_path)

        ensemble_cfg = self._cfg.get("ensemble", {})
        if bool(ensemble_cfg.get("enabled", False)):
            try:
                from src.recognition.ensemble import EnsembleFaceSystem

                self._recognizer = EnsembleFaceSystem(
                    adaface_dir=ensemble_cfg.get("adaface_dir", ""),
                    mfn_model_path=self._cfg["models"]["recognition"]["path"],
                    ort_session_opts=ort_cfg,
                    variants_dir=ensemble_cfg.get("variants_dir", ""),
                    student_csv=ensemble_cfg.get("student_csv", ""),
                    arcface_model_path=ensemble_cfg.get("arcface_model_path", ""),
                )
                logger.info("Ensemble recognizer enabled for camera pipelines.")
            except Exception as exc:
                logger.exception(
                    "Ensemble init failed, falling back to MobileFaceNet: %s", exc
                )
                self._recognizer = self._base_recognizer

        self._sender = EventSender(self._cfg.get("central", {}), self._device_id)

        self._mobile_bridge = None
        mobile_cfg = self._cfg.get("mobile_bridge", {})
        if mobile_cfg.get("enabled", False):
            from src.core.mobile_bridge import MobileBridge

            self._mobile_bridge = MobileBridge(
                config=mobile_cfg,
                detector=self._detector,
                recognizer=self._base_recognizer,
                faiss_index=self._faiss,
                event_sender=self._sender,
                device_id=self._device_id,
            )
            self._mobile_bridge.start(port=mobile_cfg.get("port", 8080))

        self._timetable = TimetableSession(self._cfg.get("timetable", {}))
        self._capture = MultiCameraCapture(self._cfg["cameras"])
        self._attendance_last_sent: dict[str, float] = {}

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
                attendance_last_sent=self._attendance_last_sent,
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

        queue_depth = 0
        last_queue_poll = 0.0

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

            now = time.time()
            if now - last_queue_poll >= 1.0:
                queue_depth = self._sender.get_offline_queue_depth()
                last_queue_poll = now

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
                queue_depth=queue_depth,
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
        # Issue #16: Wire sender context manager closure into shutdown path
        if hasattr(self, "_sender") and self._sender is not None:
            self._sender.close()

    @staticmethod
    def _load_device_id(id_file: str) -> str:
        if os.path.exists(id_file):
            with open(id_file, encoding="utf-8") as f:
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
    default_config = os.environ.get("EDGE_CONFIG_PATH", "./config/edge_config.yaml")
    parser.add_argument(
        "--config", default=default_config, help="Path to edge_config.yaml"
    )
    args = parser.parse_args()

    pipeline = EdgePipeline(args.config)
    pipeline.run()
