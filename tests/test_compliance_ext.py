import pytest
from httpx import ASGITransport, AsyncClient
from app.core.security import get_current_user
from services.app.main import app


@pytest.mark.asyncio
async def test_compliance_fee_status():
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            response = await ac.get("/api/v1/compliance/fee-status?department=CSE&year=3")
            assert response.status_code == 200
            data = response.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "fee_status" in data[0]
            assert "exam_barred_due_fee" in data[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_compliance_r_grade_ledger():
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            response = await ac.get("/api/v1/compliance/r-grade-ledger?department=CSE&year=3")
            assert response.status_code == 200
            data = response.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "subject_code" in data[0]
            assert "status" in data[0]
    finally:
        app.dependency_overrides.clear()
