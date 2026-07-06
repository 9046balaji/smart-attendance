import pytest
from httpx import ASGITransport, AsyncClient
from unittest.mock import patch, MagicMock

from services.app.main import app
from app.core.security import get_current_user
from app.core.database import get_db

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
    with patch("app.api.routers.agents.enrollment_agent_routes.write_audit_log") as m:
        yield m

@pytest.mark.asyncio
@patch("app.api.routers.agents.enrollment_agent_routes.create_job")
@patch("app.api.routers.agents.enrollment_agent_routes.get_job")
async def test_agent_enroll_queued(mock_get_job, mock_create_job):
    mock_create_job.return_value = "job-101"
    # Idempotency check returns no existing non-QUEUED job
    mock_get_job.return_value = None

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/v1/agent/enroll", json={
            "csv_path": "data/students.csv",
            "section": "A",
            "prompt_addendum": "Ensure quality",
            "idempotency_key": "idem-123"
        })

    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == "job-101"
    assert data["status"] == "QUEUED"

@pytest.mark.asyncio
@patch("app.api.routers.agents.enrollment_agent_routes.create_job")
@patch("app.api.routers.agents.enrollment_agent_routes.get_job")
async def test_agent_enroll_idempotency_hit(mock_get_job, mock_create_job):
    mock_create_job.return_value = "job-102"
    # Idempotency check returns existing COMPLETED job
    mock_get_job.return_value = {
        "status": "COMPLETED",
        "result_summary": "Enrolled 10 students",
        "error_detail": None
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/v1/agent/enroll", json={
            "csv_path": "data/students.csv",
            "section": "A",
            "idempotency_key": "idem-123"
        })

    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == "job-102"
    assert data["status"] == "COMPLETED"
    assert data["result"] == "Enrolled 10 students"

@pytest.mark.asyncio
@patch("app.api.routers.agents.enrollment_agent_routes.create_job")
async def test_agent_retry(mock_create_job):
    mock_create_job.return_value = "job-retry-202"

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/v1/agent/retry", json={
            "section": "B",
            "prompt_addendum": "Retry failed items"
        })

    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == "job-retry-202"
    assert data["status"] == "QUEUED"

@pytest.mark.asyncio
@patch("app.api.routers.agents.enrollment_agent_routes.get_job")
async def test_get_agent_task_status(mock_get_job):
    mock_get_job.return_value = {
        "status": "RUNNING",
        "result_summary": None,
        "error_detail": None
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/agent/task/job-999")

    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == "job-999"
    assert data["status"] == "RUNNING"

@pytest.mark.asyncio
@patch("app.api.routers.agents.enrollment_agent_routes._create_enrollment_agent")
async def test_agent_get_enroll_status(mock_create_agent):
    mock_agent = MagicMock()
    mock_agent.run.return_value = "Enrollment status: 100% complete."
    mock_create_agent.return_value = mock_agent

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/agent/enroll-status?section=A")

    assert response.status_code == 200
    data = response.json()
    assert data["section"] == "A"
    assert data["agent_response"] == "Enrollment status: 100% complete."
