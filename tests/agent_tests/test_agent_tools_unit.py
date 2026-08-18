"""
Tier 1: Tool & Utility Unit Test Suite.

Unit tests for core tool classes (`AssessPhotoQualityTool`, `AlignFaceTool`, `ExtractEmbeddingTool`,
`PDFDocumentOCRTool`, `ORToolsSolverTool`). Tests input validation, error handling on invalid file paths/malformed inputs,
and schema compliance using mocks.
"""

import os
import pytest
from unittest.mock import MagicMock, patch

from app.ai.tools.face.tools_face import (
    AssessPhotoQualityTool,
    AlignFaceTool,
    ExtractEmbeddingTool,
    DetectEnrollmentFaceTool,
)
from app.ai.tools.od_tools import PDFDocumentOCRTool
from app.ai.tools.dispatch_tools import ORToolsSolverTool


def test_assess_photo_quality_tool_invalid_path():
    tool = AssessPhotoQualityTool()
    res = tool.forward(photo_path="/invalid/non_existent_file.jpg")
    assert "[FAIL]" in res or "not found" in res.lower()


def test_assess_photo_quality_tool_mocked_image(tmp_path):
    tool = AssessPhotoQualityTool()
    test_img = tmp_path / "valid_face.jpg"
    
    # Create synthetic image file
    from PIL import Image
    img = Image.new("RGB", (200, 200), color="white")
    img.save(test_img)

    with patch("PIL.Image.open") as mock_open:
        mock_open.return_value = img
        res = tool.forward(photo_path=str(test_img))
        assert isinstance(res, str)
        assert "Resolution:" in res or "[FAIL]" in res or "[PASS]" in res


def test_detect_enrollment_face_tool_invalid_path():
    tool = DetectEnrollmentFaceTool()
    res = tool.forward(photo_path="/invalid/path.jpg")
    assert "Photo not found" in res


def test_align_face_tool_schema_and_execution():
    tool = AlignFaceTool()
    assert tool.name == "align_face"
    res = tool.forward(photo_path="/invalid/path.jpg")
    assert "[FAIL]" in res or "not found" in res.lower() or "Photo not found" in res


def test_extract_embedding_tool_schema():
    tool = ExtractEmbeddingTool()
    assert tool.name == "extract_embedding"
    res = tool.forward(aligned_face_path="/invalid/crop.jpg")
    assert "[FAIL]" in res or "not found" in res.lower() or "Photo not found" in res


def test_pdf_document_ocr_tool_valid():
    tool = PDFDocumentOCRTool()
    assert tool.name == "pdf_document_ocr"
    
    res = tool.forward(document_url="http://example.com/od_cert.pdf")
    assert isinstance(res, dict)
    assert "extracted_text" in res
    assert "extracted_dates" in res
    assert "has_official_seal" in res
    assert "has_signature" in res
    assert "confidence_score" in res
    assert res["confidence_score"] >= 0.0


def test_pdf_document_ocr_tool_invalid_url():
    tool = PDFDocumentOCRTool()
    res = tool.forward(document_url="")
    assert isinstance(res, dict)
    assert res["confidence_score"] >= 0.0


def test_or_tools_solver_tool_optimal():
    tool = ORToolsSolverTool()
    assert tool.name == "or_tools_substitute_solver"

    available = [
        {"id": "FAC101", "name": "Dr. Sarah Jenkins", "subject_expertise": ["CS"], "weekly_workload": 8, "free_slot": True},
        {"id": "FAC102", "name": "Prof. Alan Turing", "subject_expertise": ["DS"], "weekly_workload": 14, "free_slot": True},
    ]
    res = tool.forward(
        session_id="SESS_99",
        absent_faculty_id="FAC999",
        available_faculty=available
    )
    assert res["status"] == "OPTIMAL"
    assert res["selected_substitute_id"] == "FAC101"
    assert res["selected_substitute_name"] == "Dr. Sarah Jenkins"


def test_or_tools_solver_tool_no_solution():
    tool = ORToolsSolverTool()
    available = [
        {"id": "FAC999", "name": "Absent Faculty", "free_slot": True},
        {"id": "FAC102", "name": "Busy Faculty", "free_slot": False},
    ]
    res = tool.forward(
        session_id="SESS_99",
        absent_faculty_id="FAC999",
        available_faculty=available
    )
    assert res["status"] == "NO_SOLUTION"
    assert res["selected_substitute_id"] is None
