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
    result.mappings().all.return_value = []
    session.execute = AsyncMock(return_value=result)
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_get_faculty_load(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/analytics/faculty-load?department=CSE")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_export_faculty_load(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/analytics/faculty-load/export?department=CSE")
            assert res.status_code == 200
            assert "text/csv" in res.headers["content-type"]
            assert "Faculty ID,Faculty Name" in res.text
    finally:
        app.dependency_overrides.clear()
