import importlib
from sqlalchemy import Table


def test_tables_metadata_import():
    mod = importlib.import_module("app.models.tables")
    assert hasattr(mod, "students_table")
    assert hasattr(mod, "users_table")
    assert hasattr(mod, "attendance_records_table")
    assert isinstance(mod.students_table, Table)
    assert isinstance(mod.users_table, Table)
    assert isinstance(mod.attendance_records_table, Table)
