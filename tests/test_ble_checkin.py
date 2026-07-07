import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, MagicMock
from app.main import app
from app.core.database import get_db

@pytest.fixture
def override_get_db():
    mock_db = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_db
    yield mock_db
    app.dependency_overrides.pop(get_db, None)

def test_ble_check_in_no_auth(override_get_db):
    client = TestClient(app)
    response = client.post("/api/v1/student/attendance/check-in", json={"encrypted_token": "some_token"})
    assert response.status_code == 401
