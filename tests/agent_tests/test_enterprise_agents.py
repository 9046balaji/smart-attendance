"""
Unit and Integration Tests for Enterprise AI Operational Stack:
- Observability Tracer & Faithfulness Evaluator
- Governance Guardrails (PII Redactor & Tool RBAC Guard)
- Semantic Cache Manager
- MCP Adapter & Registry
- Golden Set Evaluation Harness
"""

import pytest
from app.ai.observability.tracer import AgentExecutionTracer
from app.ai.observability.evaluator import FaithfulnessEvaluator
from app.ai.guardrails.pii_redactor import PIIRedactionMiddleware
from app.ai.guardrails.rbac_guard import ToolRBACGuard
from app.ai.cache.semantic_cache import SemanticCacheManager
from app.ai.mcp.mcp_adapter import MCPToolAdapter, MCPRegistry
from app.ai.evals.golden_set_runner import GoldenSetRunner


def test_agent_execution_tracer():
    tracer = AgentExecutionTracer(session_id="SESS_TEST_01", agent_name="dispute_resolver")
    step = tracer.start_step(
        step_type="TOOL_CALL",
        name="rtsp_frame_buffer_retriever",
        input_payload={"crops_count": 2}
    )
    tracer.complete_step(step, output_payload={"status": "OK"}, tokens=200)
    
    assert len(tracer.steps) == 1
    assert tracer.total_tokens == 200
    
    summary = tracer.get_summary()
    assert summary["agent_name"] == "dispute_resolver"
    assert summary["total_steps"] == 1



def test_faithfulness_evaluator():
    evaluator = FaithfulnessEvaluator()
    ground_truth = ["Student STD_1001 was present in Room 101 at 09:15 AM."]
    agent_answer = "STD_1001 was detected present in Room 101 at 09:15 AM."
    
    res = evaluator.evaluate(query="Was STD_1001 present?", response=agent_answer, retrieved_context=ground_truth)
    assert res["faithfulness_score"] > 0.70
    assert res["hallucination_detected"] is False
    assert res["goal_completed"] is True


def test_pii_redaction_middleware():
    redactor = PIIRedactionMiddleware()
    user_prompt = "Contact student john.doe@university.edu or phone 9876543210 for section A."
    
    masked_prompt, pii_map = redactor.mask(user_prompt)
    assert "john.doe@university.edu" not in masked_prompt
    assert "9876543210" not in masked_prompt
    assert len(pii_map) >= 2
    
    restored = redactor.unmask(masked_prompt, pii_map)
    assert "john.doe@university.edu" in restored
    assert "9876543210" in restored


def test_tool_rbac_guard():
    guard = ToolRBACGuard()
    
    # Superadmin allowed all
    assert guard.check_permission("faiss_erase", "superadmin") is True
    
    # Faculty allowed notification
    assert guard.check_permission("notification_dispatcher", "faculty") is True
    
    # Student blocked from erasing
    with pytest.raises(PermissionError):
        guard.check_permission("faiss_erase", "student")


def test_semantic_cache_manager():
    cache = SemanticCacheManager(similarity_threshold=0.50)
    query = "What is the condonation eligibility criteria?"
    answer = "Students with 65%-74.9% attendance require medical or OD certificate."
    
    cache.set(query, answer)
    
    # Exact match
    cached_res = cache.get("What is the condonation eligibility criteria?")
    assert cached_res is not None
    assert cached_res["response"] == answer
    assert cached_res["similarity"] == 1.0



def test_mcp_adapter_and_registry():
    registry = MCPRegistry()
    registry.register("sample_tool", "Sample description", lambda x: x)
    tools = registry.list_mcp_tools()
    assert len(tools) > 0
    
    sample_tool = tools[0]
    assert "name" in sample_tool
    assert "description" in sample_tool
    assert "inputSchema" in sample_tool


def test_golden_set_runner():
    runner = GoldenSetRunner()
    results = runner.run_evaluations()
    assert results["total_evals"] > 0
    assert results["pass_rate_pct"] == 100.0
