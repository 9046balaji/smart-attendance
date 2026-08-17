"""
Integration, Unit, and End-to-End (E2E) Tests for the LangGraph Multi-Agent Ecosystem.
"""

import pytest
import asyncio
from fastapi.testclient import TestClient

from app.ai.agents import (
    vlm_judge_graph,
    od_verifier_graph,
    substitute_dispatcher_graph,
    dispute_resolver_graph,
    dpdp_erasure_graph,
    edge_daemon_graph,
    student_rag_graph,
)
from app.ai.tools.od_tools import PDFDocumentOCRTool, AcademicCalendarTool
from app.ai.tools.dispatch_tools import ORToolsSolverTool, NotificationDispatcherTool
from app.ai.tools.dispute_tools import RTSPFrameBufferRetrieverTool, SHAPAttributionVisualizerTool
from app.ai.tools.dpdp_tools import PostgresDataPurgerTool, FAISSErasureTool, RedisCachePurgerTool
from app.ai.tools.rag_tools import PIIGuardrailSanitizerTool, StudentAttendanceContextTool
from src.core.edge_tools import SQLiteQueueRepairTool, RTSPStreamHealthCheckTool


# ═══════════════════════════════════════════════════════════════════════════════
# 1. TOOL UNIT TESTS
# ═══════════════════════════════════════════════════════════════════════════════

def test_pdf_document_ocr_tool():
    tool = PDFDocumentOCRTool()
    res = tool.forward("http://example.com/certificate.pdf")
    assert "extracted_text" in res
    assert res["has_official_seal"] is True
    assert res["confidence_score"] > 0.5


def test_academic_calendar_tool():
    tool = AcademicCalendarTool()
    res = tool.forward(["2026-07-21", "2026-07-25"])  # 2026-07-25 is Saturday
    assert res["all_dates_valid"] is False
    assert len(res["invalid_dates"]) == 1


def test_or_tools_solver_tool():
    tool = ORToolsSolverTool()
    res = tool.forward("SESS_100", "FAC_ABSENT")
    assert res["status"] == "OPTIMAL"
    assert res["selected_substitute_id"] is not None


def test_notification_dispatcher_tool():
    tool = NotificationDispatcherTool()
    res = tool.forward("FAC_101", "Assigned as substitute for CS301", channel="email")
    assert res["status"] == "DELIVERED"


def test_rtsp_frame_buffer_retriever_tool():
    tool = RTSPFrameBufferRetrieverTool()
    res = tool.forward("ROOM_101")
    assert len(res["frame_crops"]) > 0


def test_shap_attribution_visualizer_tool():
    tool = SHAPAttributionVisualizerTool()
    res = tool.forward("crop1.jpg", "ref1.jpg")
    assert "attribution_heatmap_url" in res


def test_postgres_data_purger_tool():
    tool = PostgresDataPurgerTool()
    res = tool.forward("STU_101")
    assert res["status"] == "PURGED"


def test_redis_cache_purger_tool():
    tool = RedisCachePurgerTool()
    res = tool.forward("STU_101")
    assert res["status"] == "FLUSHED"


def test_sqlite_queue_repair_tool():
    tool = SQLiteQueueRepairTool()
    res = tool.forward("non_existent.db")
    assert res["status"] == "OK"


def test_rtsp_stream_health_check_tool():
    tool = RTSPStreamHealthCheckTool()
    res = tool.forward(["rtsp://127.0.0.1/live"])
    assert res["all_healthy"] is True


def test_pii_guardrail_sanitizer_tool():
    tool = PIIGuardrailSanitizerTool()
    res = tool.forward("My phone number is 9876543210", "STU_101")
    assert "[REDACTED_PHONE]" in res["sanitized_query"]
    assert res["is_safe"] is True


def test_student_attendance_context_tool():
    tool = StudentAttendanceContextTool()
    res = tool.forward("STU_101")
    assert res["overall_attendance_pct"] > 0
    assert res["exam_eligibility"] == "ELIGIBLE"


# ═══════════════════════════════════════════════════════════════════════════════
# 2. STATE MACHINE GRAPH INTEGRATION TESTS
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_agent_1_vlm_judge():
    payload = {"review_id": "REV_001", "track_id": 42, "student_id": "STU_2026_01"}
    res = await vlm_judge_graph.ainvoke(payload)
    assert res["verdict"] in ("MATCH", "MISMATCH", "UNCERTAIN")
    assert "vlm_match_score" in res


@pytest.mark.asyncio
async def test_agent_2_od_verifier():
    payload = {"od_request_id": 101, "student_id": "STU_2026_01", "document_url": "http://example.com/od.pdf"}
    res = await od_verifier_graph.ainvoke(payload)
    assert res["status"] in ("APPROVED", "MANUAL_REVIEW", "REJECTED")
    assert "confidence_score" in res


@pytest.mark.asyncio
async def test_agent_3_substitute_dispatcher():
    payload = {"leave_request_id": 501, "absent_faculty_id": "FAC_99", "department_id": 1}
    res = await substitute_dispatcher_graph.ainvoke(payload)
    assert res["solver_status"] in ("OPTIMAL", "NO_SOLUTION")
    assert "notifications_sent" in res


@pytest.mark.asyncio
async def test_agent_4_dispute_resolver():
    payload = {"dispute_id": "DISP_77", "student_id": "STU_2026_01", "session_id": "SESS_10", "room_id": "R101"}
    res = await dispute_resolver_graph.ainvoke(payload)
    assert res["resolution"] in ("UPDATED_PRESENT", "REJECTED_ABSENT")
    assert "similarity_score" in res


@pytest.mark.asyncio
async def test_agent_5_dpdp_erasure():
    payload = {"erasure_request_id": "ERA_999", "student_id": "STU_2026_01"}
    res = await dpdp_erasure_graph.ainvoke(payload)
    assert res["postgres_purged"] is True
    assert res["vector_purged"] is True


@pytest.mark.asyncio
async def test_agent_6_edge_daemon():
    payload = {"device_id": "EDGE_TEST_01", "camera_urls": ["rtsp://127.0.0.1/live"]}
    res = await edge_daemon_graph.ainvoke(payload)
    assert "actions_taken" in res


@pytest.mark.asyncio
async def test_agent_7_student_rag():
    payload = {"student_id": "STU_2026_01", "user_role": "student", "raw_query": "What is my attendance percentage?"}
    res = await student_rag_graph.ainvoke(payload)
    assert res["pii_flagged"] is False
    assert "overall attendance" in res["generated_answer"].lower()
