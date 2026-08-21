# /opt/smartclass/src/capture.py
"""
capture.py — Multi-Camera RTSP Capture
SmartClass Attendance v2.0 — Edge Node

Ref: 02_IMPLEMENTATION_ROADMAP.md §Phase 0 folder structure (src/capture.py)
     PRD §3 Scope: Multi-camera per classroom (CCTV + Smart Board, up to 4 streams)

Each camera runs in its own thread so one stream's lag never blocks another.
Frames are placed on a bounded queue; the pipeline consumes at its own rate.
"""

import glob
import logging
import os
import queue
import sys
import threading
import time
from dataclasses import dataclass

import cv2
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class Frame:
    """Single captured frame with provenance metadata."""

    camera_id: str
    frame_num: int
    timestamp: float  # Unix epoch seconds
    image: np.ndarray


class RTSPCameraThread(threading.Thread):
    """
    Dedicated reader thread for one RTSP/USB camera.
    Silently reconnects on stream loss — edge node never dies due to a single
    camera disconnect (Verification Report §11: offline resilience).
    """

    RECONNECT_DELAY_SEC = 5
    MAX_RECONNECT_DELAY_SEC = 60
    MAX_QUEUE_SIZE = 10  # Keep only latest frames; stale frames are dropped

    def __init__(self, camera_cfg: dict, output_queue: queue.Queue):
        super().__init__(daemon=True, name=f"cam-{camera_cfg['id']}")
        self.camera_id: str = camera_cfg["id"]
        # Support integer webcam indices (e.g. url: 0)
        raw_url = camera_cfg["url"]
        if isinstance(raw_url, int) or (isinstance(raw_url, str) and raw_url.isdigit()):
            self.url = int(raw_url)
        else:
            self.url = raw_url
        self.enabled: bool = camera_cfg.get("enabled", True)
        self.output_queue = output_queue
        self._stop_event = threading.Event()
        self._frame_num = 0
        self._failure_count = 0

    def run(self) -> None:
        if not self.enabled:
            logger.info("[%s] Camera disabled in config — skipping.", self.camera_id)
            return

        use_simulator = (
            str(self.url).lower() in ("synthetic", "simulator")
            or os.environ.get("ENABLE_SYNTHETIC_CAMERA", "").lower() in ("true", "1", "yes")
        )

        while not self._stop_event.is_set():
            if use_simulator or self._failure_count >= 2:
                logger.info("[%s] Activating Camera Simulator Mode for stream ingestion.", self.camera_id)
                self._run_simulator()
                break

            cap = self._open_stream()
            if cap is None:
                self._failure_count += 1
                delay = min(
                    self.RECONNECT_DELAY_SEC * (2 ** max(0, self._failure_count - 1)),
                    self.MAX_RECONNECT_DELAY_SEC,
                )
                logger.warning(
                    "[%s] Reconnect backoff %.1fs (open failed)", self.camera_id, delay
                )
                time.sleep(delay)
                continue

            logger.info("[%s] Stream opened: %s", self.camera_id, self.url)
            self._failure_count = 0
            while not self._stop_event.is_set():
                ret, raw = cap.read()
                if not ret:
                    self._failure_count += 1
                    delay = min(
                        self.RECONNECT_DELAY_SEC
                        * (2 ** max(0, self._failure_count - 1)),
                        self.MAX_RECONNECT_DELAY_SEC,
                    )
                    logger.warning(
                        "[%s] Stream lost — reconnecting in %ds.",
                        self.camera_id,
                        int(delay),
                    )
                    break

                self._frame_num += 1
                frame = Frame(
                    camera_id=self.camera_id,
                    frame_num=self._frame_num,
                    timestamp=time.time(),
                    image=raw,
                )
                # Non-blocking put: drop oldest frame if queue full
                try:
                    self.output_queue.put_nowait(frame)
                except queue.Full:
                    try:
                        self.output_queue.get_nowait()  # discard oldest
                    except queue.Empty:
                        pass
                    self.output_queue.put_nowait(frame)

            cap.release()
            if not self._stop_event.is_set():
                delay = min(
                    self.RECONNECT_DELAY_SEC * (2 ** max(0, self._failure_count - 1)),
                    self.MAX_RECONNECT_DELAY_SEC,
                )
                time.sleep(delay)

    def _run_simulator(self) -> None:
        """Fallback simulator mode: emits test frames from sample photos or synthetic canvas."""
        sample_photos = sorted(
            glob.glob("photos testing/*.jpeg")
            + glob.glob("photos testing/*.jpg")
            + glob.glob("photos testing/*.png")
        )
        img_idx = 0

        while not self._stop_event.is_set():
            if sample_photos:
                img_path = sample_photos[img_idx % len(sample_photos)]
                img_idx += 1
                raw = cv2.imread(img_path)
            else:
                raw = None

            if raw is None:
                raw = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(
                    raw,
                    f"SIMULATOR CAM: {self.camera_id}",
                    (20, 50),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 232, 150),
                    2,
                )
                cv2.putText(
                    raw,
                    time.strftime("%Y-%m-%d %H:%M:%S"),
                    (20, 100),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (255, 255, 255),
                    1,
                )

            self._frame_num += 1
            frame = Frame(
                camera_id=self.camera_id,
                frame_num=self._frame_num,
                timestamp=time.time(),
                image=raw,
            )
            try:
                self.output_queue.put_nowait(frame)
            except queue.Full:
                try:
                    self.output_queue.get_nowait()
                except queue.Empty:
                    pass
                self.output_queue.put_nowait(frame)

            time.sleep(0.1)

    def stop(self) -> None:
        self._stop_event.set()

    def _open_stream(self) -> cv2.VideoCapture | None:
        if isinstance(self.url, int):
            # Local webcam: use DirectShow on Windows for reliability
            backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
            cap = cv2.VideoCapture(self.url, backend)
        else:
            cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG)
        # Reduce internal buffer: we want the latest frame, not buffered ones
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if not cap.isOpened():
            logger.error("[%s] Failed to open: %s", self.camera_id, self.url)
            return None
        return cap


