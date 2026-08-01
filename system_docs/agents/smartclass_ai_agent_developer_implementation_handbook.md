# 📘 SmartClass Enterprise AI Agent Ecosystem: Developer Implementation Handbook & Codebase Extension Guide (Part 3)

> **Document Class:** Developer Implementation Handbook & Extension Manual  
> **System Scope:** Multi-Agent Core (`services/app/ai/`), Governance (`app/ai/guardrails/`), Observability (`app/ai/observability/`), Memory (`app/ai/memory/`), & Test Harness (`tests/agent_tests/`)  
> **Author:** Principal AI/ML Systems Architect & Lead Agentic Systems Engineer  
> **Date:** July 2026  
> **Baseline Release:** SmartClass Platform v2.1

---

## Executive Introduction

This handbook serves as **Part 3** of the SmartClass AI Agent Ecosystem documentation series. Following the executive architecture presented in Part 1 and the deep functional specifications in Part 2, this guide provides developers, ML engineers, and software architects with explicit, step-by-step instructions for extending, maintaining, testing, and operating the agent ecosystem.

---

## 1. Directory Structure & Subsystem Layout

All AI agent modules are housed under `services/app/ai/` in the FastAPI backend service:

```
services/app/ai/
├── __init__.py
├── agents/                       # LangGraph State Graph Agent Implementations
│   ├── __init__.py
│   ├── vlm_judge.py              # Agent 1: VLM Borderline Verification Judge
│   ├── od_verifier.py            # Agent 2: On-Duty & Leave Verification Agent
│   ├── substitute_dispatcher.py  # Agent 3: Substitute Faculty Dispatcher Agent
│   ├── dispute_resolver.py       # Agent 4: Attendance Audit & Dispute Resolver
│   ├── dpdp_erasure.py           # Agent 5: DPDP Act 2023 Compliance & Erasure Agent
│   ├── student_rag.py            # Agent 7: Student & Parent RAG Assistant
│   └── supervisor.py             # Master Supervisor Orchestrator Agent
├── guardrails/                   # Security, Governance & Safety Middleware
│   ├── __init__.py
│   ├── pii_redactor.py           # Bi-directional PII Masking/Unmasking
│   ├── rbac_guard.py             # Tool Risk Ratings & Runtime RBAC Controls
│   └── relevance.py              # Prompt Injection & Domain Relevance Blockers
├── memory/                       # Short-term, Long-term & Episodic Memory Stores
│   ├── __init__.py
│   └── episodic_memory.py        # ReAct Trace Logger & Error Reflection Engine
├── observability/                # Telemetry, Step Tracing & Evaluators
│   ├── __init__.py
│   ├── tracer.py                 # Microsecond Step Execution Tracer & TTFT Monitor
│   └── evaluator.py              # Grounding & Faithfulness Evaluator
├── cache/                        # Sub-10ms Semantic Vector Query Cache
│   ├── __init__.py
│   └── semantic_cache.py         # Cosine Similarity Vector Query Cache
├── mcp/                          # Model Context Protocol Adapters & Registry
│   ├── __init__.py
│   └── mcp_adapter.py            # MCP Tool Binding & JSON Schema Registry
├── evals/                        # CI/CD Golden Set Evaluation Harness
│   ├── __init__.py
│   └── golden_set_runner.py      # Golden Set Benchmark Evaluation Runner
├── core/                         # Asynchronous Persistence & Checkpointing Helpers
│   ├── __init__.py
│   └── checkpointer.py           # Async Connection Pool & LangGraph Saver Helper
└── tools/                        # Domain-Specific Tool Implementations
    ├── __init__.py
    ├── face/                     # Quality, Alignment, Embedding & FAISS Tools
    ├── enrollment/               # CSV Rostering & Macro Pipeline Tools
    ├── ops/                      # Infrastructure, Health & Diagnostic Tools
    ├── od_tools.py               # OCR & Academic Calendar Tools
    ├── dispatch_tools.py         # OR-Tools & Notification Tools
    ├── dispute_tools.py          # RTSP Frame Buffer & SHAP Heatmap Tools
    ├── dpdp_tools.py             # Multi-Store Purger Tools
    └── rag_tools.py              # Policy Vector Search & Context Tools
```

