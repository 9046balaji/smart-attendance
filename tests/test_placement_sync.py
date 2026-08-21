from io import BytesIO
from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.elements import TextClause

from app.core.database import get_db
from app.core.security import get_current_user
from services.app.main import app


def build_db_placement_mock():
    anomalies_db = [
        {
            "student_id": "221FA04001",
            "student_name": "D. Ananya",
            "department": "CS",
            "year": 3,
            "event_name": "TCS Campus Recruitment Drive",
            "date": "2026-08-15",
            "od_request_status": "NONE",
            "officially_participated": True,
            "anomaly_type": "placement_without_od",
        }
    ]

    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        params = params or {}

        result = MagicMock()
        if "insert into placement_drives" in sql_str:
            result.scalar.return_value = 1
        elif "select" in sql_str and "from placement_rosters" in sql_str:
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
    session.execute = AsyncMock(side_effect=build_db_placement_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_list_placement_anomalies(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/placement/events")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "anomaly_type" in data[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_verify_placement_roster(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            csv_content = b"student_id,name\n221FA04001,D. Ananya\n221FA04015,G. Vignesh\n"
            files = {"file": ("roster.csv", BytesIO(csv_content), "text/csv")}
            data = {"event_name": "TCS Campus Drive"}
            res = await ac.post("/api/v1/placement/verify-roster", data=data, files=files)
            assert res.status_code == 200
            res_data = res.json()
            assert res_data["status"] == "success"
            assert res_data["records_processed"] == 2
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_sync_placement_roster(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post("/api/v1/placement/sync-roster?drive_id=1")
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "success"
    finally:
        app.dependency_overrides.clear()
