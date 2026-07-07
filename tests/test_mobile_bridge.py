import base64
import json
import time
import pytest
import httpx
import numpy as np
import hmac
import hashlib
import concurrent.futures
from unittest.mock import MagicMock, patch
from src.core.mobile_bridge import MobileBridge
from src.core.event_sender import AttendanceEvent

# Helper to create test HS256 JWT tokens using stdlib only
def create_test_jwt(student_id: str, secret: str, expired: bool = False) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": student_id,
        "exp": time.time() - 100 if expired else time.time() + 3600
    }
    
    def b64url(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).decode('utf-8').rstrip('=')
        
    hdr_b64 = b64url(json.dumps(header).encode('utf-8'))
    pay_b64 = b64url(json.dumps(payload).encode('utf-8'))
    sig_input = f"{hdr_b64}.{pay_b64}".encode('utf-8')
    sig = hmac.new(secret.encode('utf-8'), sig_input, hashlib.sha256).digest()
    sig_b64 = b64url(sig)
    return f"{hdr_b64}.{pay_b64}.{sig_b64}"

@pytest.fixture
def mock_dependencies():
    detector = MagicMock()
    # By default, detect one face
    detector.detect.return_value = [{"box": [0, 0, 100, 100]}]
    
    recognizer = MagicMock()
    recognizer.get_embedding.return_value = np.array([0.1, 0.2, 0.3])
    
    faiss_index = MagicMock()
    faiss_index.total_enrolled = 42
    
    match_result = MagicMock()
    match_result.cosine_similarity = 0.85
    match_result.student_id = "241FA18001"
    match_result.student_name = "Alice"
    faiss_index.search.return_value = match_result
    
    event_sender = MagicMock()
    
    config = {
        "max_image_size_bytes": 1024 * 1024,
        "attendance_cooldown_sec": 1,
        "match_threshold": 0.65,
        "auth_required": False,
        "geofence_enabled": False,
        "jwt_secret": "test_jwt_secret_key_12345"
    }
    
    return config, detector, recognizer, faiss_index, event_sender

@pytest.fixture(autouse=True)
def mock_cv2():
    with patch("src.core.mobile_bridge.cv2.imdecode") as mock_imdecode:
        mock_imdecode.return_value = np.zeros((100, 100, 3), dtype=np.uint8)
        yield mock_imdecode
        
@pytest.fixture(autouse=True)
def mock_align_face():
    with patch("src.core.mobile_bridge.align_face") as mock_align:
        mock_align.return_value = np.zeros((112, 112, 3), dtype=np.uint8)
        yield mock_align

@pytest.fixture(autouse=True)
def mock_quality_scorer():
    with patch("src.core.mobile_bridge.FaceQualityScorer") as mock_class:
        mock_instance = MagicMock()
        mock_result = MagicMock()
        mock_result.rejected = False
        mock_result.quality_score = 0.85
        mock_result.reject_reason = ""
        mock_instance.score.return_value = mock_result
        mock_class.return_value = mock_instance
        yield mock_class, mock_instance

@pytest.fixture
def running_bridge(mock_dependencies):
    config, detector, recognizer, faiss_index, event_sender = mock_dependencies
    
    bridge = MobileBridge(
        config=config,
        detector=detector,
        recognizer=recognizer,
        faiss_index=faiss_index,
        event_sender=event_sender,
        device_id="TEST-EDGE"
    )
    
    # Port 0 asks the OS to assign an available port
    bridge.start(port=0)
    
    # Wait for server to start
    time.sleep(0.1)
    
    # Get the assigned port
    port = bridge._server.server_port
    yield bridge, port
    
    # Shutdown
    if bridge._server:
        bridge._server.shutdown()
        bridge._server.server_close()
    if bridge._server_thread:
        bridge._server_thread.join(timeout=1.0)

def test_mobile_health(running_bridge):
    _, port = running_bridge
    url = f"http://127.0.0.1:{port}/mobile_health"
    response = httpx.get(url)
    
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "enrolled": 42}

