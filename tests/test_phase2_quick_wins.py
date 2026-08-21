from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.elements import TextClause

from app.api.routers.student_portal.student_portal_routes import get_current_student
from app.core.database import get_db
from app.core.security import get_current_user
from services.app.main import app


def build_db_mock():
    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()

        result = MagicMock()
        if "select id, student_id, subject_id from condonation_requests" in sql_str:
            result.mappings().first.return_value = {
                "id": 1,
                "student_id": "22CS1A0541",
                "subject_id": 101,
            }
        elif "select * from condonation_requests" in sql_str:
            result.mappings().first.return_value = {
                "id": 1,
                "student_id": "22CS1A0541",
                "subject_id": 101,
                "hod_decision": "approved",
                "hod_remarks": "VC approved",
                "applied_on": "2026-08-21T10:00:00",
            }
        else:
            result.mappings().first.return_value = None
            result.mappings().all.return_value = []
        return result

    return db_execute


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_faiss_lock_status_endpoint(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "admin-1",
        "role": "superadmin",
    }
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/agent/faiss/lock-status")
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "unlocked"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_student_today_schedule_endpoint(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_student] = lambda: {
        "id": "22CS1A0541",
        "name": "D. Ananya",
        "department": "CSE",
        "year": 4,
        "section": "A",
        "is_active": True,
    }
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/student/schedule/today")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "subject_code" in data[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_vc_decide_condonation_endpoint(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "admin-1",
        "role": "admin",
    }
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/condonation-requests/1/vc-decide",
                json={"decision": "approved", "fee_amount": 500, "remarks": "Approved by VC"},
            )
            assert res.status_code == 200
            data = res.json()
            assert data["id"] == 1
    finally:
        app.dependency_overrides.clear()
