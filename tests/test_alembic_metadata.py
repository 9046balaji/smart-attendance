import importlib
from sqlalchemy import MetaData


def test_db_metadata_import():
    mod = importlib.import_module("app.models.db_metadata")
    assert hasattr(mod, "metadata")
    assert isinstance(mod.metadata, MetaData)