def test_mobile_attendance_success(running_bridge, mock_dependencies):
    bridge, port = running_bridge
    _, _, _, _, event_sender = mock_dependencies
    
    dummy_image = b"fake_image_data"
    b64_img = base64.b64encode(dummy_image).decode("utf-8")
    
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-1",
        "camera_id": "CAM-1",
        "image_b64": b64_img
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    response = httpx.post(url, json=payload)
    
    assert response.status_code == 200
    data = response.json()
    assert data["student_id"] == "241FA18001"
    
    # Verify event was sent
    assert event_sender.send.call_count == 1
    event = event_sender.send.call_args[0][0]
    assert isinstance(event, AttendanceEvent)
    assert event.student_id == "241FA18001"

def test_mobile_attendance_no_face(running_bridge, mock_dependencies):
    bridge, port = running_bridge
    _, detector, _, _, _ = mock_dependencies
    
    # Make detector return no faces
    detector.detect.return_value = []
    
    dummy_image = b"fake_image_data"
    b64_img = base64.b64encode(dummy_image).decode("utf-8")
    
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-2",
        "camera_id": "CAM-1",
        "image_b64": b64_img
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    response = httpx.post(url, json=payload)
    
    assert response.status_code == 400
    data = response.json()
    assert data["error"] == "no_face"

def test_mobile_attendance_unrecognized(running_bridge, mock_dependencies):
    bridge, port = running_bridge
    _, _, _, faiss_index, _ = mock_dependencies
    
    # Simulate a low confidence match
    match_result = MagicMock()
    match_result.cosine_similarity = 0.50  # Below 0.65 threshold
    match_result.student_id = "241FA18001"
    faiss_index.search.return_value = match_result
    
    dummy_image = b"fake_image_data"
    b64_img = base64.b64encode(dummy_image).decode("utf-8")
    
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-3",
        "camera_id": "CAM-1",
        "image_b64": b64_img
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    response = httpx.post(url, json=payload)
    
    assert response.status_code == 401
    data = response.json()
    assert data["error"] == "not_recognized"

def test_mobile_attendance_duplicate(running_bridge):
    bridge, port = running_bridge
    
    dummy_image = b"fake_image_data"
    b64_img = base64.b64encode(dummy_image).decode("utf-8")
    
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-4",
        "camera_id": "CAM-1",
        "image_b64": b64_img
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    
    # First request should succeed
    response1 = httpx.post(url, json=payload)
    assert response1.status_code == 200
    assert response1.json()["student_id"] == "241FA18001"
    
    # Second request immediately after should be marked as duplicate
    response2 = httpx.post(url, json=payload)
    assert response2.status_code == 200
    assert response2.json()["status"] == "duplicate"

# ── NEW PRODUCTION SECURITY & FUNCTIONALITY TESTS ─────────────────────────────

def test_mobile_attendance_jwt_required(running_bridge):
    bridge, port = running_bridge
    bridge.auth_required = True
    
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-JWT-1",
        "camera_id": "CAM-1",
        "image_b64": base64.b64encode(b"dummy").decode("utf-8")
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    
    # No Auth header
    response = httpx.post(url, json=payload)
    assert response.status_code == 401
    assert response.json()["error"] == "auth_required"

def test_mobile_attendance_jwt_invalid(running_bridge):
    bridge, port = running_bridge
    bridge.auth_required = True
    
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-JWT-2",
        "camera_id": "CAM-1",
        "image_b64": base64.b64encode(b"dummy").decode("utf-8")
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    
    # Invalid token format
    headers = {"Authorization": "Bearer badtoken"}
    response = httpx.post(url, json=payload, headers=headers)
    assert response.status_code == 401
    assert response.json()["error"] == "invalid_token"

def test_mobile_attendance_jwt_expired(running_bridge):
    bridge, port = running_bridge
    bridge.auth_required = True
    
    expired_token = create_test_jwt("241FA18001", bridge.jwt_secret, expired=True)
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-JWT-3",
        "camera_id": "CAM-1",
        "image_b64": base64.b64encode(b"dummy").decode("utf-8")
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    headers = {"Authorization": f"Bearer {expired_token}"}
    response = httpx.post(url, json=payload, headers=headers)
    assert response.status_code == 401
    assert "Token has expired" in response.json()["detail"]