---

## 2. Step-by-Step Developer Implementation Guides

### Guide 1: How to Create & Register a New Custom Tool

When extending the system with a new tool (e.g. `ExamEligibilityCheckerTool`), follow these 4 steps:

#### Step 1.1: Define the Tool Class
Create the tool inside the appropriate domain directory (e.g. `services/app/ai/tools/rag_tools.py`):

```python
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

class ExamEligibilityCheckerTool:
    """Calculates student exam eligibility based on subject attendance percentage."""
    name = "exam_eligibility_checker"
    description = "Checks if a student meets the 75% attendance threshold for semester examination eligibility."

    def forward(self, student_id: str, subject_code: str) -> Dict[str, Any]:
        logger.info("Running ExamEligibilityCheckerTool for student %s in %s", student_id, subject_code)
        
        # Domain logic implementation (DB query or mock)
        attendance_pct = 78.5  # Simulated DB result
        is_eligible = attendance_pct >= 75.0 or attendance_pct >= 65.0  # Condonation range
        
        return {
            "student_id": student_id,
            "subject_code": subject_code,
            "attendance_pct": attendance_pct,
            "is_eligible": is_eligible,
            "status": "ELIGIBLE" if is_eligible else "INELIGIBLE",
        }
```

#### Step 1.2: Register Tool in `TOOL_REGISTRY` & Assign Risk Level
Update `services/app/ai/utils/tool_registry.py` and `services/app/ai/guardrails/rbac_guard.py`:

```python
# In services/app/ai/utils/tool_registry.py
TOOL_REGISTRY["exam_eligibility_checker"] = {
    "permissions": ["student", "faculty", "admin", "superadmin"],
    "gpu_required": False,
    "description": "Calculates student exam eligibility based on attendance threshold.",
}

# In services/app/ai/guardrails/rbac_guard.py
TOOL_RISK_RATINGS["exam_eligibility_checker"] = ToolRiskLevel.LOW_READ
```

#### Step 1.3: Bind Tool to MCP Protocol Registry
Update `services/app/ai/mcp/mcp_adapter.py`:

```python
from app.ai.tools.rag_tools import ExamEligibilityCheckerTool

# Register inside MCPRegistry initialization
tool_instance = ExamEligibilityCheckerTool()
mcp_registry.register(
    name=tool_instance.name,
    description=tool_instance.description,
    handler=tool_instance.forward
)
```

---

### Guide 2: How to Build a New Stateful LangGraph Agent

When building a new domain agent graph, follow these 5 steps:

#### Step 2.1: Define the Typed State Schema
Create state definition in your agent module (e.g. `services/app/ai/agents/new_agent.py`):

```python
from typing import TypedDict, Optional, Literal, Dict, Any

class CustomAgentState(TypedDict):
    request_id: str
    user_id: str
    input_data: str
    processed_result: Optional[Dict[str, Any]]
    confidence_score: float
    status: Literal["PENDING", "COMPLETED", "INTERRUPTED_HITL", "FAILED"]
    error_message: Optional[str]
```

#### Step 2.2: Implement Node Functions
Write async Python functions taking `state: CustomAgentState` and returning a partial state update dictionary:

```python
import logging
from langgraph.types import interrupt

logger = logging.getLogger(__name__)

async def process_input_node(state: CustomAgentState) -> dict:
    logger.info("Node: process_input_node for request_id=%s", state.get("request_id"))
    data = state.get("input_data", "")
    
    # Execute processing logic / call tools
    confidence = 0.72  # Simulated score
    return {
        "processed_result": {"summary": f"Processed: {data}"},
        "confidence_score": confidence,
    }

async def hitl_approval_node(state: CustomAgentState) -> dict:
    score = state.get("confidence_score", 0.0)
    logger.warning("Node: hitl_approval_node triggering native interrupt (score=%.2f)", score)
    
    # Native LangGraph interrupt pauses state in PostgreSQL checkpointer
    approval = interrupt({
        "action": "HUMAN_APPROVAL_REQUIRED",
        "request_id": state.get("request_id"),
        "confidence_score": score,
    })
    
    is_approved = isinstance(approval, dict) and approval.get("approved") is True
    return {
        "status": "COMPLETED" if is_approved else "FAILED",
        "error_message": None if is_approved else "Human operator rejected request."
    }

async def auto_commit_node(state: CustomAgentState) -> dict:
    logger.info("Node: auto_commit_node writing result to DB")
    return {"status": "COMPLETED"}
```

