from pathlib import Path


def test_eap_init_sql_no_changeme():
    sql_file = Path("smartclass_enrollment_augmentation/docker/init-db/01-init-db.sql")
    assert sql_file.exists()
    content = sql_file.read_text(encoding="utf-8")
    assert "'changeme'" not in content
    assert "eap_secure_pass_2026" in content