def test_mobile_attendance_jwt_mismatch(running_bridge):
    bridge, port = running_bridge
    bridge.auth_required = True
    
    # Token is for student Bob, but FAISS matches student Alice (241FA18001)
    bob_token = create_test_jwt("241FA18002", bridge.jwt_secret)
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-JWT-4",
        "camera_id": "CAM-1",
        "image_b64": base64.b64encode(b"dummy").decode("utf-8")
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    headers = {"Authorization": f"Bearer {bob_token}"}
    response = httpx.post(url, json=payload, headers=headers)
    assert response.status_code == 403
    assert response.json()["error"] == "student_id_mismatch"

def test_mobile_attendance_jwt_success(running_bridge):
    bridge, port = running_bridge
    bridge.auth_required = True
    
    # Token matches FAISS result ("241FA18001")
    alice_token = create_test_jwt("241FA18001", bridge.jwt_secret)
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-JWT-5",
        "camera_id": "CAM-1",
        "image_b64": base64.b64encode(b"dummy").decode("utf-8")
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    headers = {"Authorization": f"Bearer {alice_token}"}
    response = httpx.post(url, json=payload, headers=headers)
    assert response.status_code == 200
    assert response.json()["student_id"] == "241FA18001"

def test_mobile_attendance_geofence_missing(running_bridge):
    bridge, port = running_bridge
    bridge.geofence_enabled = True
    
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-GEO-1",
        "camera_id": "CAM-1",
        "image_b64": base64.b64encode(b"dummy").decode("utf-8")
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    response = httpx.post(url, json=payload)
    assert response.status_code == 400
    assert response.json()["error"] == "missing_location"

def test_mobile_attendance_geofence_out_of_bounds(running_bridge):
    bridge, port = running_bridge
    bridge.geofence_enabled = True
    
    # Coordinates far from campus anchors (e.g. Hyderabad coordinates)
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-GEO-2",
        "camera_id": "CAM-1",
        "image_b64": base64.b64encode(b"dummy").decode("utf-8"),
        "latitude": 17.4483,
        "longitude": 78.3741
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    response = httpx.post(url, json=payload)
    assert response.status_code == 403
    assert response.json()["error"] == "out_of_geofence"

def test_mobile_attendance_geofence_in_bounds(running_bridge):
    bridge, port = running_bridge
    bridge.geofence_enabled = True
    
    # Coordinate very close to first campus anchor point (16.232381113047342, 80.54866841967524)
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-GEO-3",
        "camera_id": "CAM-1",
        "image_b64": base64.b64encode(b"dummy").decode("utf-8"),
        "latitude": 16.2324,
        "longitude": 80.5487
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    response = httpx.post(url, json=payload)
    assert response.status_code == 200
    assert response.json()["student_id"] == "241FA18001"

def test_mobile_attendance_quality_rejected(running_bridge, mock_quality_scorer):
    _, mock_scorer_instance = mock_quality_scorer
    bridge, port = running_bridge
    
    # Configure mock quality scorer to reject
    mock_result = MagicMock()
    mock_result.rejected = True
    mock_result.quality_score = 0.12
    mock_result.reject_reason = "quality_below_threshold (0.12 < 0.25)"
    mock_scorer_instance.score.return_value = mock_result
    
    payload = {
        "room_id": "ROOM-1",
        "session_id": "SESSION-QUAL-1",
        "camera_id": "CAM-1",
        "image_b64": base64.b64encode(b"dummy").decode("utf-8")
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    response = httpx.post(url, json=payload)
    assert response.status_code == 400
    assert response.json()["error"] == "bad_quality"
    assert "quality_below_threshold" in response.json()["detail"]

def test_mobile_attendance_concurrency(running_bridge):
    bridge, port = running_bridge
    
    # Create 5 parallel requests
    payload = {
        "room_id": "ROOM-CONC",
        "session_id": "SESSION-CONC",
        "camera_id": "CAM-CONC",
        "image_b64": base64.b64encode(b"dummy").decode("utf-8")
    }
    
    url = f"http://127.0.0.1:{port}/mobile_attendance"
    
    def send_request(idx):
        # Slightly alter session ID to bypass duplicate gate if sent sequentially,
        # but here we want to ensure threads handle it. We can add a unique student_id mapping if needed.
        # But even with duplicates, they should return status 200 concurrent responses.
        res = httpx.post(url, json=payload, timeout=2.0)
        return res.status_code

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(send_request, i) for i in range(5)]
        results = [f.result() for f in futures]
        
    for code in results:
        assert code == 200
