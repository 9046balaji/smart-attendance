from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.elements import TextClause

from app.core.database import get_db
from app.core.security import get_current_user
from services.app.main import app


def build_db_curriculum_mock():
    versions_db = {
        "1": {
            "id": 1,
            "code": "REG-R22",
            "regulation": "R22 Regulation",
            "title": "R22 Regulation",
            "effective_year": 2022,
            "total_credits": 160,
            "status": "ACTIVE",
        }
    }

    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        params = params or {}

        result = MagicMock()
        if "insert into curriculum_versions" in sql_str:
            vid = 2
            code = params.get("code", "REG-TEST")
            versions_db[str(vid)] = {
                "id": vid,
                "code": code,
                "regulation": params.get("reg"),
                "title": params.get("title"),
                "effective_year": params.get("eyear"),
                "total_credits": params.get("credits"),
                "status": params.get("status", "ACTIVE"),
            }
            result.scalar.return_value = vid
            result.mappings().first.return_value = versions_db[str(vid)]
        elif "select" in sql_str and "where id::text" in sql_str:
            vid = params.get("vid")
            r = versions_db.get(vid) or list(versions_db.values())[0]
            result.mappings().first.return_value = r
        elif "select" in sql_str and "from curriculum_versions" in sql_str:
            result.mappings().all.return_value = list(versions_db.values())
        else:
            result.mappings().first.return_value = None
            result.mappings().all.return_value = []
            result.scalar.return_value = 1
        return result

    return db_execute


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_curriculum_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_list_curriculum_versions(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/curriculum/versions")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "regulation_name" in data[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_curriculum_version(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/curriculum/versions",
                json={
                    "regulation_name": "R25 Regulation",
                    "batch_start_year": 2025,
                    "batch_end_year": 2029,
                    "total_credits_required": 160,
                    "applicable_departments": ["CS", "AI"],
                    "min_attendance_threshold": 75.0,
                    "status": "draft",
                },
            )
            assert res.status_code == 201
            data = res.json()
            assert data["regulation_name"] == "R25 Regulation"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_get_curriculum_version(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/curriculum/versions/1")
            assert res.status_code == 200
            data = res.json()
            assert "regulation_name" in data
    finally:
        app.dependency_overrides.clear()
