import importlib
import pytest


def test_migration_0031_module():
    mod = importlib.import_module("services.alembic.versions.0031_sync_student_dept_campus_fks")
    assert mod.revision == "0031_sync_student_dept_campus_fks"
    assert mod.down_revision == "0030_add_role_status_check_constraints"
    assert callable(mod.upgrade)
    assert callable(mod.downgrade)
