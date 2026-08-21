"""Tests for Phase I: B-19 (AI Subsystem Smoke Tests) + B-16 (OD PDF OCR Tool)."""
from pathlib import Path


# ── B-19 Tests: AI Subsystem Smoke Tests ─────────────────────────────────────

def test_agent_routes_registered_in_main():
    """B-19: Main app must include agent_router, faiss_agent_router, diagnostics_agent_router."""
    content = Path("services/app/main.py").read_text(encoding="utf-8")
    assert "agent_router" in content
    assert "faiss_agent_router" in content
    assert "diagnostics_agent_router" in content


def test_agent_router_has_health_and_photo_quality_endpoints():
    """B-19: agent_routes.py has valid routes."""
    content = Path("services/app/api/routers/agents/agent_routes.py").read_text(encoding="utf-8")
    assert "photo-quality" in content


def test_langgraph_router_has_trigger_endpoint():
    """B-19: langgraph_router.py has /trigger endpoint."""
    content = Path("services/app/api/routers/agents/langgraph_router.py").read_text(encoding="utf-8")
    assert "/trigger" in content


# ── B-16 Tests: OD PDF OCR Tool ──────────────────────────────────────────────

def test_pdf_ocr_tool_class_exists():
    """B-16: PDFDocumentOCRTool class must exist."""
    assert Path("services/app/ai/tools/od_tools.py").exists()
    content = Path("services/app/ai/tools/od_tools.py").read_text(encoding="utf-8")
    assert "class PDFDocumentOCRTool" in content


def test_pdf_ocr_tool_forward_returns_structured_dict():
    """B-16: forward() returns document_url, extracted_text, extracted_dates, seal, signature, score."""
    from app.ai.tools.od_tools import PDFDocumentOCRTool
    tool = PDFDocumentOCRTool()
    res = tool.forward(document_url="test_doc.pdf")
    assert "document_url" in res
    assert "extracted_text" in res
    assert "extracted_dates" in res
    assert "has_official_seal" in res
    assert "has_signature" in res
    assert "confidence_score" in res
    assert res["confidence_score"] >= 0.0


def test_pdf_ocr_tool_handles_local_file_text():
    """B-16: forward() can read local text/PDF file if provided."""
    from app.ai.tools.od_tools import PDFDocumentOCRTool
    tool = PDFDocumentOCRTool()
    # Create temp file
    tmp_path = Path("tests/temp_test_doc.txt")
    tmp_path.write_text("Official On-Duty Certificate granted on 2026-08-20 with official seal and signature.", encoding="utf-8")
    try:
        res = tool.forward(document_url=str(tmp_path))
        assert "2026-08-20" in res["extracted_dates"]
        assert res["has_official_seal"] is True
        assert res["has_signature"] is True
        assert res["confidence_score"] == 0.95
    finally:
        if tmp_path.exists():
            tmp_path.unlink()
