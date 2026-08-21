from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.elements import TextClause

from app.core.database import get_db
from app.core.security import get_current_user
from services.app.main import app


def build_db_hostel_mock():
    anomalies_db = [
        {
            "id": 1,
            "student_id": "221FA04001",
            "student_name": "D. Ananya",
            "department": "CS",
            "year": 3,
            "date": "2026-08-21",
            "hostel_status": "outing",
            "attendance_status": "present",
            "out_time": "09:15 AM",
            "expected_in_time": "06:00 PM",
            "gate_approved_by": "Chief Warden",
        }
    ]

    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        params = params or {}

        result = MagicMock()
        if "insert into hostel_outing_passes" in sql_str:
            result.scalar.return_value = 1
        elif "select" in sql_str and "from hostel_outing_passes" in sql_str:
            result.mappings().all.return_value = anomalies_db
        else:
            result.mappings().first.return_value = None
            result.mappings().all.return_value = []
            result.scalar.return_value = 1
        return result

    return db_execute


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_hostel_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_list_hostel_anomalies(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/hostel/anomalies")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "hostel_status" in data[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_sync_outing_logs(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/hostel/outing-logs?sync=true&date=2026-08-21")
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "success"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_outing_pass(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/hostel/outing-pass",
                json={"student_id": "221FA04001", "pass_type": "DAY_OUTING", "destination": "Guntur City"},
            )
            assert res.status_code == 201
            data = res.json()
            assert data["status"] == "success"
    finally:
        app.dependency_overrides.clear()
