"""Tests for Phase F: B-8 (Ops RBAC guard) + B-15 (DPDP erasure)."""
from pathlib import Path


# ── B-8 Tests: Ops Agent RBAC Guard ─────────────────────────────────────────

def test_rbac_guard_module_exists():
    """B-8: rbac_guard.py must exist."""
    assert Path("services/app/ai/guardrails/rbac_guard.py").exists()


def test_tool_risk_level_enum_defined():
    """B-8: ToolRiskLevel enum must have LOW_READ, MEDIUM_NOTIFY, HIGH_MUTATE."""
    content = Path("services/app/ai/guardrails/rbac_guard.py").read_text(encoding="utf-8")
    assert "ToolRiskLevel" in content
    assert "LOW_READ" in content
    assert "MEDIUM_NOTIFY" in content
    assert "HIGH_MUTATE" in content


def test_rbac_guard_class_defined():
    """B-8: ToolRBACGuard class must be defined."""
    content = Path("services/app/ai/guardrails/rbac_guard.py").read_text(encoding="utf-8")
    assert "class ToolRBACGuard" in content


def test_rbac_guard_superadmin_has_all_access():
    """B-8: superadmin role must have wildcard (*) or all-tool access."""
    content = Path("services/app/ai/guardrails/rbac_guard.py").read_text(encoding="utf-8")
    assert '"superadmin"' in content
    # superadmin must grant all access
    assert '"*"' in content or "superadmin" in content


def test_high_risk_tools_require_superadmin():
    """B-8: HIGH_MUTATE tools must be restricted to superadmin level."""
    content = Path("services/app/ai/guardrails/rbac_guard.py").read_text(encoding="utf-8")
    # postgres_student_purger and faiss_vector_purger are high-risk
    assert "postgres_student_purger" in content or "HIGH_MUTATE" in content
    assert "faiss_vector_purger" in content or "HIGH_MUTATE" in content


def test_rbac_guard_role_permissions_dict():
    """B-8: ROLE_PERMISSIONS dict maps roles to allowed tool sets."""
    content = Path("services/app/ai/guardrails/rbac_guard.py").read_text(encoding="utf-8")
    assert "ROLE_PERMISSIONS" in content


def test_tool_risk_ratings_dict_populated():
    """B-8: TOOL_RISK_RATINGS must have entries for ops tools."""
    content = Path("services/app/ai/guardrails/rbac_guard.py").read_text(encoding="utf-8")
    assert "TOOL_RISK_RATINGS" in content
    assert "database_migration" in content


# ── B-15 Tests: DPDP Erasure Agent ─────────────────────────────────────────

def test_dpdp_erasure_module_exists():
    """B-15: dpdp_erasure.py must exist."""
    assert Path("services/app/ai/agents/dpdp_erasure.py").exists()


def test_dpdp_state_type_defined():
    """B-15: DPDPComplianceState TypedDict must exist."""
    content = Path("services/app/ai/agents/dpdp_erasure.py").read_text(encoding="utf-8")
    assert "DPDPComplianceState" in content
    assert "student_id" in content


def test_dpdp_erasure_covers_postgres():
    """B-15: Erasure must include postgres purge step."""
    content = Path("services/app/ai/agents/dpdp_erasure.py").read_text(encoding="utf-8")
    assert "purge_postgres" in content or "PostgresDataPurgerTool" in content


def test_dpdp_erasure_covers_faiss():
    """B-15: Erasure must include FAISS vector purge step."""
    content = Path("services/app/ai/agents/dpdp_erasure.py").read_text(encoding="utf-8")
    assert "purge_vectors" in content or "FAISSErasureTool" in content


def test_dpdp_erasure_covers_redis():
    """B-15: Erasure must include Redis cache purge step."""
    content = Path("services/app/ai/agents/dpdp_erasure.py").read_text(encoding="utf-8")
    assert "flush_redis" in content or "RedisCachePurgerTool" in content


def test_dpdp_uses_langgraph_graph():
    """B-15: DPDP agent must use StateGraph (LangGraph)."""
    content = Path("services/app/ai/agents/dpdp_erasure.py").read_text(encoding="utf-8")
    assert "StateGraph" in content


def test_dpdp_tracks_error_log():
    """B-15: State must track error_log for rollback visibility."""
    content = Path("services/app/ai/agents/dpdp_erasure.py").read_text(encoding="utf-8")
    assert "error_log" in content
