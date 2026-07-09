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


@pytest.mark.asyncio
@patch("app.api.routers.agents.enrollment_agent_routes.get_job")
@patch("app.api.routers.agents.enrollment_agent_routes.mark_cancelled")
async def test_agent_cancel_task(mock_mark_cancelled, mock_get_job):
    mock_get_job.return_value = {
        "status": "RUNNING",
        "result_summary": None,
        "error_detail": None
    }
    mock_mark_cancelled.return_value = True

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/v1/agent/task/job-999/cancel")

    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == "job-999"
    assert data["status"] == "CANCELLED"


@pytest.mark.asyncio
@patch("app.ai.jobs.get_job")
@patch("app.core.database.async_session_factory")
async def test_agent_stream_task(mock_session_factory, mock_get_job):
    # Setup mock session factory to avoid physical DB connection
    class AsyncContextManagerMock:
        async def __aenter__(self):
            return MagicMock()
        async def __aexit__(self, exc_type, exc_val, exc_tb):
            pass

    mock_session_factory.return_value = AsyncContextManagerMock()

    # Use an async helper for the side effect so it is awaitable
    async def mock_get_job_side_effect(*args, **kwargs):
        if not hasattr(mock_get_job_side_effect, "calls"):
            mock_get_job_side_effect.calls = [
                {"status": "QUEUED", "result_summary": None, "error_detail": None},
                {"status": "RUNNING", "result_summary": None, "error_detail": None},
                {"status": "COMPLETED", "result_summary": "Done", "error_detail": None}
            ]
        if mock_get_job_side_effect.calls:
            return mock_get_job_side_effect.calls.pop(0)
        return {"status": "COMPLETED", "result_summary": "Done", "error_detail": None}

    mock_get_job.side_effect = mock_get_job_side_effect

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # We can send request to the stream endpoint
        response = await client.get("/api/v1/agent/task/job-999/stream")

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    body = response.text
    assert "QUEUED" in body
    assert "RUNNING" in body
    assert "COMPLETED" in body


def test_agent_step_callback_execution():
    from unittest.mock import MagicMock, patch

    from app.ai.callbacks import create_agent_step_callback
    from smolagents import ActionStep

    mock_session = MagicMock()

    with patch("app.ai.agent.memory._get_sync_session") as mock_get_session:
        mock_get_session.return_value = mock_session

        callback = create_agent_step_callback("job-123", "postgresql://localhost/db", "enrollment")

        # Construct a mock ActionStep
        step = MagicMock(spec=ActionStep)
        step.step_number = 2

        tool_call = MagicMock()
        tool_call.name = "detect_enrollment_face"
        tool_call.arguments = {"photo_path": "test.jpg"}
        step.tool_calls = [tool_call]

        timing = MagicMock()
        timing.start_time = 100.0
        timing.end_time = 101.5
        step.timing = timing

        step.error = None
        step.action_output = "Face detected successfully"

        callback(step, None)

        # Verify the session was retrieved and executed
        assert mock_get_session.called
        assert mock_session.__enter__.return_value.execute.call_count == 2

