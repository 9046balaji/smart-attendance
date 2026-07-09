from unittest.mock import AsyncMock, MagicMock

import pytest
from services.app.api.routers.student_portal.student_portal_routes import get_current_student
from services.app.core.database import get_db
from services.app.main import app
from fastapi.testclient import TestClient


@pytest.fixture
def override_get_db():
    mock_db = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_db
    yield mock_db
    app.dependency_overrides.pop(get_db, None)

@pytest.fixture
def override_get_current_student():
    student = {"id": "S123", "section_id": 1, "is_active": True}
    app.dependency_overrides[get_current_student] = lambda: student
    yield student
    app.dependency_overrides.pop(get_current_student, None)

def test_student_od_submission_success(override_get_db, override_get_current_student):
    # Mock the database queries
    # First query: fetch sessions
    override_get_db.execute.return_value.mappings.return_value.all.side_effect = [
        [{"id": "c1f7a01a-3a2b-4d43-85e7-a9a7b539c2d1"}], # session query
    ]
    
    # Second query: insert OD request
    insert_mock = AsyncMock()
    insert_mock.mappings.return_value.first.return_value = {
        "id": 999,
        "event_name": "Tech Fest 2026",
        "status": "pending",
        "requested_at": None,
    }
    
    # Configure the execute mock to return the insert mock on the second call
    async def mock_execute(query, params=None):
        query_str = str(query)
        if "SELECT id FROM sessions" in query_str:
            res = MagicMock()
            res.mappings.return_value.all.return_value = [{"id": "c1f7a01a-3a2b-4d43-85e7-a9a7b539c2d1"}]
            return res
        elif "INSERT INTO od_requests" in query_str:
            res = MagicMock()
            res.mappings.return_value.first.return_value = {
                "id": 999,
                "event_name": "Tech Fest 2026",
                "status": "pending",
                "requested_at": None,
            }
            return res
        return MagicMock()
        
    override_get_db.execute = mock_execute

    client = TestClient(app)
    
    payload = {
        "eventName": "Tech Fest 2026",
        "eventDate": "2026-07-07",
        "duration": 2,
        "reason": "Participating in robotics competition"
    }
    
    response = client.post("/api/v1/student/od-requests", json=payload)
    assert response.status_code == 201
    
    data = response.json()
    assert data["id"] == "999"
    assert data["event_name"] == "Tech Fest 2026"
    assert data["status"] == "pending"
