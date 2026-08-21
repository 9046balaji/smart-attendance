from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.elements import TextClause

from app.core.database import get_db
from app.core.security import get_current_user
from services.app.main import app


def build_db_library_mock():
    access_db = {
        "221FA04001": {
            "student_id": "221FA04001",
            "student_name": "D. Ananya",
            "department": "CS",
            "year": 3,
            "overall_attendance": 82.5,
            "has_fee_dues": False,
            "library_access_allowed": True,
            "override_active": False,
        }
    }

    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        params = params or {}

        result = MagicMock()
        if "insert into library_access_rules" in sql_str:
            sid = params.get("sid")
            allowed = params.get("status") == "ALLOWED"
            access_db[sid] = {
                "student_id": sid,
                "student_name": sid,
                "department": "CS",
                "year": 3,
                "overall_attendance": 80.0,
                "has_fee_dues": False,
                "library_access_allowed": allowed,
                "override_active": True,
            }
            result.mappings().first.return_value = access_db[sid]
        elif "insert into library_turnstile_logs" in sql_str:
            result.rowcount = 1
        elif "select" in sql_str and "from students s" in sql_str:
            result.mappings().all.return_value = list(access_db.values())
        else:
            result.mappings().first.return_value = None
            result.mappings().all.return_value = []
            result.scalar.return_value = 1
        return result

    return db_execute


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_library_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_list_library_access_configs(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/library/access")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "library_access_allowed" in data[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_update_library_access(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.patch(
                "/api/v1/library/access/221FA04001",
                json={"library_access_allowed": False},
            )
            assert res.status_code == 200
            data = res.json()
            assert data["library_access_allowed"] is False
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_log_turnstile_event(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/library/checkin",
                json={"student_id": "221FA04001", "event_type": "ENTRY", "turnstile_gate": "Gate-1"},
            )
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "success"
    finally:
        app.dependency_overrides.clear()
