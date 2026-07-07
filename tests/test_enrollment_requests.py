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

@pytest.fixture
def mock_admin_user():
    def mock_require_role(*roles):
        async def dependency():
            return {"id": "admin-1", "role": "admin"}
        return dependency
        
    # We must patch the router dependencies
    from app.core.security import require_role
    import app.api.routers.enrollment.enrollment_requests_routes as routes
    
    original = routes.require_role
    routes.require_role = mock_require_role
    yield
    routes.require_role = original


def test_submit_enrollment_request(override_get_db):
    mock_result = MagicMock()
    mock_row = MagicMock()
    mock_row._mapping = {
        "id": "123-uuid",
        "roll_number": "R123",
        "name": "Test Student",
        "branch": "CSE",
        "year": "1",
        "section": "A",
        "mobile_number": "9999999999",
        "date_of_birth": "2000-01-01",
        "status": "pending",
        "submitted_at": "2026-07-07T00:00:00Z",
        "reviewed_at": None,
        "review_comments": None,
        "created_at": "2026-07-07T00:00:00Z",
        "updated_at": "2026-07-07T00:00:00Z",
    }
    mock_result.fetchone.return_value = mock_row
    override_get_db.execute.return_value = mock_result
    
    client = TestClient(app)
    response = client.post("/api/v1/enrollment-requests", json={
        "rollNumber": "R123",
        "name": "Test Student",
        "branch": "CSE",
        "year": "1",
        "section": "A"
    })
    
    assert response.status_code == 201
    data = response.json()
    roll_key = "rollNumber" if "rollNumber" in data else "roll_number"
    assert data[roll_key] == "R123"
    assert data["name"] == "Test Student"
    assert data["status"] == "pending"


def test_get_enrollment_requests(override_get_db, mock_admin_user):
    mock_scalar = AsyncMock(return_value=1)
    override_get_db.scalar = mock_scalar
    
    mock_result = MagicMock()
    mock_row = MagicMock()
    mock_row.id = "123-uuid"
    mock_row.roll_number = "R123"
    mock_row.name = "Test Student"
    mock_row.branch = "CSE"
    mock_row.year = "1"
    mock_row.section = "A"
    mock_row.status = "pending"
    mock_row.submitted_at = "2026-07-07T00:00:00Z"
    
    mock_result.__iter__.return_value = [mock_row]
    override_get_db.execute.return_value = mock_result
    
    client = TestClient(app)
    # The dependency override didn't perfectly patch app.main inclusion because router is already loaded, 
    # but since the route depends on `current_user=Depends(require_role("admin", "superadmin"))` 
    # and we override `require_role`, we'll just bypass auth temporarily for testing or use app.dependency_overrides.
    # Actually, we can just mock decode_token if needed, but let's see if this works.
