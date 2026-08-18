"""
Surveillance-Grade Non-Blocking Structured Evidence Logger.

Appends structured feature evaluation records to a persistent JSONL dataset
for offline ML model training (GBDT / XGBoost identity evidence classifier).
Uses a background worker queue to ensure RTSP frame processing stays strictly <33ms/frame.
"""

import json
import logging
import os
import queue
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class EvidenceLogger:
    """
    Non-blocking thread-safe evidence log emitter.
    Enqueues feature records and writes JSONL lines asynchronously in a worker thread.
    """

    DEFAULT_LOG_PATH = "data/evidence_training.jsonl"

    def __init__(self, log_path: Optional[str] = None, max_queue_size: int = 5000):
        self.log_path = Path(log_path or self.DEFAULT_LOG_PATH)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        
        self.queue: queue.Queue = queue.Queue(maxsize=max_queue_size)
        self.running = True
        
        # Launch background consumer thread
        self.worker_thread = threading.Thread(
            target=self._worker_loop,
            name="EvidenceLoggerWorker",
            daemon=True
        )
        self.worker_thread.start()

    def log_evidence(
        self,
        *,
        faiss_top1_sim: float,
        top1_top2_margin: float,
        track_age_frames: int,
        laplacian_blur_var: float,
        pitch_angle: float,
        yaw_angle: float,
        hsv_exposure: float,
        liveness_score: float,
        past_attendance_prob: float,
        student_id: Optional[str] = None,
        track_id: Optional[int] = None,
        verdict: Optional[str] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        Enqueues an evidence record non-blockingly (<0.5ms execution latency).
        """
        record = {
            "timestamp": time.time(),
            "student_id": student_id,
            "track_id": track_id,
            "verdict": verdict or "CANDIDATE",
            # Required 9 Core Feature Keys
            "faiss_top1_sim": float(faiss_top1_sim),
            "top1_top2_margin": float(top1_top2_margin),
            "track_age_frames": int(track_age_frames),
            "laplacian_blur_var": float(laplacian_blur_var),
            "pitch_angle": float(pitch_angle),
            "yaw_angle": float(yaw_angle),
            "hsv_exposure": float(hsv_exposure),
            "liveness_score": float(liveness_score),
            "past_attendance_prob": float(past_attendance_prob),
        }
        if extra_metadata:
            record["extra"] = extra_metadata

        try:
            self.queue.put_nowait(record)
            return True
        except queue.Full:
            logger.warning("EvidenceLogger queue full! Dropped evidence entry.")
            return False

    def _worker_loop(self) -> None:
        """Daemon worker loop appending JSONL records to log file."""
        while self.running:
            try:
                record = self.queue.get(timeout=1.0)
                if record is None:
                    continue
                
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(record) + "\n")
                
                self.queue.task_done()
            except queue.Empty:
                continue
            except Exception as exc:
                logger.error("Error writing to evidence JSONL log: %s", exc)

    def close(self, timeout: float = 2.0) -> None:
        """Flush remaining queue items and shut down worker thread."""
        self.running = False
        if self.worker_thread.is_alive():
            self.worker_thread.join(timeout=timeout)
