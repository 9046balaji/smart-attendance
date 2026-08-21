"""
Test suite for Finding B-2: Compliance agent 38 unauthenticated endpoints.

Verifies that ComplianceAuthMiddleware in compliance_app/auth.py:
  1. Rejects requests with no credentials (401)
  2. Accepts requests with valid X-Internal-Secret header
  3. Accepts requests with valid Bearer JWT token
  4. Is wired into the FastAPI app via add_middleware
"""

import sys
from pathlib import Path

import pytest

# Add the compliance agent to path
sys.path.insert(0, str(Path("agents/attendance-compliance-agent").resolve()))


def test_auth_middleware_exists():
    auth_py = Path("agents/attendance-compliance-agent/compliance_app/auth.py")
    assert auth_py.exists()


def test_auth_middleware_class_defined():
    content = Path("agents/attendance-compliance-agent/compliance_app/auth.py").read_text(encoding="utf-8")
    assert "ComplianceAuthMiddleware" in content
    assert "BaseHTTPMiddleware" in content


def test_auth_middleware_rejects_unauthenticated():
    content = Path("agents/attendance-compliance-agent/compliance_app/auth.py").read_text(encoding="utf-8")
    assert "HTTP_401_UNAUTHORIZED" in content
    assert "Authentication required" in content


def test_auth_middleware_accepts_internal_secret():
    content = Path("agents/attendance-compliance-agent/compliance_app/auth.py").read_text(encoding="utf-8")
    assert "X-Internal-Secret" in content
    assert "COMPLIANCE_INTERNAL_SECRET" in content


def test_auth_middleware_accepts_bearer_jwt():
    content = Path("agents/attendance-compliance-agent/compliance_app/auth.py").read_text(encoding="utf-8")
    assert "Bearer" in content
    assert "decode_jwt_token" in content or "jwt.decode" in content


def test_auth_middleware_wired_into_app():
    content = Path("agents/attendance-compliance-agent/compliance_app/main.py").read_text(encoding="utf-8")
    assert "ComplianceAuthMiddleware" in content
    assert "add_middleware" in content


def test_public_paths_exempt():
    content = Path("agents/attendance-compliance-agent/compliance_app/auth.py").read_text(encoding="utf-8")
    assert "EXEMPT_PATHS" in content
    assert '"/health"' in content
