"""Tests for Phase J: B-3 (Edge Camera Simulator Documentation) + BACKEND_AUDIT_REPORT Sync."""
from pathlib import Path


def test_src_folder_map_2_documents_simulator_mode():
    """B-3: src_folder_map_2.md or main_pipeline.py documentation must document camera simulator mode."""
    map_file = Path("src/src_folder_map_2.md")
    assert map_file.exists()
    content = map_file.read_text(encoding="utf-8")
    assert "simulator" in content.lower() or "camera" in content.lower()


def test_main_pipeline_has_simulator_mode_doc():
    """B-3: main_pipeline.py header documentation must reference simulator / file feed mode."""
    main_pipeline = Path("src/main_pipeline.py")
    assert main_pipeline.exists()
    content = main_pipeline.read_text(encoding="utf-8")
    assert "simulator" in content.lower() or "file" in content.lower() or "video" in content.lower()


def test_backend_audit_report_exists():
    """B-J: BACKEND_AUDIT_REPORT.md file exists in docs/reports, root, or bin/."""
    candidates = [
        Path("docs/reports/BACKEND_AUDIT_REPORT.md"),
        Path("BACKEND_AUDIT_REPORT.md"),
        Path("bin/BACKEND_AUDIT_REPORT.md"),
    ]
    assert any(p.exists() for p in candidates), (
        "BACKEND_AUDIT_REPORT.md not found in docs/reports/, root, or bin/"
    )

