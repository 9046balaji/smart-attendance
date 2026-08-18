"""
Master Supervisor Orchestrator Agent.

Acts as the central enterprise gateway: parses multi-intent user queries, delegates sub-tasks to specialized
domain sub-agents (Agent 2: OD Verifier, Agent 4: Dispute Resolver, Agent 7: Student RAG), executes peer handoffs,
and synthesizes unified responses. Invokes native LangGraph `interrupt()` for high-risk or low-confidence actions.
"""

import logging
from typing import Dict, List, Literal, TypedDict, Any

from langgraph.graph import END, StateGraph
from langgraph.types import interrupt

from app.ai.guardrails.relevance import PromptInjectionBlocker, RelevanceGuard
from app.ai.guardrails.rbac_guard import ToolRBACGuard, ToolRiskLevel
from app.ai.agents.od_verifier import od_verifier_graph
from app.ai.agents.dispute_resolver import dispute_resolver_graph
from app.ai.agents.student_rag import student_rag_graph

logger = logging.getLogger(__name__)


class SupervisorState(TypedDict):
    session_id: str
    user_id: str
    user_role: str
    raw_prompt: str
    sanitized_prompt: str
    intent_targets: List[str]  # e.g. ["OD_VERIFY", "DISPUTE_RESOLVE", "STUDENT_RAG"]
    od_result: Dict[str, Any] | None
    dispute_result: Dict[str, Any] | None
    rag_result: Dict[str, Any] | None
    final_response: str
    blocked: bool
    block_reason: str | None
    requires_hitl: bool
    hitl_reason: str | None


async def inspect_guardrails(state: SupervisorState) -> dict:
    prompt = state.get("raw_prompt", "")
    logger.info("Supervisor Node: inspect_guardrails for prompt: '%s'", prompt[:40])
    
    # 1. Prompt Injection Blocker
    blocker = PromptInjectionBlocker()
    is_blocked, reason = blocker.check_query(prompt)
    if is_blocked:
        return {"blocked": True, "block_reason": reason, "intent_targets": []}

    # 2. Relevance Guard
    rel_guard = RelevanceGuard()
    is_relevant, score = rel_guard.evaluate_relevance(prompt)
    if not is_relevant:
        return {"blocked": True, "block_reason": "Query out of scope for SmartClass operational domain.", "intent_targets": []}

    return {"blocked": False, "sanitized_prompt": prompt}


async def parse_multi_intent(state: SupervisorState) -> dict:
    if state.get("blocked"):
        return {"intent_targets": []}

    prompt = state.get("sanitized_prompt", "").lower()
    logger.info("Supervisor Node: parse_multi_intent for query: '%s'", prompt[:40])
    
    intents = []
    if "od" in prompt or "duty" in prompt or "certificate" in prompt or "leave" in prompt:
        intents.append("OD_VERIFY")
    if "dispute" in prompt or "absent" in prompt or "frame" in prompt or "claim" in prompt:
        intents.append("DISPUTE_RESOLVE")
    if "attendance" in prompt or "pct" in prompt or "%" in prompt or "eligib" in prompt or not intents:
        intents.append("STUDENT_RAG")

    logger.info("Supervisor parsed intent targets: %s", intents)
    return {"intent_targets": intents}


