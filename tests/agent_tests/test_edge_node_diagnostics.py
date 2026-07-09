from unittest.mock import MagicMock, patch

import pytest
from app.core.database import get_db
from app.core.security import get_current_user
from httpx import ASGITransport, AsyncClient

from services.app.main import app


@pytest.fixture(autouse=True)
def auth_override():
    app.dependency_overrides[get_current_user] = lambda: {"id": "super_123", "role": "superadmin"}
    # mock get_db to prevent real DB connection attempts
    mock_db = MagicMock()
    app.dependency_overrides[get_db] = lambda: mock_db
    
    yield
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_db, None)

@pytest.fixture(autouse=True)
def mock_audit_log():
    with patch("app.api.routers.agents.diagnostics_agent_routes.write_audit_log") as m:
        yield m

@pytest.mark.asyncio
@patch("app.ai.tools.ops.health_check.HealthCheckTool")
async def test_agent_diagnose_health(mock_tool_cls):
    mock_tool = MagicMock()
    mock_tool.forward.return_value = "All systems operational"
    mock_tool_cls.return_value = mock_tool

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/agent/diagnose/health?target=all")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["report"] == "All systems operational"
    
    mock_tool.forward.assert_called_once_with(target="all")

@pytest.mark.asyncio
@patch("app.api.routers.agents.diagnostics_agent_routes._create_diagnostics_agent")
async def test_agent_diagnose_gpu(mock_create_agent):
    mock_agent = MagicMock()
    mock_agent.run.return_value = "GPU 0: NVIDIA A100 - 45C - 100% load"
    mock_create_agent.return_value = mock_agent

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/agent/diagnose/gpu")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "NVIDIA" in data["report"]

@pytest.mark.asyncio
@patch("app.api.routers.agents.diagnostics_agent_routes.create_job")
async def test_agent_troubleshoot(mock_create_job):
    mock_create_job.return_value = "job-diag-303"

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/v1/agent/diagnose/troubleshoot", json={
            "query": "Check why redis is crashing",
            "service": "redis"
        })

    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == "job-diag-303"
    assert data["status"] == "QUEUED"

@pytest.mark.asyncio
@patch("app.api.routers.agents.diagnostics_agent_routes.get_job")
async def test_get_diag_task_status(mock_get_job):
    mock_get_job.return_value = {
        "status": "COMPLETED",
        "result_summary": "Restarted redis successfully",
        "error_detail": None
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/agent/diagnose/task/job-diag-303")

    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == "job-diag-303"
    assert data["status"] == "COMPLETED"
    assert data["result"] == "Restarted redis successfully"
