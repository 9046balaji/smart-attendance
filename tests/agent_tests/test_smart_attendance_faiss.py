from unittest.mock import MagicMock, patch

import pytest
from app.core.database import get_db
from app.core.security import get_current_user
from httpx import ASGITransport, AsyncClient

from services.app.main import app


@pytest.fixture(autouse=True)
def auth_override():
    app.dependency_overrides[get_current_user] = lambda: {"id": "super_123", "role": "superadmin"}
    # mock get_db to prevent real DB connection attempts during audit logging
    mock_db = MagicMock()
    app.dependency_overrides[get_db] = lambda: mock_db
    
    yield
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_db, None)

@pytest.fixture(autouse=True)
def mock_audit_log():
    with patch("app.api.routers.agents.faiss_agent_routes.write_audit_log") as m:
        yield m

@pytest.mark.asyncio
@patch("app.ai.tools.face.faiss_tools.IndexInfoTool")
async def test_faiss_status(mock_tool_cls):
    mock_tool = MagicMock()
    mock_tool.forward.return_value = "INDEX INFO REPORT"
    mock_tool_cls.return_value = mock_tool

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/agent/faiss/status")

    assert response.status_code == 200
    data = response.json()
    assert data["report"] == "INDEX INFO REPORT"

@pytest.mark.asyncio
@patch("app.ai.tools.face.faiss_tools.ValidateIndexTool")
async def test_faiss_validate(mock_tool_cls):
    mock_tool = MagicMock()
    mock_tool.forward.return_value = "VALID INDEX"
    mock_tool_cls.return_value = mock_tool

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/v1/agent/faiss/validate")

    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True

@pytest.mark.asyncio
@patch("app.ai.tools.face.faiss_tools.EraseStudentTool")
async def test_faiss_erase_student(mock_tool_cls):
    mock_tool = MagicMock()
    mock_tool.forward.return_value = "SUCCESSFULLY ERASED"
    mock_tool_cls.return_value = mock_tool

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.delete("/api/v1/agent/faiss/student/STU123")

    assert response.status_code == 200
    data = response.json()
    assert data["erased"] is True
    assert data["student_id"] == "STU123"

@pytest.mark.asyncio
@patch("app.ai.tools.face.faiss_tools.ErasureStatusTool")
async def test_faiss_erasure_status(mock_tool_cls):
    mock_tool = MagicMock()
    mock_tool.forward.return_value = "ERASED"
    mock_tool_cls.return_value = mock_tool

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/agent/faiss/student/STU123/erasure-status")

    assert response.status_code == 200
    data = response.json()
    assert data["report"] == "ERASED"

@pytest.mark.asyncio
@patch("app.api.routers.agents.faiss_agent_routes.create_job")
async def test_faiss_backup_job(mock_create_job):
    mock_create_job.return_value = "job-456"

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/v1/agent/faiss/backup", json={
            "index_path": "data/test.bin",
            "backup_path": "data/backup.bin"
        })

    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == "job-456"
    assert data["status"] == "QUEUED"

@pytest.mark.asyncio
@patch("app.api.routers.agents.faiss_agent_routes.create_job")
async def test_faiss_rebuild_job(mock_create_job):
    mock_create_job.return_value = "job-789"

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/v1/agent/faiss/rebuild", json={
            "index_path": "data/test.bin"
        })

    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == "job-789"
    assert data["status"] == "QUEUED"

@pytest.mark.asyncio
@patch("app.api.routers.agents.faiss_agent_routes.get_job")
async def test_faiss_job_status(mock_get_job):
    mock_get_job.return_value = {
        "status": "COMPLETED",
        "result_summary": "Job finished successfully",
        "error_detail": None
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/agent/faiss/job/job-123")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "COMPLETED"
    assert data["result"] == "Job finished successfully"
