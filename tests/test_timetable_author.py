from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.elements import TextClause

from app.core.database import get_db
from app.core.security import get_current_user
from services.app.main import app


def build_db_timetable_mock():
    drafts_db = {
        "1": {
            "id": 1,
            "day_code": "Mon",
            "start_time": "08:30:00",
            "end_time": "09:20:00",
            "subject_code": "CS301",
            "subject_name": "FLAT",
            "faculty_id": "FAC01",
            "faculty_name": "Dr. A. Srinivas",
            "room": "R101",
            "section": "CS-3-A",
        }
    }

    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        params = params or {}

        result = MagicMock()
        if "insert into timetable_draft_slots" in sql_str:
            result.mappings().first.return_value = list(drafts_db.values())[0]
        elif "delete from timetable_draft_slots" in sql_str:
            result.rowcount = 1
        elif "select" in sql_str and "from timetable_draft_slots" in sql_str:
            result.mappings().all.return_value = list(drafts_db.values())
            result.first.return_value = None
        else:
            result.mappings().first.return_value = None
            result.mappings().all.return_value = []
            result.first.return_value = None
        return result

    return db_execute


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_timetable_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_list_draft_slots(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/timetable/slots?department=CS&year=3&section=A")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "subject_code" in data[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_save_slots_bulk(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/timetable/slots/bulk",
                json={
                    "department": "CS",
                    "year": 3,
                    "section": "A",
                    "slots": [
                        {
                            "day_code": "Mon",
                            "period": 1,
                            "start_time": "08:30:00",
                            "end_time": "09:20:00",
                            "subject_code": "CS301",
                            "subject_name": "FLAT",
                            "faculty_id": "FAC01",
                            "room": "R101",
                            "department": "CS",
                            "year": 3,
                            "section": "A",
                        }
                    ],
                },
            )
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "success"
            assert data["saved_count"] == 1
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_publish_timetable(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/timetable/publish",
                json={"department": "CS", "year": 3, "section": "A"},
            )
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "published"
    finally:
        app.dependency_overrides.clear()
