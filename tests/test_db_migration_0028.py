import importlib
import pytest


def test_migration_0028_module():
    mod = importlib.import_module("services.alembic.versions.0028_drop_duplicate_unique_indexes")
    assert mod.revision == "0028_drop_duplicate_unique_indexes"
    assert mod.down_revision == "0027_hostel_outing_sync"
    assert callable(mod.upgrade)
    assert callable(mod.downgrade)
