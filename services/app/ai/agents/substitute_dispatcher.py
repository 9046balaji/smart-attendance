"""
Agent 3: Smart Substitute Faculty Dispatcher Agent.

Automatically resolves faculty leave requests by solving timetable schedule constraints
using Google OR-Tools and dispatching notifications to designated substitutes.
"""

import logging
from typing import TypedDict

from langgraph.graph import END, StateGraph
from app.ai.tools.dispatch_tools import NotificationDispatcherTool, ORToolsSolverTool

logger = logging.getLogger(__name__)


class SubstituteDispatcherState(TypedDict):
    leave_request_id: int
    absent_faculty_id: str
    department_id: int
    affected_session_ids: list[str]
    candidate_faculty: list[dict]
    selected_substitute_id: str | None
    selected_substitute_name: str | None
    solver_status: str
    notifications_sent: bool


async def query_affected_sessions(state: SubstituteDispatcherState) -> dict:
    logger.info("Node: query_affected_sessions for faculty=%s", state.get("absent_faculty_id"))
    return {
        "affected_session_ids": ["SESS_901", "SESS_902"],
        "candidate_faculty": [
            {"id": "FAC_101", "name": "Dr. Sarah Jenkins", "free_slot": True},
            {"id": "FAC_102", "name": "Prof. Alan Turing", "free_slot": True},
        ],
    }


async def run_or_tools_solver(state: SubstituteDispatcherState) -> dict:
    logger.info("Node: run_or_tools_solver solving timetable constraints...")
    solver_tool = ORToolsSolverTool()
    res = solver_tool.forward(
        session_id=state.get("affected_session_ids", [""])[0],
        absent_faculty_id=state.get("absent_faculty_id", ""),
        available_faculty=state.get("candidate_faculty", []),
    )
    return {
        "solver_status": res["status"],
        "selected_substitute_id": res.get("selected_substitute_id"),
        "selected_substitute_name": res.get("selected_substitute_name"),
    }


async def assign_substitute_db(state: SubstituteDispatcherState) -> dict:
    sub_id = state.get("selected_substitute_id")
    logger.info("Node: assign_substitute_db assigning substitute %s in PostgreSQL", sub_id)
    return {"notifications_sent": False}


async def dispatch_notifications(state: SubstituteDispatcherState) -> dict:
    sub_id = state.get("selected_substitute_id", "")
    logger.info("Node: dispatch_notifications sending alert to %s", sub_id)
    dispatcher = NotificationDispatcherTool()
    dispatcher.forward(recipient_id=sub_id, message="You have been assigned as substitute faculty for today's session.")
    return {"notifications_sent": True}


async def escalate_hod(state: SubstituteDispatcherState) -> dict:
    logger.info("Node: escalate_hod escalating unresolvable leave request %d to HOD", state.get("leave_request_id", 0))
    dispatcher = NotificationDispatcherTool()
    dispatcher.forward(recipient_id="HOD_DEPT_1", message="URGENT: No substitute faculty found for leave request. Manual intervention needed.")
    return {"notifications_sent": True}


def route_solver_outcome(state: SubstituteDispatcherState) -> str:
    if state.get("solver_status") == "OPTIMAL" and state.get("selected_substitute_id"):
        return "assign_substitute_db"
    return "escalate_hod"


def build_substitute_dispatcher_graph():
    builder = StateGraph(SubstituteDispatcherState)

    builder.add_node("query_affected_sessions", query_affected_sessions)
    builder.add_node("run_or_tools_solver", run_or_tools_solver)
    builder.add_node("assign_substitute_db", assign_substitute_db)
    builder.add_node("dispatch_notifications", dispatch_notifications)
    builder.add_node("escalate_hod", escalate_hod)

    builder.set_entry_point("query_affected_sessions")
    builder.add_edge("query_affected_sessions", "run_or_tools_solver")
    builder.add_conditional_edges("run_or_tools_solver", route_solver_outcome)
    builder.add_edge("assign_substitute_db", "dispatch_notifications")
    builder.add_edge("dispatch_notifications", END)
    builder.add_edge("escalate_hod", END)

    return builder.compile()


substitute_dispatcher_graph = build_substitute_dispatcher_graph()
