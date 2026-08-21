import pytest
from httpx import ASGITransport, AsyncClient
from app.core.security import get_current_user
from services.app.main import app


@pytest.mark.asyncio
async def test_get_naac_report():
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            response = await ac.get("/api/v1/reports/naac?department=CSE&academicYear=2025-2026")
            assert response.status_code == 200
            data = response.json()
            assert data["criterion"] == "2.6.3"
            assert "summary" in data
            assert data["summary"]["pass_percentage"] > 0
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_export_naac_report():
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            response = await ac.get("/api/v1/reports/naac/export?department=CSE")
            assert response.status_code == 200
            assert "text/csv" in response.headers["content-type"]
            assert "Criterion,Title" in response.text
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_custom_report():
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            response = await ac.post(
                "/api/v1/reports/custom",
                json={
                    "reportType": "ATTENDANCE_SUMMARY",
                    "department": "CSE",
                    "year": 3,
                    "section": "A",
                },
            )
            assert response.status_code == 201
            data = response.json()
            assert data["status"] == "success"
            assert "report_id" in data
    finally:
        app.dependency_overrides.clear()
