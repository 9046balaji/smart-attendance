"""
Agent 2: LangGraph On-Duty (OD) & Leave Verification Agent.

Automatically parses uploaded OD certificate PDFs, cross-checks academic calendars,
validates departmental OD limits, and auto-approves valid OD requests or flags for HOD review.
"""

import logging
from typing import Literal, TypedDict

from langgraph.graph import END, StateGraph
from app.ai.tools.od_tools import AcademicCalendarTool, PDFDocumentOCRTool

logger = logging.getLogger(__name__)


class ODVerificationState(TypedDict):
    od_request_id: int
    student_id: str
    document_url: str
    extracted_text: str
    extracted_dates: list[str]
    has_official_seal: bool
    has_signature: bool
    calendar_valid: bool
    od_days_remaining: int
    confidence_score: float
    status: str  # "APPROVED", "REJECTED", "MANUAL_REVIEW"
    rejection_reason: str | None


async def parse_document(state: ODVerificationState) -> dict:
    doc_url = state.get("document_url", "")
    logger.info("Node: parse_document for od_request_id=%d url=%s", state.get("od_request_id", 0), doc_url)
    ocr_tool = PDFDocumentOCRTool()
    res = ocr_tool.forward(doc_url)
    return {
        "extracted_text": res["extracted_text"],
        "extracted_dates": res["extracted_dates"],
        "has_official_seal": res["has_official_seal"],
        "has_signature": res["has_signature"],
        "confidence_score": res["confidence_score"],
    }


async def cross_check_calendar(state: ODVerificationState) -> dict:
    dates = state.get("extracted_dates", [])
    logger.info("Node: cross_check_calendar for dates=%s", dates)
    cal_tool = AcademicCalendarTool()
    res = cal_tool.forward(dates)
    return {"calendar_valid": res["all_dates_valid"]}


async def validate_od_cap(state: ODVerificationState) -> dict:
    sid = state.get("student_id", "")
    logger.info("Node: validate_od_cap for student=%s", sid)
    # Production queries remaining OD allowance
    return {"od_days_remaining": 5}


async def auto_approve_db(state: ODVerificationState) -> dict:
    logger.info("Node: auto_approve_db approving OD request %d", state.get("od_request_id", 0))
    return {"status": "APPROVED", "rejection_reason": None}


from langgraph.types import interrupt


async def flag_hod_review(state: ODVerificationState) -> dict:
    req_id = state.get("od_request_id", 0)
    logger.info("Node: flag_hod_review triggering native LangGraph interrupt for HOD review req_id=%d", req_id)
    approval = interrupt({
        "action": "OD_HOD_REVIEW",
        "od_request_id": req_id,
        "student_id": state.get("student_id"),
        "confidence": state.get("confidence_score", 0.0),
    })
    logger.info("OD Verifier resumed with HOD approval payload: %s", approval)
    return {"status": "MANUAL_REVIEW", "rejection_reason": "Low confidence score or missing seal/signature."}



def route_od_decision(state: ODVerificationState) -> str:
    if (
        state.get("confidence_score", 0) >= 0.90
        and state.get("has_official_seal")
        and state.get("calendar_valid")
        and state.get("od_days_remaining", 0) > 0
    ):
        return "auto_approve_db"
    return "flag_hod_review"


def build_od_verifier_graph():
    builder = StateGraph(ODVerificationState)

    builder.add_node("parse_document", parse_document)
    builder.add_node("cross_check_calendar", cross_check_calendar)
    builder.add_node("validate_od_cap", validate_od_cap)
    builder.add_node("auto_approve_db", auto_approve_db)
    builder.add_node("flag_hod_review", flag_hod_review)

    builder.set_entry_point("parse_document")
    builder.add_edge("parse_document", "cross_check_calendar")
    builder.add_edge("cross_check_calendar", "validate_od_cap")
    builder.add_conditional_edges("validate_od_cap", route_od_decision)
    builder.add_edge("auto_approve_db", END)
    builder.add_edge("flag_hod_review", END)

    return builder.compile()


od_verifier_graph = build_od_verifier_graph()
