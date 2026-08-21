from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.elements import TextClause

from app.core.database import get_db
from app.core.security import get_current_user
from services.app.main import app


def build_db_sabbatical_mock():
    sabbaticals_db = {
        "1": {
            "id": 1,
            "student_id": "211FA04112",
            "student_name": "K. Rithvik",
            "department": "CS",
            "year": 3,
            "dropped_semester": "EVEN 2023",
            "reason": "Official Startup Incubation Semester-DROP",
            "approved_by": "Dean Academics",
            "effective_date": "2023-12-10",
            "status": "active",
        }
    }

    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        params = params or {}

        result = MagicMock()
        if "insert into sabbatical_requests" in sql_str:
            sid = 2
            sabbaticals_db[str(sid)] = {
                "id": sid,
                "student_id": params.get("sid"),
                "student_name": "Test Student",
                "department": "CS",
                "year": 3,
                "dropped_semester": params.get("ltype"),
                "reason": params.get("reason"),
                "approved_by": "Dean Academics",
                "effective_date": "2026-08-21",
                "status": "active",
            }
            result.scalar.return_value = sid
            result.mappings().first.return_value = sabbaticals_db[str(sid)]
        elif "select" in sql_str and "from sabbatical_requests" in sql_str:
            result.mappings().all.return_value = list(sabbaticals_db.values())
        elif "select" in sql_str and "from faculty_credit_ledger" in sql_str:
            result.mappings().all.return_value = [
                {
                    "student_id": "221FA04001",
                    "student_name": "D. Ananya",
                    "total_credits_earned": 110,
                    "credits_vfstr": 80,
                    "credits_transferred": 30,
                    "institutes_transferred_from": "JNTU Hyderabad",
                    "credit_compliance_check": True,
                }
            ]
        else:
            result.mappings().first.return_value = None
            result.mappings().all.return_value = []
            result.scalar.return_value = 1
        return result

    return db_execute


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_sabbatical_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_list_sabbaticals(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/sabbatical/list")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "dropped_semester" in data[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_sabbatical(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/sabbatical/create",
                json={
                    "student_id": "221FA04015",
                    "dropped_semester": "ODD 2024",
                    "reason": "Medical Treatment / Recovery",
                    "status": "active",
                },
            )
            assert res.status_code == 201
            data = res.json()
            assert data["student_id"] == "221FA04015"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_get_credit_ledger(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/sabbatical/credit-ledger")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "total_credits_earned" in data[0]
    finally:
        app.dependency_overrides.clear()
