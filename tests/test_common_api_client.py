"""
TC-21 to TC-25 — smartclass_common/api_client.py
Covers: health_check success/failure, authenticate sets token,
        get_faiss_bundle error path, submit_attendance_events body.
All HTTP calls mocked via unittest.mock — no network I/O.
"""
import pytest
from unittest.mock import MagicMock, patch

from smartclass_common.api_client import SmartClassAPIClient


def _client(base_url: str = "http://test-server", api_key: str = "testkey") -> SmartClassAPIClient:
    return SmartClassAPIClient(base_url=base_url, api_key=api_key, timeout=5)


# ── TC-21 ─────────────────────────────────────────────────────────────────────

def test_health_check_success_returns_healthy():
    """TC-21: 200 response with JSON body → status == 'healthy'."""
    client = _client()
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"status": "ok"}
    mock_resp.raise_for_status.return_value = None

    with patch.object(client.session, "get", return_value=mock_resp) as mock_get:
        result = client.health_check()

    mock_get.assert_called_once_with("http://test-server/health", timeout=5)
    assert result["status"] == "healthy"
    assert result["data"] == {"status": "ok"}


def test_health_check_connection_error_returns_unhealthy():
    """TC-22: ConnectionError → status == 'unhealthy' with error field."""
    client = _client()
    with patch.object(client.session, "get", side_effect=ConnectionError("refused")):
        result = client.health_check()

    assert result["status"] == "unhealthy"
    assert "error" in result
    assert "refused" in result["error"]


# ── TC-23 ─────────────────────────────────────────────────────────────────────

def test_authenticate_sets_bearer_token_in_session():
    """TC-23: authenticate() with access_token response updates session Authorization header."""
    client = _client(api_key=None)
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"access_token": "jwt-abc123", "token_type": "bearer"}
    mock_resp.raise_for_status.return_value = None

    with patch.object(client.session, "post", return_value=mock_resp):
        result = client.authenticate("admin", "password123")

    assert result["success"] is True
    assert client.api_key == "jwt-abc123"
    assert client.session.headers.get("Authorization") == "Bearer jwt-abc123"


def test_authenticate_failure_returns_error():
    """TC-23b: HTTP error during authenticate → success: False."""
    client = _client()
    mock_resp = MagicMock()
    mock_resp.raise_for_status.side_effect = Exception("401 Unauthorized")

    with patch.object(client.session, "post", return_value=mock_resp):
        result = client.authenticate("admin", "wrong")

    assert result["success"] is False
    assert "error" in result


# ── TC-24 ─────────────────────────────────────────────────────────────────────

def test_get_faiss_bundle_http_error_returns_failure():
    """TC-24: 500 response during get_faiss_bundle → success: False with error."""
    client = _client()
    mock_resp = MagicMock()
    mock_resp.raise_for_status.side_effect = Exception("500 Internal Server Error")

    with patch.object(client.session, "get", return_value=mock_resp):
        result = client.get_faiss_bundle("CSE-A")

    assert result["success"] is False
    assert "error" in result


def test_get_faiss_bundle_success_returns_binary_content():
    """TC-24b: 200 response returns binary data under 'data' key."""
    client = _client()
    mock_resp = MagicMock()
    mock_resp.content = b"fake-binary-index"
    mock_resp.raise_for_status.return_value = None

    with patch.object(client.session, "get", return_value=mock_resp):
        result = client.get_faiss_bundle("CSE-A")

    assert result["success"] is True
    assert result["data"] == b"fake-binary-index"


# ── TC-25 ─────────────────────────────────────────────────────────────────────

def test_submit_attendance_events_passes_events_in_json_body():
    """TC-25: submit_attendance_events sends events list in JSON body."""
    client = _client()
    events = [{"student_id": "S01", "ts": 1234567890}, {"student_id": "S02", "ts": 1234567891}]

    captured_kwargs = {}

    mock_resp = MagicMock()
    mock_resp.json.return_value = {"received": 2}
    mock_resp.raise_for_status.return_value = None

    def fake_post(url, **kwargs):
        captured_kwargs.update(kwargs)
        return mock_resp

    with patch.object(client.session, "post", side_effect=fake_post):
        result = client.submit_attendance_events(events)

    assert result["success"] is True
    assert captured_kwargs.get("json") == {"events": events}


def test_submit_attendance_events_empty_list():
    """TC-25b: Empty events list is sent correctly and returns success."""
    client = _client()
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"received": 0}
    mock_resp.raise_for_status.return_value = None

    with patch.object(client.session, "post", return_value=mock_resp):
        result = client.submit_attendance_events([])

    assert result["success"] is True
