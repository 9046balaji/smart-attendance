"""Tests for student-map migration helper."""

from utils.bundle_migration import migrate_student_map_payload


def test_migrate_legacy_dict_to_envelope() -> None:
    raw = {
        "0": {
            "student_id": "S1",
            "name": "Alice",
            "roll_number": "R1",
            "department": "CSE",
            "year": "2",
            "section": "A",
        },
        "1": {
            "student_id": "S2",
            "name": "Bob",
            "roll_number": "R2",
            "branch": "ECE",
            "year": 3,
            "section": "B",
        },
    }

    payload = migrate_student_map_payload(
        raw, embedding_dim=512, model_name="w600k_mbf.onnx"
    )

    assert payload["schema_version"] == 1
    assert payload["embedding_dim"] == 512
    assert isinstance(payload["students"], list)
    assert payload["students"][0]["id"] == "S1"
    assert payload["students"][0]["branch"] == "CSE"
    assert payload["students"][0]["year"] == 2


def test_migrate_list_to_envelope() -> None:
    raw = [
        {
            "id": "S1",
            "name": "Alice",
            "roll_number": "R1",
            "branch": "CSE",
            "year": 2,
            "section": "A",
        },
    ]

    payload = migrate_student_map_payload(
        raw, embedding_dim=512, model_name="w600k_mbf.onnx"
    )

    assert payload["schema_version"] == 1
    assert payload["students"][0]["id"] == "S1"


def test_reject_bad_input_type() -> None:
    try:
        migrate_student_map_payload("bad", embedding_dim=512)
        raise AssertionError("expected ValueError")
    except ValueError:
        assert True
