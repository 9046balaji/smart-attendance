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
import os
import hmac
import hashlib
import math
import socketserver
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import cv2
import numpy as np

from src.core.event_sender import AttendanceEvent
from src.vision.alignment import align_face
from src.vision.quality import FaceQualityScorer
from src.core.metrics import (
    mobile_requests_counter,
    mobile_success_counter,
    mobile_failures_counter,
)

logger = logging.getLogger(__name__)

# Campus Geofencing Anchors (WGS-84 coordinate pairs from central portal configuration)
CAMPUS_LOCATIONS: list[tuple[float, float]] = [
    (16.232381113047342, 80.54866841967524),
    (16.23326820421903, 80.54832393530162),
    (16.230727479197988, 80.55052741129848),
    (16.233406130074854, 80.55091310886696),
    (16.2326263795635, 80.55036652219601),
]

def _haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres between two WGS-84 coordinates."""
    EARTH_RADIUS = 6371000.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    return EARTH_RADIUS * 2 * math.asin(math.sqrt(a))

def _is_within_campus(lat: float, lon: float, radius: float = 150.0) -> bool:
    """Return True when coordinates are within radius of any campus anchor."""
    return any(
        _haversine_meters(lat, lon, a_lat, a_lon) <= radius
        for a_lat, a_lon in CAMPUS_LOCATIONS
    )

def _decode_and_verify_jwt(token: str, secret: str) -> dict:
    """Decode and verify an HS256 JWT using stdlib only."""
    if not secret:
        raise ValueError("JWT secret is not configured")
    
    parts = token.split('.')
    if len(parts) != 3:
        raise ValueError("Invalid token structure (must have 3 parts)")
        
    header_b64, payload_b64, signature_b64 = parts
    
    # Re-calculate signature
    sig_input = f"{header_b64}.{payload_b64}".encode('utf-8')
    expected_sig = hmac.new(secret.encode('utf-8'), sig_input, hashlib.sha256).digest()
    
    # Pad and decode signature
    rem = len(signature_b64) % 4
    if rem > 0:
        signature_b64 += '=' * (4 - rem)
    try:
        decoded_sig = base64.urlsafe_b64decode(signature_b64)
    except Exception as exc:
        raise ValueError("Signature decoding failed") from exc
        
    if not hmac.compare_digest(decoded_sig, expected_sig):
        raise ValueError("Signature verification failed")
        
    # Pad and decode payload
    rem = len(payload_b64) % 4
    if rem > 0:
        payload_b64 += '=' * (4 - rem)
    try:
        payload_json = base64.urlsafe_b64decode(payload_b64).decode('utf-8')
        payload = json.loads(payload_json)
    except Exception as exc:
        raise ValueError("Payload decoding failed") from exc
        
    # Check expiration
    exp = payload.get("exp")
    if exp is not None:
        if time.time() > float(exp):
            raise ValueError("Token has expired")
            
    return payload


class ThreadingHTTPServer(socketserver.ThreadingMixIn, HTTPServer):
    """Multi-threaded HTTP Server for handling concurrent requests."""
    daemon_threads = True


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

        # Production configurations
        self.auth_required = self.config.get("auth_required", True)
        self.geofence_enabled = self.config.get("geofence_enabled", True)
        self.geofence_radius_meters = float(self.config.get("geofence_radius_meters", 150.0))
        self.jwt_secret = self.config.get("jwt_secret") or os.environ.get("JWT_SECRET_KEY")

        # Face Quality check
        self.quality_min_reject = float(self.config.get("quality_min_reject", 0.25))
        self.quality_scorer = FaceQualityScorer(
            min_reject=self.quality_min_reject,
            min_preferred=float(self.config.get("quality_min_preferred", 0.50)),
            min_face_px=int(self.config.get("min_face_px", 24))
        )

        self._session_marks: dict[str, dict[str, float]] = {}
        self._cooldown_lock = threading.Lock()

        self._server: ThreadingHTTPServer | None = None
        self._server_thread: threading.Thread | None = None

    def start(self, port: int = 8080) -> None:
        """Start the bridge HTTP server in a background daemon thread."""
        if self._server_thread and self._server_thread.is_alive():
            logger.info("MobileBridge server already running")
            return

        handler_cls = self._build_handler_class()
        self._server = ThreadingHTTPServer(("0.0.0.0", int(port)), handler_cls)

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
            server_version = "MobileBridgeHTTP/1.1"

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
                    result_body = bridge._handle_mobile_attendance(payload, self.headers)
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
                logger.info("mobile_http: " + fmt, *args)

        return MobileBridgeHandler

    def _handle_mobile_attendance(self, payload: dict[str, Any], headers: Any) -> dict[str, Any]:
        mobile_requests_counter.inc()

        required_fields = ["room_id", "session_id", "camera_id", "image_b64"]
        for field in required_fields:
            if field not in payload:
                mobile_failures_counter.labels(reason="invalid_request").inc()
                raise _BridgeHTTPError(
                    HTTPStatus.BAD_REQUEST, "missing_field", f"Missing field: {field}"
                )

        student_hint = payload.get("student_id")
        room_id = _ensure_str(payload.get("room_id"), "room_id")
        session_id = _ensure_str(payload.get("session_id"), "session_id")
        camera_id = _ensure_str(payload.get("camera_id"), "camera_id")
        image_b64 = _ensure_str(payload.get("image_b64"), "image_b64")

        # 1. Authorization check
        jwt_student_id = None
        if self.auth_required:
            auth_header = headers.get("Authorization")
            if not auth_header or not auth_header.startswith("Bearer "):
                mobile_failures_counter.labels(reason="auth_failed").inc()
                raise _BridgeHTTPError(
                    HTTPStatus.UNAUTHORIZED,
                    "auth_required",
                    "Missing or invalid Authorization header"
                )
            token = auth_header[len("Bearer "):].strip()
            try:
                jwt_payload = _decode_and_verify_jwt(token, self.jwt_secret)
                jwt_student_id = jwt_payload.get("sub") or jwt_payload.get("student_id")
                if not jwt_student_id:
                    raise ValueError("Token missing student subject ID")
            except Exception as exc:
                mobile_failures_counter.labels(reason="auth_failed").inc()
                raise _BridgeHTTPError(
                    HTTPStatus.UNAUTHORIZED,
                    "invalid_token",
                    f"Authentication failed: {exc}"
                ) from exc

        # 2. Geofence location check
        if self.geofence_enabled:
            latitude = payload.get("latitude")
            longitude = payload.get("longitude")
            if latitude is None or longitude is None:
                mobile_failures_counter.labels(reason="out_of_geofence").inc()
                raise _BridgeHTTPError(
                    HTTPStatus.BAD_REQUEST,
                    "missing_location",
                    "GPS coordinates (latitude and longitude) are required"
                )
            try:
                lat = float(latitude)
                lon = float(longitude)
            except ValueError as exc:
                mobile_failures_counter.labels(reason="out_of_geofence").inc()
                raise _BridgeHTTPError(
                    HTTPStatus.BAD_REQUEST,
                    "invalid_location",
                    "GPS coordinates must be valid numbers"
                ) from exc

            if not _is_within_campus(lat, lon, self.geofence_radius_meters):
                dist = min(_haversine_meters(lat, lon, a_lat, a_lon) for a_lat, a_lon in CAMPUS_LOCATIONS)
                mobile_failures_counter.labels(reason="out_of_geofence").inc()
                raise _BridgeHTTPError(
                    HTTPStatus.FORBIDDEN,
                    "out_of_geofence",
                    f"Location verification failed. You are {dist:.1f} meters from campus (must be within {self.geofence_radius_meters}m)"
                )

        # 3. Decode base64 image
        image = self._decode_image_from_b64(image_b64)

        # 4. Face detection
        faces = self.detector.detect(image)
        if not faces:
            logger.info(
                "mobile_recognition_fail error=no_face session=%s room=%s hint=%s",
                session_id,
                room_id,
                student_hint,
            )
            mobile_failures_counter.labels(reason="no_face").inc()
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
            mobile_failures_counter.labels(reason="multiple_faces").inc()
            raise _BridgeHTTPError(
                HTTPStatus.BAD_REQUEST,
                "multiple_faces",
                "Multiple faces detected; submit a single-person selfie",
            )

        # 5. Face alignment & Quality Check
        aligned = align_face(image, faces[0])
        bbox = None
        kps = None
        face_obj = faces[0]
        if hasattr(face_obj, "bbox"):
            bbox = face_obj.bbox
        elif isinstance(face_obj, dict):
            bbox = face_obj.get("bbox") or face_obj.get("box")

        if hasattr(face_obj, "kps"):
            kps = face_obj.kps
        elif isinstance(face_obj, dict):
            kps = face_obj.get("kps") or face_obj.get("landmarks")

        quality = self.quality_scorer.score(aligned, bbox, kps)
        if quality.rejected:
            logger.info(
                "mobile_recognition_fail error=bad_quality reason=%s score=%.4f session=%s room=%s hint=%s",
                quality.reject_reason,
                quality.quality_score,
                session_id,
                room_id,
                student_hint,
            )
            mobile_failures_counter.labels(reason="bad_quality").inc()
            raise _BridgeHTTPError(
                HTTPStatus.BAD_REQUEST,
                "bad_quality",
                f"Image quality check failed: {quality.reject_reason}"
            )

        # 6. Face Embedding & Recognition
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
            mobile_failures_counter.labels(reason="not_recognized").inc()
            raise _BridgeHTTPError(
                HTTPStatus.UNAUTHORIZED,
                "not_recognized",
                "Face not recognized with sufficient confidence",
            )

        # 7. Match recognized student against JWT authenticated subject
        if self.auth_required and jwt_student_id:
            if jwt_student_id.strip().upper() != recognized_student_id.strip().upper():
                logger.warning(
                    "mobile_recognition_mismatch token_id=%s recognized_id=%s session=%s room=%s",
                    jwt_student_id,
                    recognized_student_id,
                    session_id,
                    room_id,
                )
                mobile_failures_counter.labels(reason="auth_failed").inc()
                raise _BridgeHTTPError(
                    HTTPStatus.FORBIDDEN,
                    "student_id_mismatch",
                    f"Uploaded face does not match the authenticated student (Token ID: {jwt_student_id})"
                )

        # 8. Check cooldown / duplicates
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
            mobile_success_counter.inc()
            return {
                "status": "duplicate",
                "student_id": recognized_student_id,
                "name": recognized_name,
                "confidence": confidence,
                "session_id": session_id,
            }

        # 9. Send attendance event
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
        mobile_success_counter.inc()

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
            mobile_failures_counter.labels(reason="invalid_request").inc()
            raise _BridgeHTTPError(
                HTTPStatus.BAD_REQUEST, "invalid_image", "Invalid base64 image data"
            ) from exc

        if len(image_bytes) > self.max_image_size_bytes:
            mobile_failures_counter.labels(reason="invalid_request").inc()
            raise _BridgeHTTPError(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                "image_too_large",
                f"Image exceeds max size of {self.max_image_size_bytes} bytes",
            )

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if image is None:
            mobile_failures_counter.labels(reason="invalid_request").inc()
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