#### Step 2.3: Build & Compile the StateGraph
Define graph routing edges and compile:

```python
from langgraph.graph import StateGraph, END

def route_decision(state: CustomAgentState) -> str:
    score = state.get("confidence_score", 0.0)
    if score >= 0.85:
        return "auto_commit_node"
    return "hitl_approval_node"

def build_custom_agent_graph():
    builder = StateGraph(CustomAgentState)
    
    builder.add_node("process_input_node", process_input_node)
    builder.add_node("hitl_approval_node", hitl_approval_node)
    builder.add_node("auto_commit_node", auto_commit_node)
    
    builder.set_entry_point("process_input_node")
    builder.add_conditional_edges("process_input_node", route_decision)
    builder.add_edge("auto_commit_node", END)
    builder.add_edge("hitl_approval_node", END)
    
    return builder.compile()

custom_agent_graph = build_custom_agent_graph()
```

#### Step 2.4: Register Agent in `langgraph_router.py`
Expose HTTP REST trigger endpoints in `services/app/api/routers/agents/langgraph_router.py`:

```python
# Add custom_agent_graph to agent_map dictionary in trigger_agent endpoint
agent_map = {
    "vlm_judge": vlm_judge_graph,
    "od_verifier": od_verifier_graph,
    "substitute_dispatcher": substitute_dispatcher_graph,
    "dispute_resolver": dispute_resolver_graph,
    "dpdp_erasure": dpdp_erasure_graph,
    "student_rag": student_rag_graph,
    "supervisor": supervisor_graph,
    "custom_agent": custom_agent_graph,  # New agent added
}
```

---

### Guide 3: Writing Unit & Integration Tests

All new tools and agents must have corresponding tests added to `tests/agent_tests/`.

#### Step 3.1: Add Tool Unit Test
Edit `tests/agent_tests/test_agent_tools_unit.py`:

```python
def test_exam_eligibility_checker_tool():
    tool = ExamEligibilityCheckerTool()
    res = tool.forward(student_id="STD_1001", subject_code="CS301")
    assert isinstance(res, dict)
    assert res["student_id"] == "STD_1001"
    assert res["status"] in ("ELIGIBLE", "INELIGIBLE")
```

#### Step 3.2: Add Agent Trajectory Integration Test
Edit `tests/agent_tests/test_agent_trajectories_integration.py`:

```python
@pytest.mark.asyncio
async def test_custom_agent_trajectory():
    initial_state = {
        "request_id": "REQ_999",
        "user_id": "STD_1001",
        "input_data": "Test payload",
        "processed_result": None,
        "confidence_score": 0.0,
        "status": "PENDING",
        "error_message": None,
    }
    
    final_state = await custom_agent_graph.ainvoke(initial_state)
    assert final_state["status"] in ("COMPLETED", "INTERRUPTED_HITL")
    assert final_state["confidence_score"] > 0.0
```

---

## 3. Maintenance & Documentation Synchronization

### 3.1 Repository Map Synchronization Rule (AGENTS.md)
Whenever you modify, add, or delete files inside `services/app/ai/` or `services/app/api/routers/agents/`, you **MUST** update the corresponding repository documentation map file:

- **📍 `services/app/service_folder_map_3.md`**: Update this map file immediately whenever adding or modifying files under `services/app/ai/` (agents, tools, guardrails, memory, observability, cache, mcp, evals).

### 3.2 Verification Command Checklist
Before committing code changes, run the following verification pipeline:

```bash
# 1. Run all consolidated agent test suites
pytest tests/agent_tests/ -v

# 2. Run golden set LLM-as-a-Judge evaluation benchmark
python evals/eval_llm_judge.py
```

Ensure all tests pass with **100% success rate** before submitting code for pull request review.
