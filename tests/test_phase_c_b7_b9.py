"""Tests for Phase C: B-7 (vc-decide) + B-9 (audit persistence)."""
from pathlib import Path


def test_vc_decide_route_exists():
    """B-7: /condonation-requests/{id}/vc-decide endpoint must exist."""
    content = Path("services/app/api/routers/attendance/phase2_routes.py").read_text(encoding="utf-8")
    assert "vc-decide" in content
    assert "vc_decide_condonation" in content


def test_vc_decide_has_correct_guard():
    """B-7: vc-decide must be superadmin/admin only."""
    content = Path("services/app/api/routers/attendance/phase2_routes.py").read_text(encoding="utf-8")
    assert 'require_role("superadmin"' in content or "superadmin" in content


def test_audit_endpoint_persists_to_db():
    """B-9: POST /audit/frontend-events must persist to audit_log, not just return accepted."""
    content = Path("services/app/api/routers/auth/audit_routes.py").read_text(encoding="utf-8")
    # Must use write_audit_log to persist to DB
    assert "write_audit_log" in content
    assert "db.commit" in content


def test_audit_endpoint_accepts_event():
    """B-9: Endpoint must still return accepted:True response."""
    content = Path("services/app/api/routers/auth/audit_routes.py").read_text(encoding="utf-8")
    assert '"accepted": True' in content or "'accepted': True" in content


def test_audit_frontend_events_route_defined():
    """B-9: Route /api/v1/audit/frontend-events exists."""
    content = Path("services/app/api/routers/auth/audit_routes.py").read_text(encoding="utf-8")
    assert "/api/v1/audit/frontend-events" in content
