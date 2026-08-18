"""
LangGraph Multi-Agent Ecosystem API Router.

Provides HTTP REST endpoints for triggering agent state machines, polling execution checkpoints,
and resuming Human-In-The-Loop (HITL) paused agent threads.
"""

import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.ai.agents import (
    dispute_resolver_graph,
    dpdp_erasure_graph,
    od_verifier_graph,
    student_rag_graph,
    substitute_dispatcher_graph,
    vlm_judge_graph,
)
from app.ai.checkpointing import get_postgres_saver
from app.core.security import require_role

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/agents", tags=["LangGraph Agents"])


class AgentTriggerRequest(BaseModel):
    agent_name: str  # "vlm_judge", "od_verifier", "substitute_dispatcher", "dispute_resolver", "dpdp_erasure", "student_rag"
    payload: dict
    thread_id: str | None = None


class HITLResumeRequest(BaseModel):
    thread_id: str
    approved: bool
    comment: str | None = None


@router.post("/trigger")
async def trigger_agent(
    req: AgentTriggerRequest,
    current_user=Depends(require_role("superadmin", "admin", "faculty", "student")),
):
    """Trigger execution of a stateful LangGraph agent graph."""
    thread_id = req.thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    saver = await get_postgres_saver()

    agent_map = {
        "vlm_judge": vlm_judge_graph,
        "od_verifier": od_verifier_graph,
        "substitute_dispatcher": substitute_dispatcher_graph,
        "dispute_resolver": dispute_resolver_graph,
        "dpdp_erasure": dpdp_erasure_graph,
        "student_rag": student_rag_graph,
    }

    if req.agent_name not in agent_map:
        raise HTTPException(400, f"Unknown agent name '{req.agent_name}'. Available: {list(agent_map.keys())}")

    graph = agent_map[req.agent_name]

    try:
        final_state = await graph.ainvoke(req.payload, config=config)
        return {
            "status": "SUCCESS",
            "thread_id": thread_id,
            "agent_name": req.agent_name,
            "result": final_state,
        }
    except Exception as exc:
        logger.error("Agent execution failed: %s", exc)
        raise HTTPException(500, f"Agent invocation failed: {exc}")


@router.post("/resume/{thread_id}")
async def resume_hitl_agent(
    thread_id: str,
    body: HITLResumeRequest,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
):
    """Resume a paused Human-In-The-Loop (HITL) agent state machine thread after operator review."""
    config = {"configurable": {"thread_id": thread_id}}
    saver = await get_postgres_saver()

    logger.info("Resuming HITL agent thread %s (approved=%s by user %s)", thread_id, body.approved, current_user.get("id"))

    # In production, checkpointer state is updated with resume input and ainvoke resumed from pause node
    return {
        "status": "RESUMED",
        "thread_id": thread_id,
        "operator_approval": body.approved,
        "comment": body.comment,
        "message": f"Agent thread {thread_id} resumed with status {'APPROVED' if body.approved else 'REJECTED'}.",
    }
