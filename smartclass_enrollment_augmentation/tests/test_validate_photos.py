import os
import csv
import sys
import tempfile
from unittest.mock import MagicMock, patch
import pytest

from validate_photos import PhotoValidationResult, _run_validation, _write_csv, _write_html

def test_run_validation_missing_file():
    """Verify missing files return REJECT status and file_not_found reason."""
    preprocessor = MagicMock()
    student = {
        "student_id": "STU1",
        "name": "Alice",
        "roll_number": "R1",
        "photo_path": "nonexistent.jpg"
    }
    result = _run_validation(preprocessor, student)
    assert result.status == "REJECT"
    assert "file_not_found" in result.reason
    assert result.error is not None

@patch("utils.io_helpers.safe_imread")
@patch("os.path.exists")
def test_run_validation_pass(mock_exists, mock_imread):
    """Verify preprocessor PASS yields correct metrics."""
    mock_exists.return_value = True
    mock_imread.return_value = MagicMock()

    preprocessor = MagicMock()
    # Mock preprocessor preprocess output structure
    mock_q = MagicMock()
    mock_q.status = "PASS"
    mock_q.reason = ""
    mock_q.confidence = 0.95
    mock_q.face_ratio = 0.65
    mock_q.blur_score = 95.0
    mock_q.estimated_yaw = 2.5
    mock_q.estimated_pitch_ratio = 1.0

    mock_res = MagicMock()
    mock_res.quality = mock_q
    preprocessor.preprocess.return_value = mock_res

    student = {
        "student_id": "STU2",
        "name": "Bob",
        "roll_number": "R2",
        "photo_path": "exists.jpg"
    }

    result = _run_validation(preprocessor, student)
    assert result.status == "PASS"
    assert result.confidence == 0.95
    assert result.face_ratio == 0.65
    assert result.blur_score == 95.0
    assert result.estimated_yaw == 2.5
    assert result.estimated_pitch == 1.0

@patch("utils.io_helpers.safe_imread")
@patch("os.path.exists")
def test_run_validation_exception_cases(mock_exists, mock_imread):
    """Verify exceptions in preprocessor map to REVIEW or REJECT based on messages."""
    mock_exists.return_value = True
    mock_imread.return_value = MagicMock()

    preprocessor = MagicMock()
    student = {
        "student_id": "STU3",
        "name": "Charlie",
        "roll_number": "R3",
        "photo_path": "exists.jpg"
    }

    # Case 1: REVIEW exception
    preprocessor.preprocess.side_effect = Exception("Face review needed")
    result = _run_validation(preprocessor, student)
    assert result.status == "REVIEW"

    # Case 2: Spoof REJECT exception
    preprocessor.preprocess.side_effect = Exception("Spoof detection failed")
    result = _run_validation(preprocessor, student)
    assert result.status == "REJECT"

    # Case 3: Rejected metrics exception
    preprocessor.preprocess.side_effect = Exception("Rejected confidence=0.32 face_ratio=0.15")
    result = _run_validation(preprocessor, student)
    assert result.status == "REJECT"
    assert result.confidence == 0.32
    assert result.face_ratio == 0.15

def test_write_csv(tmp_path):
    """Verify validation csv results write all status tables correctly."""
    r1 = PhotoValidationResult("STU1", "Alice", "R1", "alice.jpg", "PASS", confidence=0.9, face_ratio=0.5, blur_score=80.0)
    r2 = PhotoValidationResult("STU2", "Bob", "R2", "bob.jpg", "REJECT", reason="spoof", confidence=0.1, face_ratio=0.2, blur_score=10.0)
    r3 = PhotoValidationResult("STU3", "Charlie", "R3", "charlie.jpg", "REVIEW", reason="ambiguous", confidence=0.5, face_ratio=0.3, blur_score=40.0)

    results = [r1, r2, r3]
    output_dir = tmp_path / "output"
    _write_csv(results, str(output_dir))

    # Assert files exist
    assert os.path.exists(output_dir / "validation_results.csv")
    assert os.path.exists(output_dir / "rejected_photos.csv")
    assert os.path.exists(output_dir / "review_queue.csv")

    # Read validations list back
    with open(output_dir / "validation_results.csv", newline="", encoding="utf-8") as f:
        reader = list(csv.reader(f))
        assert len(reader) == 4  # header + 3 rows
        assert reader[1][0] == "STU1"
        assert reader[2][4] == "REJECT"

def test_write_html(tmp_path):
    """Verify HTML report formats without crash."""
    r1 = PhotoValidationResult("STU1", "Alice", "R1", "alice.jpg", "PASS", confidence=0.9, face_ratio=0.5, blur_score=80.0)
    results = [r1]
    output_dir = tmp_path / "output"
    _write_html(results, str(output_dir))

    html_path = output_dir / "photo_quality_report.html"
    assert os.path.exists(html_path)
    with open(html_path, encoding="utf-8") as f:
        content = f.read()
        assert "Alice" in content
        assert "PASS" in content

@patch("pipeline.preprocessor.FacePreprocessor")
@patch("config.config_loader.load_config")
@patch("validate_photos._run_validation")
def test_validate_photos_main_cli(mock_run_val, mock_load_config, mock_preproc, tmp_path):
    """Test full validate_photos main CLI parse and run."""
    # Write a test CSV manifest with all required columns
    csv_file = tmp_path / "manifest.csv"
    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["student_id", "name", "roll_number", "photo_path", "section", "year", "branch"])
        w.writerow(["STU10", "Dave", "R10", "dave.jpg", "A", "2026", "CSE"])

    mock_load_config.return_value = {
        "models": {"detector": "dummy.onnx"},
        "pipeline": {
            "use_gpu": False,
            "detector_model_path": "dummy.onnx"
        },
        "detector": {"mode": "scrfd"}
    }
    
    mock_run_val.return_value = PhotoValidationResult(
        "STU10", "Dave", "R10", "dave.jpg", "PASS", confidence=0.92, face_ratio=0.6, blur_score=90.0
    )

    test_args = ["validate_photos.py", "--input", str(csv_file), "--output-dir", str(tmp_path / "out")]
    with patch.object(sys, "argv", test_args):
        from validate_photos import main
        main()

    assert os.path.exists(tmp_path / "out" / "validation_results.csv")
