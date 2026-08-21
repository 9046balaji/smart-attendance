from pathlib import Path


def test_init_sql_user_seeds():
    init_sql = Path("services/postgres/init.sql")
    assert init_sql.exists()
    content = init_sql.read_text(encoding="utf-8")
    assert "'hod_cse'" in content
    assert "'faculty_john'" in content
    assert "'viewer_demo'" in content
