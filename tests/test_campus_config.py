from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.elements import TextClause

from app.core.database import get_db
from app.core.security import get_current_user
from services.app.main import app


def build_db_campus_mock():
    campuses_db = {
        "1": {
            "id": 1,
            "code": "VFSTR-VAD",
            "name": "VFSTR Vadlamudi Main Campus",
            "location": "Guntur, Andhra Pradesh",
            "status": "ACTIVE",
        }
    }

    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        params = params or {}

        result = MagicMock()
        if "insert into campuses" in sql_str:
            cid = 2
            code = params.get("code", "VFSTR-TEST")
            campuses_db[str(cid)] = {
                "id": cid,
                "code": code,
                "name": params.get("name"),
                "location": params.get("loc"),
                "status": "ACTIVE",
            }
            result.scalar.return_value = cid
            result.mappings().first.return_value = campuses_db[str(cid)]
        elif "delete from campuses" in sql_str:
            result.rowcount = 1
        elif "select" in sql_str and "from campuses" in sql_str:
            result.mappings().all.return_value = list(campuses_db.values())
        else:
            result.mappings().first.return_value = None
            result.mappings().all.return_value = []
            result.scalar.return_value = 1
        return result

    return db_execute


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_campus_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_list_campuses(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/config/campuses")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "code" in data[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_campus(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/config/campuses",
                json={
                    "name": "VFSTR Vizag Off-Campus",
                    "code": "VFSTR-VIZ",
                    "location": "Visakhapatnam, Andhra Pradesh",
                    "schools": [],
                },
            )
            assert res.status_code == 201
            data = res.json()
            assert data["code"] == "VFSTR-VIZ"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_update_campus(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.put(
                "/api/v1/config/campuses/1",
                json={
                    "name": "VFSTR Main Campus Updated",
                    "code": "VFSTR-VAD",
                    "location": "Vadlamudi, AP",
                    "schools": [],
                },
            )
            assert res.status_code == 200
            data = res.json()
            assert data["name"] == "VFSTR Main Campus Updated"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_delete_campus(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.delete("/api/v1/config/campuses/1")
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "success"
    finally:
        app.dependency_overrides.clear()
