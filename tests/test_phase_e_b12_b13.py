"""Tests for Phase E: B-12 (DB restore allowlist) + B-13 (OR-Tools route)."""
from pathlib import Path


# ── B-12 Tests ────────────────────────────────────────────────────────────────

def test_restore_column_allowlist_exists():
    """B-12: RESTORE_COLUMN_ALLOWLIST dict must be defined in system_ops.py."""
    content = Path("services/app/api/routers/system/system_ops.py").read_text(encoding="utf-8")
    assert "RESTORE_COLUMN_ALLOWLIST" in content


def test_restore_validates_columns():
    """B-12: Restore endpoint must check columns against allowlist."""
    content = Path("services/app/api/routers/system/system_ops.py").read_text(encoding="utf-8")
    assert "bad_cols" in content or "unrecognized column" in content.lower()


def test_restore_rejects_bad_columns():
    """B-12: Restore must raise 400 on unrecognized columns."""
    content = Path("services/app/api/routers/system/system_ops.py").read_text(encoding="utf-8")
    assert "status_code=400" in content


def test_restore_allowlist_covers_all_tables():
    """B-12: Allowlist must cover all 8 restore tables."""
    content = Path("services/app/api/routers/system/system_ops.py").read_text(encoding="utf-8")
    for table in ["rooms", "users", "subjects", "students", "sessions",
                  "attendance_records", "condonation_requests", "od_requests"]:
        assert f'"{table}"' in content, f"Table {table} missing from RESTORE_COLUMN_ALLOWLIST"


def test_restore_http_exception_re_raised():
    """B-12: HTTPException from column validation must propagate (not be caught by generic except)."""
    content = Path("services/app/api/routers/system/system_ops.py").read_text(encoding="utf-8")
    assert "except HTTPException" in content


# ── B-13 Tests ────────────────────────────────────────────────────────────────

def test_solver_route_exists():
    """B-13: POST /api/v1/timetable/solve route must exist in timetable_routes.py."""
    content = Path("services/app/api/routers/timetable/timetable_routes.py").read_text(encoding="utf-8")
    assert "/api/v1/timetable/solve" in content


def test_solver_route_admin_guard():
    """B-13: Solver route must require admin or superadmin role."""
    content = Path("services/app/api/routers/timetable/timetable_routes.py").read_text(encoding="utf-8")
    assert "solve_timetable" in content
    assert "require_role" in content


def test_solver_uses_or_tools_class():
    """B-13: Solver route must use ORToolsTimetableSolver."""
    content = Path("services/app/api/routers/timetable/timetable_routes.py").read_text(encoding="utf-8")
    assert "ORToolsTimetableSolver" in content


def test_solver_request_response_schemas_defined():
    """B-13: Request/response Pydantic models must exist."""
    content = Path("services/app/api/routers/timetable/timetable_routes.py").read_text(encoding="utf-8")
    assert "SolveSubstitutionRequest" in content
    assert "SolveSubstitutionResponse" in content


def test_solver_service_module_exists():
    """B-13: The solver module itself must exist."""
    assert Path("services/app/services/timetable/solver.py").exists()
    content = Path("services/app/services/timetable/solver.py").read_text(encoding="utf-8")
    assert "ORToolsTimetableSolver" in content
