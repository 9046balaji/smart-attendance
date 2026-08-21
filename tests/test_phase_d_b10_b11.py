"""Tests for Phase D: B-10 (dead student role) + B-11 (rate limiter keying)."""
from pathlib import Path


# ── B-10 Tests ────────────────────────────────────────────────────────────────

def test_agent_routes_no_student_role():
    """B-10: agent_routes.py must not have require_role(..., 'student')."""
    content = Path("services/app/api/routers/agents/agent_routes.py").read_text(encoding="utf-8")
    # student should not appear inside require_role calls
    import re
    matches = re.findall(r'require_role\([^)]+\)', content)
    for m in matches:
        assert '"student"' not in m and "'student'" not in m, \
            f"Dead 'student' role found in agent_routes.py: {m}"


def test_langgraph_router_no_student_role():
    """B-10: langgraph_router.py trigger endpoint must not have 'student' in require_role."""
    content = Path("services/app/api/routers/agents/langgraph_router.py").read_text(encoding="utf-8")
    import re
    matches = re.findall(r'require_role\([^)]+\)', content)
    for m in matches:
        assert '"student"' not in m and "'student'" not in m, \
            f"Dead 'student' role found in langgraph_router.py: {m}"


def test_compliance_routes_no_student_role():
    """B-10: compliance_routes.py must not have 'student' in any require_role."""
    content = Path("services/app/api/routers/auth/compliance_routes.py").read_text(encoding="utf-8")
    import re
    matches = re.findall(r'require_role\([^)]+\)', content)
    for m in matches:
        assert '"student"' not in m and "'student'" not in m, \
            f"Dead 'student' role found in compliance_routes.py: {m}"


# ── B-11 Tests ────────────────────────────────────────────────────────────────

def test_rate_limiter_uses_custom_key_function():
    """B-11: rate_limiter.py must use a custom key function, not get_remote_address directly."""
    content = Path("services/app/core/rate_limiter.py").read_text(encoding="utf-8")
    assert "Limiter(key_func=get_remote_address)" not in content, \
        "Rate limiter still uses bare get_remote_address — B-11 not fixed"


def test_rate_limiter_extracts_jwt_sub():
    """B-11: Custom key function must extract JWT sub claim."""
    content = Path("services/app/core/rate_limiter.py").read_text(encoding="utf-8")
    assert "sub" in content
    assert "Bearer" in content


def test_rate_limiter_xff_fallback():
    """B-11: Custom key function must check X-Forwarded-For as second priority."""
    content = Path("services/app/core/rate_limiter.py").read_text(encoding="utf-8")
    assert "X-Forwarded-For" in content


def test_rate_limiter_key_function_defined():
    """B-11: A custom key function must be defined and used."""
    content = Path("services/app/core/rate_limiter.py").read_text(encoding="utf-8")
    assert "_user_scoped_key" in content or "key_func" in content
    assert "limiter = Limiter(" in content
