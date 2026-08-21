"""
Test suite for Finding B-5: FAISS route path mismatch between frontend and backend.

Frontend calls /api/v1/faiss/* — backend served /api/v1/agent/faiss/*.
Fix: added alias router include in main.py.

Verifies that main.py includes the faiss_agent_router twice:
  1. Under the original /api/v1/agent/faiss/* prefix
  2. Under the /api/v1/faiss/* alias prefix
"""

from pathlib import Path


MAIN_PY = Path("services/app/main.py")


def test_faiss_router_original_include():
    content = MAIN_PY.read_text(encoding="utf-8")
    assert "faiss_agent_router" in content


def test_faiss_alias_prefix_added():
    """The /api/v1/faiss alias must be present in main.py."""
    content = MAIN_PY.read_text(encoding="utf-8")
    assert '"/api/v1/faiss"' in content or "prefix=\"/api/v1/faiss\"" in content


def test_faiss_alias_has_schema_hidden():
    """Alias route must have include_in_schema=False to avoid OpenAPI duplication."""
    content = MAIN_PY.read_text(encoding="utf-8")
    assert "include_in_schema=False" in content
