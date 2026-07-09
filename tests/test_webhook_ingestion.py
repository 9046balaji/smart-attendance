from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from app.core.database import get_db
from app.core.security import verify_edge_api_key
from httpx import ASGITransport, AsyncClient

from services.app.main import app


@pytest.fixture
def mock_db():
    db = AsyncMock()
    # Stub db.execute to return a mock result
    result = MagicMock()
    result.first.return_value = ("session-uuid-1234",)
    result.scalar.return_value = "session-uuid-1234"
    db.execute.return_value = result
    db.commit = AsyncMock()
    return db

@pytest.fixture(autouse=True)
def setup_overrides(mock_db):
    app.dependency_overrides[verify_edge_api_key] = lambda: {"api_key": "test_key", "device_id": "EDGE-A101"}
    app.dependency_overrides[get_db] = lambda: mock_db
    yield
    app.dependency_overrides.pop(verify_edge_api_key, None)
    app.dependency_overrides.pop(get_db, None)

@pytest.mark.asyncio
async def test_webhook_unsupported_signature_algorithm():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/attendance/event",
            headers={"X-API-Key": "test_key"},
            json={
                "device_id": "EDGE-A101",
                "room_id": "A101",
                "student_id": "241FA18001",
                "session_id": "session-123",
                "timestamp": 1742600000.123456,
                "confidence": 0.9,
                "camera_id": "cam_0",
                "edge_sig_algo": "UNSUPPORTED",
                "edge_signature": "dummy",
            },
        )
    
    assert response.status_code == 401
    assert "Unsupported edge signature algorithm" in response.json()["detail"]

@pytest.mark.asyncio
@patch("app.api.routers.attendance.webhook_routes.verify_event_signature")
async def test_webhook_invalid_signature(mock_verify_signature):
    mock_verify_signature.return_value = False
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/attendance/event",
            headers={"X-API-Key": "test_key"},
            json={
                "device_id": "EDGE-A101",
                "room_id": "A101",
                "student_id": "241FA18001",
                "session_id": "session-123",
                "timestamp": 1742600000.123456,
                "confidence": 0.9,
                "camera_id": "cam_0",
                "edge_sig_algo": "HMAC-SHA256",
                "edge_signature": "invalid_signature",
            },
        )
        
    assert response.status_code == 401
    assert "Invalid event signature" in response.json()["detail"]

@pytest.mark.asyncio
@patch("app.api.routers.attendance.webhook_routes.verify_event_signature")
async def test_webhook_valid_event_ingestion(mock_verify_signature, mock_db):
    mock_verify_signature.return_value = True
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/attendance/event",
            headers={"X-API-Key": "test_key"},
            json={
                "device_id": "EDGE-A101",
                "room_id": "A101",
                "student_id": "241FA18001",
                "session_id": "free_run_2026-07-06",
                "timestamp": 1742600000.123456,
                "confidence": 0.92,
                "camera_id": "cam_0",
                "edge_sig_algo": "HMAC-SHA256",
                "edge_signature": "valid_signature",
            },
        )
        
    assert response.status_code == 201
    assert response.json() == {"status": "accepted", "student_id": "241FA18001"}
    
    # Verify DB commands were called and committed
    assert mock_db.execute.call_count >= 3
    assert mock_db.commit.called
