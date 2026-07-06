import os
import json
import sys
import tempfile
from unittest.mock import MagicMock, patch
import pytest

from migrate_student_map import main

@patch("migrate_student_map.parse_args")
def test_migrate_student_map_dry_run(mock_parse_args, tmp_path, capsys):
    """Verify dry-run mode validates input without modifying the file."""
    # Create dummy map with integer-based string keys as legacy format expects
    map_data = {
        "0": {
            "student_id": "STU1",
            "name": "Alice",
            "roll_number": "R1",
            "embedding_idx": 0,
            "variant_count": 10,
            "source_quality_score": 0.9,
            "enrollment_timestamp": "2026-03-26T00:00:00Z"
        }
    }
    
    map_file = tmp_path / "student_map.json"
    with open(map_file, "w", encoding="utf-8") as f:
        json.dump(map_data, f)

    args = MagicMock()
    args.map = str(map_file)
    args.dim = 512
    args.model = "w600k_mbf.onnx"
    args.output = ""
    args.backup = False
    args.dry_run = True
    mock_parse_args.return_value = args

    main()

    # Capture output
    captured = capsys.readouterr()
    assert "[OK] migration preview successful" in captured.out
    
    # Assert original file not changed
    with open(map_file, encoding="utf-8") as f:
        loaded = json.load(f)
        assert "0" in loaded
        assert "students" not in loaded

@patch("migrate_student_map.parse_args")
def test_migrate_student_map_execute(mock_parse_args, tmp_path):
    """Verify standard execution performs migration and handles backups."""
    map_data = {
        "0": {
            "student_id": "STU1",
            "name": "Alice",
            "roll_number": "R1",
            "embedding_idx": 0,
            "variant_count": 10,
            "source_quality_score": 0.9,
            "enrollment_timestamp": "2026-03-26T00:00:00Z"
        }
    }
    
    map_file = tmp_path / "student_map.json"
    with open(map_file, "w", encoding="utf-8") as f:
        json.dump(map_data, f)

    args = MagicMock()
    args.map = str(map_file)
    args.dim = 512
    args.model = "w600k_mbf.onnx"
    args.output = ""
    args.backup = True
    args.dry_run = False
    mock_parse_args.return_value = args

    main()

    # Assert backup file created
    files = os.listdir(tmp_path)
    backup_exists = any(f.endswith(".bak") for f in files)
    assert backup_exists

    # Assert migrated file has correct format
    with open(map_file, encoding="utf-8") as f:
        loaded = json.load(f)
        assert loaded["schema_version"] == 1
        assert len(loaded["students"]) == 1
        assert loaded["students"][0]["id"] == "STU1"
