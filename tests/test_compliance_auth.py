import sys
import os
import pytest
from httpx import ASGITransport, AsyncClient

# Add compliance agent path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../agents/attendance-compliance-agent")))
from compliance_app.main import app as compliance_app


@pytest.mark.asyncio
async def test_compliance_unauthenticated_access_rejected():
    transport = ASGITransport(app=compliance_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # Requesting protected endpoint without auth header -> 401
        res = await ac.get("/students")
        assert res.status_code == 401
        assert "Authentication required" in res.json()["detail"]


@pytest.mark.asyncio
async def test_compliance_authenticated_internal_secret():
    transport = ASGITransport(app=compliance_app)
    headers = {"X-Internal-Secret": "smartclass_compliance_internal_secret_key", "X-User-Id": "admin-1", "X-User-Role": "admin"}
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # Requesting with internal secret -> 200 (or valid non-401 response)
        res = await ac.get("/students", headers=headers)
        assert res.status_code != 401


@pytest.mark.asyncio
async def test_compliance_exempt_public_endpoints():
    transport = ASGITransport(app=compliance_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # /health is exempt -> 200
        res = await ac.get("/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"
