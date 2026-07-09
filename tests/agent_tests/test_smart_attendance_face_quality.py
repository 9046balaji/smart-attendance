import io
import os
from unittest.mock import MagicMock, patch

import pytest
from app.core.database import get_db
from app.core.security import get_current_user
from httpx import ASGITransport, AsyncClient

from services.app.main import app


@pytest.fixture(autouse=True)
def auth_override():
    app.dependency_overrides[get_current_user] = lambda: {"id": "super_123", "role": "superadmin"}
    mock_db = MagicMock()
    app.dependency_overrides[get_db] = lambda: mock_db
    
    yield
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_db, None)

@pytest.fixture(autouse=True)
def mock_audit_log():
    with patch("app.api.routers.agents.agent_routes.write_audit_log") as m:
        yield m

def _create_dummy_image_bytes():
    from PIL import Image
    img = Image.new("RGB", (100, 100), color="blue")
    b = io.BytesIO()
    img.save(b, format="JPEG")
    return b.getvalue()

@pytest.mark.asyncio
@patch.dict(os.environ, {"OPENAI_API_KEY": "fake_key"})
@patch("app.api.routers.agents.agent_routes.create_quality_agent")
async def test_agent_photo_quality_llm(mock_create_agent):
    mock_agent = MagicMock()
    mock_agent.run.return_value = "The photo is perfectly clear. ACCEPTED"
    mock_create_agent.return_value = mock_agent

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        files = {"file": ("test.jpg", _create_dummy_image_bytes(), "image/jpeg")}
        response = await client.post("/api/v1/agent/photo-quality", files=files)

    assert response.status_code == 200
    data = response.json()
    assert data["verdict"] == "ACCEPTED"
    assert "ACCEPTED" in data["feedback"]
    assert data["raw_metrics"]["mode"] == "llm"

@pytest.mark.asyncio
@patch.dict(os.environ, {}, clear=True) # Ensure no API keys are set
@patch("app.api.routers.agents.agent_routes.run_rule_based_quality")
async def test_agent_photo_quality_fallback(mock_run_rule_based):
    mock_run_rule_based.return_value = MagicMock(
        verdict="REJECTED",
        feedback="FAIL: resolution too low",
        raw_metrics={"resolution": "FAIL", "face": "1 face", "blur": "PASS", "brightness": "PASS"},
        dict=lambda: {
            "verdict": "REJECTED",
            "feedback": "FAIL: resolution too low",
            "raw_metrics": {"resolution": "FAIL", "face": "1 face", "blur": "PASS", "brightness": "PASS"}
        }
    )
    # the router returns result directly in fallback mode, which is a PhotoQualityResponse model
    # Wait, run_rule_based_quality returns PhotoQualityResponse model, which is serialized to JSON

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        files = {"file": ("test.jpg", _create_dummy_image_bytes(), "image/jpeg")}
        response = await client.post("/api/v1/agent/photo-quality", files=files)

    assert response.status_code == 200
    data = response.json()
    assert data["verdict"] == "REJECTED"
    assert data["raw_metrics"]["resolution"] == "FAIL"

@pytest.mark.asyncio
async def test_agent_photo_quality_invalid_file():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Provide text/plain instead of image/*
        files = {"file": ("test.txt", b"not an image", "text/plain")}
        response = await client.post("/api/v1/agent/photo-quality", files=files)

    assert response.status_code == 400
    assert "File must be an image" in response.text
