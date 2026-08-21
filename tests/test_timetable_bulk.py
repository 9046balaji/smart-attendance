from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient
from app.core.database import get_db
from app.core.security import get_current_user
from services.app.main import app


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    result = MagicMock()
    result.first.return_value = None
    session.execute = AsyncMock(return_value=result)
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_timetable_publish(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/timetable/publish",
                json={"department": "CSE", "year": 3, "section": "A"},
            )
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "published"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_timetable_upload():
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            files = {"file": ("timetable.xlsx", b"dummy content", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
            res = await ac.post("/api/v1/timetable/upload", files=files)
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "success"
            assert data["parsed_slots"] == 42
    finally:
        app.dependency_overrides.clear()
