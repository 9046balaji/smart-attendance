"""Contract smoke tests for core API behavior.

These tests intentionally focus on stable contracts that should not drift:
- public health endpoint shape
- protected endpoint unauthorized behavior
- OpenAPI path presence for critical auth/attendance routes
"""

from __future__ import annotations

import os

import pytest
from httpx import ASGITransport, AsyncClient

# Ensure settings import does not fail in local/test environments.
os.environ.setdefault("JWT_SECRET_KEY", "x" * 64)

pytest.importorskip("slowapi")

from services.api.app.main import app

SECURITY_HEADER_KEYS = {
    "x-content-type-options",
    "x-frame-options",
    "x-xss-protection",
    "strict-transport-security",
    "referrer-policy",
    "permissions-policy",
    "content-security-policy",
}


def _assert_security_headers(headers: dict[str, str]) -> None:
    normalized = {k.lower(): v for k, v in headers.items()}
    missing = [name for name in SECURITY_HEADER_KEYS if name not in normalized]
    assert not missing, f"Missing security headers: {missing}"


@pytest.mark.asyncio
async def test_health_endpoint_contract_shape() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload, dict)
    assert payload.get("status") == "ok"
    _assert_security_headers(dict(response.headers))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/devices",
        "/api/v1/sessions",
        "/api/v1/timetable",
        "/api/v1/health",
        "/api/v1/students/stats",
        "/api/v1/attendance/report/export",
    ],
)
async def test_protected_endpoints_require_auth(path: str) -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(path)

    assert response.status_code == 401
    _assert_security_headers(dict(response.headers))


@pytest.mark.asyncio
async def test_auth_token_requires_form_fields() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # OAuth2 password flow requires form fields: username + password
        response = await client.post("/auth/token", data={})

    assert response.status_code == 422
    _assert_security_headers(dict(response.headers))


@pytest.mark.asyncio
async def test_auth_refresh_rejects_invalid_token() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/auth/refresh", json={"refresh_token": "invalid.token.value"}
        )

    assert response.status_code == 401
    _assert_security_headers(dict(response.headers))


@pytest.mark.asyncio
async def test_student_profile_requires_bearer_token() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/student/me")

    assert response.status_code == 401
    _assert_security_headers(dict(response.headers))


@pytest.mark.asyncio
async def test_attendance_event_requires_edge_api_key() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/attendance/event",
            json={
                "device_id": "EDGE-A101",
                "room_id": "A101",
                "student_id": "241FA18001",
                "session_id": "session-123",
                "timestamp": 1742600000.123456,
                "confidence": 0.9,
                "edge_signature": "dummy",
            },
        )

    assert response.status_code == 401
    _assert_security_headers(dict(response.headers))


def test_openapi_contains_critical_paths() -> None:
    schema = app.openapi()
    paths = schema.get("paths", {})

    # Auth core contracts
    assert "/auth/token" in paths
    assert "/auth/refresh" in paths
    assert "/auth/me" in paths

    # Core attendance and operational contracts
    assert "/api/v1/attendance/event" in paths
    assert "/api/v1/sessions" in paths
    assert "/api/v1/timetable" in paths
    assert "/api/v1/student/me" in paths
    assert "/api/v1/students/import" in paths
    assert "/api/v1/students/{student_id}/enroll-face" in paths
    assert "/api/v1/attendance/report/export" in paths


def test_openapi_contains_expected_methods_for_critical_paths() -> None:
    schema = app.openapi()
    paths = schema.get("paths", {})

    assert "get" in paths.get("/api/v1/sessions", {})
    assert "post" in paths.get("/api/v1/sessions", {})
    assert "post" in paths.get("/api/v1/attendance/event", {})
    assert "post" in paths.get("/api/v1/students/import", {})
    assert "post" in paths.get("/api/v1/students/{student_id}/enroll-face", {})
    assert "get" in paths.get("/api/v1/attendance/report/export", {})
