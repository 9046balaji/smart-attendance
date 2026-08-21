import importlib
import pytest


def test_migration_0029_module():
    mod = importlib.import_module("services.alembic.versions.0029_add_missing_fk_indexes")
    assert mod.revision == "0029_add_missing_fk_indexes"
    assert mod.down_revision == "0028_drop_duplicate_unique_indexes"
    assert callable(mod.upgrade)
    assert callable(mod.downgrade)