async def delegate_sub_agents(state: SupervisorState) -> dict:
    intents = state.get("intent_targets", [])
    uid = state.get("user_id", "STD_UNKNOWN")
    role = state.get("user_role", "student")
    
    logger.info("Supervisor Node: delegate_sub_agents executing sub-graphs for intents: %s", intents)
    
    od_res = None
    dispute_res = None
    rag_res = None
    requires_hitl = False
    hitl_reason = None

    # Delegate to Agent 2: OD Verifier Graph
    if "OD_VERIFY" in intents:
        logger.info("Supervisor -> Delegating to Agent 2 (OD Verifier)")
        od_state = {
            "od_request_id": 101,
            "student_id": uid,
            "document_url": "logs/sample_od.pdf",
            "extracted_text": "",
            "extracted_dates": ["2026-07-20"],
            "has_official_seal": False,
            "has_signature": True,
            "calendar_valid": True,
            "od_days_remaining": 5,
            "confidence_score": 0.82,
            "status": "PENDING",
            "rejection_reason": None
        }
        od_res = await od_verifier_graph.ainvoke(od_state)
        if od_res.get("status") == "MANUAL_REVIEW":
            requires_hitl = True
            hitl_reason = "OD Verification returned MANUAL_REVIEW status requiring HOD approval."

    # Delegate to Agent 4: Dispute Resolver Graph
    if "DISPUTE_RESOLVE" in intents:
        logger.info("Supervisor -> Delegating to Agent 4 (Dispute Resolver)")
        dispute_state = {
            "dispute_id": "DISP_501",
            "student_id": uid,
            "session_id": "SESS_901",
            "room_id": "ROOM_101",
            "claimed_timestamp": 1770000000.0,
            "frame_crops": ["logs/crops/frame1.jpg"],
            "similarity_score": 0.0,
            "shap_heatmap_url": None,
            "resolution": "PENDING"
        }
        dispute_res = await dispute_resolver_graph.ainvoke(dispute_state)

    # Delegate to Agent 7: Student RAG Graph
    if "STUDENT_RAG" in intents:
        logger.info("Supervisor -> Delegating to Agent 7 (Student RAG)")
        rag_state = {
            "student_id": uid,
            "user_role": role,
            "raw_query": state.get("sanitized_prompt", ""),
            "sanitized_query": "",
            "retrieved_chunks": [],
            "db_attendance_context": {},
            "generated_answer": "",
            "pii_flagged": False
        }
        rag_res = await student_rag_graph.ainvoke(rag_state)

    return {
        "od_result": od_res,
        "dispute_result": dispute_res,
        "rag_result": rag_res,
        "requires_hitl": requires_hitl,
        "hitl_reason": hitl_reason
    }


async def hitl_interrupt_gate(state: SupervisorState) -> dict:
    if state.get("requires_hitl"):
        reason = state.get("hitl_reason", "High-risk action or low confidence result requires human review.")
        logger.warning("Supervisor HITL Interrupt Gate Triggered! Pausing graph via native interrupt(): %s", reason)
        # Call LangGraph native interrupt function to pause execution state
        user_approval = interrupt({
            "action": "PAUSE_FOR_HUMAN_APPROVAL",
            "reason": reason,
            "session_id": state.get("session_id"),
        })
        logger.info("Supervisor resumed with HITL response: %s", user_approval)

    return {"requires_hitl": False}


async def synthesize_final_response(state: SupervisorState) -> dict:
    if state.get("blocked"):
        return {"final_response": state.get("block_reason", "Query blocked by security guardrails.")}

    parts = []
    if state.get("od_result"):
        od = state["od_result"]
        parts.append(f"**OD Verification Status:** {od.get('status', 'PENDING')} (Confidence: {od.get('confidence_score', 0):.2f})")
    
    if state.get("dispute_result"):
        disp = state["dispute_result"]
        parts.append(f"**Dispute Audit Resolution:** {disp.get('resolution', 'PENDING')} (AdaFace Similarity: {disp.get('similarity_score', 0):.2f})")

    if state.get("rag_result"):
        rag = state["rag_result"]
        parts.append(f"**Academic Information:** {rag.get('generated_answer', '')}")

    resp = "\n\n".join(parts) if parts else "Request processed successfully."
    return {"final_response": resp}


def route_supervisor_flow(state: SupervisorState) -> str:
    if state.get("blocked"):
        return "synthesize_final_response"
    return "parse_multi_intent"


def route_hitl_check(state: SupervisorState) -> str:
    if state.get("requires_hitl"):
        return "hitl_interrupt_gate"
    return "synthesize_final_response"


def build_supervisor_graph():
    builder = StateGraph(SupervisorState)

    builder.add_node("inspect_guardrails", inspect_guardrails)
    builder.add_node("parse_multi_intent", parse_multi_intent)
    builder.add_node("delegate_sub_agents", delegate_sub_agents)
    builder.add_node("hitl_interrupt_gate", hitl_interrupt_gate)
    builder.add_node("synthesize_final_response", synthesize_final_response)

    builder.set_entry_point("inspect_guardrails")
    builder.add_conditional_edges("inspect_guardrails", route_supervisor_flow)
    builder.add_edge("parse_multi_intent", "delegate_sub_agents")
    builder.add_conditional_edges("delegate_sub_agents", route_hitl_check)
    builder.add_edge("hitl_interrupt_gate", "synthesize_final_response")
    builder.add_edge("synthesize_final_response", END)

    return builder.compile()


supervisor_graph = build_supervisor_graph()
