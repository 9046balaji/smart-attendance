import importlib
import pytest


def test_migration_0030_module():
    mod = importlib.import_module("services.alembic.versions.0030_add_role_status_check_constraints")
    assert mod.revision == "0030_add_role_status_check_constraints"
    assert mod.down_revision == "0029_add_missing_fk_indexes"
    assert callable(mod.upgrade)
    assert callable(mod.downgrade)
