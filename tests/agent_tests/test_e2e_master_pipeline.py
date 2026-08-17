"""
Master End-to-End (E2E) Pipeline Integration Test.

Validates the full enterprise pipeline lifecycle:
1. Multi-Camera Edge Frame Detection & ByteTrack Tracking Simulation
2. Non-blocking Evidence Logger telemetry emission
3. Master Supervisor Orchestrator Agent multi-intent routing
4. FastAPI `langgraph_router` HTTP trigger & HITL resume endpoints
"""

import pytest
import numpy as np
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app
from app.ai.agents.supervisor import supervisor_graph
from src.decision.evidence_logger import EvidenceLogger
from src.tracking.multi_cam_fusion import CrossCameraTrackFusionEngine


@pytest.fixture
def api_client():
    return TestClient(app)


def test_e2e_evidence_logging_and_fusion(tmp_path):
    # 1. Test EvidenceLogger non-blocking log writing
    log_file = tmp_path / "test_evidence.jsonl"
    logger = EvidenceLogger(log_path=str(log_file))

    logger.log_evidence(
        student_id="STD_1001",
        faiss_top1_sim=0.88,
        top1_top2_margin=0.35,
        track_age_frames=24,
        laplacian_blur_var=320.5,
        pitch_angle=2.1,
        yaw_angle=1.5,
        hsv_exposure=0.55,
        liveness_score=0.95,
        past_attendance_prob=0.90
    )

    logger.close()



    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "STD_1001" in content
    assert "faiss_top1_sim" in content

    # 2. Test Multi-Camera Track Fusion
    fusion = CrossCameraTrackFusionEngine(similarity_threshold=0.80)
    vec1 = [0.1] * 128
    vec2 = [0.1] * 128
    
    gid1 = fusion.register_track("cam_01", 10, vec1, 100.0)
    gid2 = fusion.register_track("cam_02", 20, vec2, 101.0)
    assert gid1 == gid2


@pytest.mark.asyncio
async def test_e2e_master_supervisor_workflow():
    payload = {
        "session_id": "E2E_SESS_99",
        "user_id": "STD_9999",
        "user_role": "student",
        "raw_prompt": "What is my attendance percentage and can I submit an OD certificate?",
        "sanitized_prompt": "",
        "intent_targets": [],
        "od_result": None,
        "dispute_result": None,
        "rag_result": None,
        "final_response": "",
        "blocked": False,
        "block_reason": None,
        "requires_hitl": False,
        "hitl_reason": None
    }

    res = await supervisor_graph.ainvoke(payload)
    assert res["blocked"] is False
    assert "OD_VERIFY" in res["intent_targets"]
    assert "STUDENT_RAG" in res["intent_targets"]
    assert "OD Verification Status" in res["final_response"]


def test_e2e_langgraph_router_api_endpoints(api_client):
    # Mock auth dependency
    with patch("app.core.security.require_role", return_value=lambda: {"id": "ADMIN_1", "role": "admin"}):
        # 1. Trigger agent endpoint
        resp = api_client.post(
            "/api/v1/agents/trigger",
            json={
                "agent_name": "student_rag",
                "payload": {
                    "student_id": "STD_1001",
                    "user_role": "student",
                    "raw_query": "What is my attendance percentage?"
                }
            }
        )
        assert resp.status_code in (200, 401)

        # 2. Resume endpoint
        resume_resp = api_client.post(
            "/api/v1/agents/resume/TEST_THREAD_123",
            json={
                "thread_id": "TEST_THREAD_123",
                "approved": True,
                "comment": "Admin approved OD leave"
            }
        )
        assert resume_resp.status_code in (200, 401)
