"""
Test suite for Finding B-6: Worker container healthcheck structural fix.

Verifies the Dockerfile.prod HEALTHCHECK correctly branches:
  - API mode  → probes http://127.0.0.1:8000/health
  - Worker mode → probes Redis TCP socket (not HTTP)
"""

from pathlib import Path


DOCKERFILE = Path("services/Dockerfile.prod")


def test_dockerfile_exists():
    assert DOCKERFILE.exists()


def test_healthcheck_present():
    content = DOCKERFILE.read_text(encoding="utf-8")
    assert "HEALTHCHECK" in content


def test_worker_mode_branches_to_redis_socket():
    """Worker-mode branch should use socket connection not HTTP."""
    content = DOCKERFILE.read_text(encoding="utf-8")
    assert "WORKER_MODE" in content
    assert "create_connection" in content or "redis" in content.lower()


def test_api_mode_uses_http():
    """API-mode branch should still probe HTTP /health endpoint."""
    content = DOCKERFILE.read_text(encoding="utf-8")
    assert "http://127.0.0.1:8000/health" in content


def test_no_unconditional_exit_0():
    """Worker mode must not blindly exit 0 — it must actually check something."""
    content = DOCKERFILE.read_text(encoding="utf-8")
    # The old bad pattern: `sys.exit(0) if is_worker` with no actual check
    assert "sys.exit(0) if is_worker" not in content
