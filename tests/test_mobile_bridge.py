import base64
import json
import time
import pytest
import httpx
import numpy as np
from unittest.mock import MagicMock, patch
from src.core.mobile_bridge import MobileBridge
from src.core.event_sender import AttendanceEvent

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
        "match_threshold": 0.65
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
