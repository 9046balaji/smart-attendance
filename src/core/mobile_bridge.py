"""
mobile_bridge.py - Lightweight HTTP bridge for mobile selfie attendance.

Provides:
- POST /mobile_attendance
- GET  /mobile_health

This module is intentionally stdlib-first and integrates with existing project
components (detector, aligner, recognizer, FAISS search, and event sender).
"""

from __future__ import annotations

import base64
import json
import logging
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import cv2
import numpy as np

from src.core.event_sender import AttendanceEvent
from src.vision.alignment import align_face

logger = logging.getLogger(__name__)


class MobileBridge:
    """HTTP bridge that accepts mobile selfie submissions for attendance."""

    def __init__(
        self,
        config: dict,
        detector,
        recognizer,
        faiss_index,
        event_sender,
        device_id: str,
    ):
        self.config = config or {}
        self.detector = detector
        self.recognizer = recognizer
        self.faiss_index = faiss_index
        self.event_sender = event_sender
        self.device_id = device_id

        self.max_image_size_bytes = int(
            self.config.get("max_image_size_bytes", 2 * 1024 * 1024)
        )
        self.attendance_cooldown_sec = int(
            self.config.get("attendance_cooldown_sec", 30)
        )
        self.cooldown_ttl_sec = int(self.config.get("cooldown_ttl_sec", 2 * 60 * 60))
        self.match_threshold = float(
            self.config.get(
                "match_threshold", self.config.get("cosine_threshold", 0.65)
            )
        )

        self._session_marks: dict[str, dict[str, float]] = {}
        self._cooldown_lock = threading.Lock()

        self._server: HTTPServer | None = None
        self._server_thread: threading.Thread | None = None

    def start(self, port: int = 8080) -> None:
        """Start the bridge HTTP server in a background daemon thread."""
        if self._server_thread and self._server_thread.is_alive():
            logger.info("MobileBridge server already running")
            return

        handler_cls = self._build_handler_class()
        self._server = HTTPServer(("0.0.0.0", int(port)), handler_cls)

        self._server_thread = threading.Thread(
            target=self._server.serve_forever,
            name="mobile-bridge-http",
            daemon=True,
        )
        self._server_thread.start()
        logger.info("MobileBridge started on port %d", int(port))

    def _build_handler_class(self):
        bridge = self

        class MobileBridgeHandler(BaseHTTPRequestHandler):
            server_version = "MobileBridgeHTTP/1.0"

            def do_GET(self):
                if self.path != "/mobile_health":
                    self._json_error(
                        HTTPStatus.NOT_FOUND, "not_found", "Unknown endpoint"
                    )
                    return

                enrolled = 0
                try:
                    enrolled = int(getattr(bridge.faiss_index, "total_enrolled", 0))
                except Exception:
                    enrolled = 0

                self._json_ok({"status": "ok", "enrolled": enrolled})

            def do_POST(self):
                if self.path != "/mobile_attendance":
                    self._json_error(
                        HTTPStatus.NOT_FOUND, "not_found", "Unknown endpoint"
                    )
                    return

                try:
                    payload = self._read_json_body()
                    result_body = bridge._handle_mobile_attendance(payload)
                    self._json_ok(result_body)
                except _BridgeHTTPError as err:
                    self._json_error(err.status, err.error, err.detail)
                except Exception as exc:
                    logger.exception("Unhandled mobile attendance error: %s", exc)
                    self._json_error(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        "internal_error",
                        "Unexpected server error",
                    )

            def _read_json_body(self) -> dict[str, Any]:
                content_length = self.headers.get("Content-Length")
                if content_length is None:
                    raise _BridgeHTTPError(
                        HTTPStatus.BAD_REQUEST,
                        "invalid_request",
                        "Missing Content-Length",
                    )

                try:
                    length = int(content_length)
                except ValueError as exc:
                    raise _BridgeHTTPError(
                        HTTPStatus.BAD_REQUEST,
                        "invalid_request",
                        "Invalid Content-Length",
                    ) from exc

                if length <= 0:
                    raise _BridgeHTTPError(
                        HTTPStatus.BAD_REQUEST, "invalid_request", "Empty request body"
                    )

                # Base64 expands bytes by ~4/3. Keep a safe body cap to reject obvious oversized requests early.
                body_cap = int(bridge.max_image_size_bytes * 1.6) + 65536
                if length > body_cap:
                    raise _BridgeHTTPError(
                        HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                        "image_too_large",
                        "Request body too large",
                    )

                raw = self.rfile.read(length)
                try:
                    decoded = json.loads(raw.decode("utf-8"))
                except Exception as exc:
                    raise _BridgeHTTPError(
                        HTTPStatus.BAD_REQUEST,
                        "invalid_json",
                        "Body must be valid JSON",
                    ) from exc

                if not isinstance(decoded, dict):
                    raise _BridgeHTTPError(
                        HTTPStatus.BAD_REQUEST,
                        "invalid_json",
                        "JSON body must be an object",
                    )

                return decoded

            def _write_json(self, status: int, body: dict[str, Any]):
                data = json.dumps(body, ensure_ascii=False).encode("utf-8")
                self.send_response(int(status))
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _json_ok(self, body: dict[str, Any]):
                self._write_json(HTTPStatus.OK, body)

            def _json_error(self, status: int, error_code: str, detail: str):
                self._write_json(status, {"error": error_code, "detail": detail})

            def log_message(self, fmt: str, *args):
                # Route BaseHTTPRequestHandler access logs into project logging.
                logger.info("mobile_http: " + fmt, *args)

        return MobileBridgeHandler

    def _handle_mobile_attendance(self, payload: dict[str, Any]) -> dict[str, Any]:
        required_fields = ["room_id", "session_id", "camera_id", "image_b64"]
        for field in required_fields:
            if field not in payload:
                raise _BridgeHTTPError(
                    HTTPStatus.BAD_REQUEST, "missing_field", f"Missing field: {field}"
                )

        student_hint = payload.get("student_id")
        room_id = _ensure_str(payload.get("room_id"), "room_id")
        session_id = _ensure_str(payload.get("session_id"), "session_id")
        camera_id = _ensure_str(payload.get("camera_id"), "camera_id")
        image_b64 = _ensure_str(payload.get("image_b64"), "image_b64")

        image = self._decode_image_from_b64(image_b64)

        faces = self.detector.detect(image)
        if not faces:
            logger.info(
                "mobile_recognition_fail error=no_face session=%s room=%s hint=%s",
                session_id,
                room_id,
                student_hint,
            )
            raise _BridgeHTTPError(
                HTTPStatus.BAD_REQUEST, "no_face", "No face detected in image"
            )

        if len(faces) > 1:
            logger.info(
                "mobile_recognition_fail error=multiple_faces count=%d session=%s room=%s hint=%s",
                len(faces),
                session_id,
                room_id,
                student_hint,
            )
            raise _BridgeHTTPError(
                HTTPStatus.BAD_REQUEST,
                "multiple_faces",
                "Multiple faces detected; submit a single-person selfie",
            )

        aligned = align_face(image, faces[0])
        embedding = self.recognizer.get_embedding(aligned)
        result = self.faiss_index.search(embedding)

        confidence = float(getattr(result, "cosine_similarity", 0.0))
        recognized_student_id = str(getattr(result, "student_id", "") or "")
        recognized_name = str(getattr(result, "student_name", "") or "")

        if (not recognized_student_id) or confidence < self.match_threshold:
            logger.info(
                "mobile_recognition_fail error=not_recognized score=%.4f threshold=%.4f session=%s room=%s hint=%s",
                confidence,
                self.match_threshold,
                session_id,
                room_id,
                student_hint,
            )
            raise _BridgeHTTPError(
                HTTPStatus.UNAUTHORIZED,
                "not_recognized",
                "Face not recognized with sufficient confidence",
            )

        duplicate = self._is_duplicate_and_mark(session_id, recognized_student_id)
        if duplicate:
            logger.info(
                "mobile_recognition_duplicate student_id=%s name=%s score=%.4f session=%s room=%s hint=%s",
                recognized_student_id,
                recognized_name,
                confidence,
                session_id,
                room_id,
                student_hint,
            )
            return {
                "status": "duplicate",
                "student_id": recognized_student_id,
                "name": recognized_name,
                "confidence": confidence,
                "session_id": session_id,
            }

        event = AttendanceEvent(
            device_id=self.device_id,
            room_id=room_id,
            student_id=recognized_student_id,
            student_name=recognized_name,
            confidence=confidence,
            timestamp=time.time(),
            session_id=session_id,
            camera_id=camera_id,
        )
        self.event_sender.send(event)

        logger.info(
            "mobile_recognition_success student_id=%s name=%s score=%.4f session=%s room=%s hint=%s",
            recognized_student_id,
            recognized_name,
            confidence,
            session_id,
            room_id,
            student_hint,
        )

        return {
            "student_id": recognized_student_id,
            "name": recognized_name,
            "confidence": confidence,
            "session_id": session_id,
        }

    def _decode_image_from_b64(self, image_b64: str) -> np.ndarray:
        try:
            image_bytes = base64.b64decode(image_b64, validate=True)
        except Exception as exc:
            raise _BridgeHTTPError(
                HTTPStatus.BAD_REQUEST, "invalid_image", "Invalid base64 image data"
            ) from exc

        if len(image_bytes) > self.max_image_size_bytes:
            raise _BridgeHTTPError(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                "image_too_large",
                f"Image exceeds max size of {self.max_image_size_bytes} bytes",
            )

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if image is None:
            raise _BridgeHTTPError(
                HTTPStatus.BAD_REQUEST, "invalid_image", "Unable to decode image"
            )

        return image

    def _is_duplicate_and_mark(self, session_id: str, student_id: str) -> bool:
        now = time.time()
        with self._cooldown_lock:
            self._cleanup_old_entries(now)
            session_map = self._session_marks.setdefault(session_id, {})
            last_sent = session_map.get(student_id)
            if (
                last_sent is not None
                and (now - last_sent) < self.attendance_cooldown_sec
            ):
                return True

            session_map[student_id] = now
            return False

    def _cleanup_old_entries(self, now: float) -> None:
        cutoff = now - self.cooldown_ttl_sec
        stale_sessions = []
        for session_id, marks in self._session_marks.items():
            stale_students = [sid for sid, ts in marks.items() if ts < cutoff]
            for sid in stale_students:
                del marks[sid]
            if not marks:
                stale_sessions.append(session_id)

        for session_id in stale_sessions:
            del self._session_marks[session_id]


class _BridgeHTTPError(Exception):
    """Internal structured error used to map failures into JSON HTTP responses."""

    def __init__(self, status: int, error: str, detail: str):
        super().__init__(detail)
        self.status = status
        self.error = error
        self.detail = detail


def _ensure_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _BridgeHTTPError(
            HTTPStatus.BAD_REQUEST,
            "invalid_field",
            f"Field must be non-empty string: {field_name}",
        )
    return value.strip()
