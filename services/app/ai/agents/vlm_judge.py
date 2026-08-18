"""
Agent 1: VLM Borderline Verification Judge Agent.

Ingests borderline face recognition crops (0.50 <= P < 0.85), visually compares them against
reference enrollment photos, and commits attendance or triggers Human-In-The-Loop (HITL) pause.
"""

import logging
from typing import Literal, TypedDict

from langgraph.graph import END, StateGraph

logger = logging.getLogger(__name__)


class VLMJudgeState(TypedDict):
    review_id: str
    track_id: int
    crop_path: str
    student_id: str
    enrolled_crops: list[str]
    vlm_match_score: float
    reasoning: str
    verdict: str  # "MATCH", "MISMATCH", "UNCERTAIN"
    auto_committed: bool
    admin_approved: bool | None


async def fetch_queue_crop(state: VLMJudgeState) -> dict:
    logger.info("Node: fetch_queue_crop for review_id=%s track_id=%d", state.get("review_id"), state.get("track_id", 0))
    return {"crop_path": state.get("crop_path") or "logs/review_crops/sample_borderline.jpg"}


async def retrieve_reference_crops(state: VLMJudgeState) -> dict:
    sid = state.get("student_id", "UNKNOWN")
    logger.info("Node: retrieve_reference_crops for student %s", sid)
    return {"enrolled_crops": [f"faiss_bundle/{sid}_ref1.jpg", f"faiss_bundle/{sid}_ref2.jpg"]}


async def invoke_vlm(state: VLMJudgeState) -> dict:
    logger.info("Node: invoke_vlm processing visual comparison...")
    # In production calls Qwen2.5-VL / Florence-2 visual similarity
    vlm_score = 0.88 if "UNKNOWN" not in state.get("student_id", "") else 0.62
    verdict = "MATCH" if vlm_score >= 0.85 else ("UNCERTAIN" if vlm_score >= 0.50 else "MISMATCH")
    return {
        "vlm_match_score": vlm_score,
        "reasoning": f"Facial feature alignment scored {vlm_score:.2f} confidence.",
        "verdict": verdict,
    }


async def auto_commit(state: VLMJudgeState) -> dict:
    logger.info("Node: auto_commit writing attendance record for %s", state.get("student_id"))
    return {"auto_committed": True}


from langgraph.types import interrupt


async def admin_hitl_pause(state: VLMJudgeState) -> dict:
    score = state.get("vlm_match_score", 0.0)
    logger.info("Node: admin_hitl_pause triggering native LangGraph interrupt score=%.2f", score)
    # Pause graph state in PostgreSQL checkpointer waiting for admin approval
    approval = interrupt({
        "action": "VLM_BORDERLINE_APPROVAL",
        "review_id": state.get("review_id"),
        "student_id": state.get("student_id"),
        "score": score,
    })
    logger.info("VLM Judge resumed with approval payload: %s", approval)
    return {"auto_committed": False, "admin_approved": isinstance(approval, dict) and approval.get("approved")}



def route_vlm_verdict(state: VLMJudgeState) -> str:
    if state.get("verdict") == "MATCH" and state.get("vlm_match_score", 0) >= 0.85:
        return "auto_commit"
    return "admin_hitl_pause"


def build_vlm_judge_graph():
    builder = StateGraph(VLMJudgeState)

    builder.add_node("fetch_queue_crop", fetch_queue_crop)
    builder.add_node("retrieve_reference_crops", retrieve_reference_crops)
    builder.add_node("invoke_vlm", invoke_vlm)
    builder.add_node("auto_commit", auto_commit)
    builder.add_node("admin_hitl_pause", admin_hitl_pause)

    builder.set_entry_point("fetch_queue_crop")
    builder.add_edge("fetch_queue_crop", "retrieve_reference_crops")
    builder.add_edge("retrieve_reference_crops", "invoke_vlm")
    builder.add_conditional_edges("invoke_vlm", route_vlm_verdict)
    builder.add_edge("auto_commit", END)
    builder.add_edge("admin_hitl_pause", END)

    return builder.compile()


vlm_judge_graph = build_vlm_judge_graph()