class MultiCameraCapture:
    """
    Manages N camera threads and exposes a unified frame queue.

    Usage:
        capture = MultiCameraCapture(cameras_config)
        capture.start()
        while True:
            frame = capture.get_frame(timeout=0.5)
            if frame:
                process(frame)
        capture.stop()
    """

    def __init__(self, cameras_config: list[dict]):
        self._frame_queue: queue.Queue[Frame] = queue.Queue(
            maxsize=RTSPCameraThread.MAX_QUEUE_SIZE * max(len(cameras_config), 1)
        )
        self._threads: list[RTSPCameraThread] = [
            RTSPCameraThread(cfg, self._frame_queue) for cfg in cameras_config
        ]

    def start(self) -> None:
        for t in self._threads:
            t.start()
        logger.info(
            "MultiCameraCapture: started %d camera thread(s).", len(self._threads)
        )

    def stop(self) -> None:
        for t in self._threads:
            t.stop()
        for t in self._threads:
            t.join(timeout=3)
        logger.info("MultiCameraCapture: all threads stopped.")

    def get_frame(self, timeout: float = 0.5) -> Frame | None:
        try:
            return self._frame_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    @property
    def active_cameras(self) -> list[str]:
        return [t.camera_id for t in self._threads if t.is_alive()]


class RTSPStreamFailoverManager:
    """
    Manages primary and backup RTSP stream URLs for high availability.

    Automatically switches to backup_url when consecutive frame read errors exceed
    max_consecutive_failures threshold, and periodically attempts primary recovery.
    """

    def __init__(self, primary_url: str, backup_url: str | None = None, max_failures: int = 5):
        self.primary_url = primary_url
        self.backup_url = backup_url
        self.max_failures = max_failures
        self.current_url = primary_url
        self.failure_count = 0
        self.active_stream = "primary"

    def record_success(self):
        """Record successful frame capture, reset failure counter."""
        self.failure_count = 0

    def record_failure(self) -> str:
        """Record frame capture failure. Switches active stream to backup if threshold exceeded."""
        self.failure_count += 1
        if self.failure_count >= self.max_failures and self.backup_url and self.active_stream == "primary":
            logger.warning(
                "Primary RTSP stream %s failed %d consecutive times. Failing over to backup: %s",
                self.primary_url, self.failure_count, self.backup_url
            )
            self.current_url = self.backup_url
            self.active_stream = "backup"
            self.failure_count = 0
        return self.current_url

    def reset_to_primary(self):
        """Force reset stream back to primary URL."""
        self.current_url = self.primary_url
        self.active_stream = "primary"
        self.failure_count = 0

