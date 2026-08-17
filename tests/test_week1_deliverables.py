"""
Unit tests for Week 1 Target Deliverables:
- Migration 0016 DDL structure
- Non-blocking EvidenceLogger feature keys
- Async checkpointer context manager
"""

import json
import time
import pytest
from pathlib import Path

from src.decision.evidence_logger import EvidenceLogger
from src.decision.evidence import IdentityEvidenceEngine
from app.ai.core.checkpointer import get_checkpointer


def test_evidence_logger_feature_keys(tmp_path):
    log_file = tmp_path / "test_evidence.jsonl"
    logger = EvidenceLogger(log_path=str(log_file))

    success = logger.log_evidence(
        faiss_top1_sim=0.88,
        top1_top2_margin=0.22,
        track_age_frames=12,
        laplacian_blur_var=145.5,
        pitch_angle=2.1,
        yaw_angle=-3.4,
        hsv_exposure=130.0,
        liveness_score=0.99,
        past_attendance_prob=0.92,
        student_id="STD_101",
        track_id=5,
        verdict="ACCEPTED"
    )
    assert success is True

    # Wait briefly for daemon worker thread to flush log file
    time.sleep(0.2)
    logger.close()

    assert log_file.exists()
    with open(log_file, "r", encoding="utf-8") as f:
        lines = f.readlines()
        assert len(lines) >= 1
        data = json.loads(lines[0])

        # Verify all 9 required core feature keys exist
        assert "faiss_top1_sim" in data and data["faiss_top1_sim"] == 0.88
        assert "top1_top2_margin" in data and data["top1_top2_margin"] == 0.22
        assert "track_age_frames" in data and data["track_age_frames"] == 12
        assert "laplacian_blur_var" in data and data["laplacian_blur_var"] == 145.5
        assert "pitch_angle" in data and data["pitch_angle"] == 2.1
        assert "yaw_angle" in data and data["yaw_angle"] == -3.4
        assert "hsv_exposure" in data and data["hsv_exposure"] == 130.0
        assert "liveness_score" in data and data["liveness_score"] == 0.99
        assert "past_attendance_prob" in data and data["past_attendance_prob"] == 0.92


def test_identity_evidence_engine_with_logger(tmp_path):
    log_file = tmp_path / "engine_evidence.jsonl"
    engine = IdentityEvidenceEngine(logger_path=str(log_file))

    candidates = [{"student_id": "STD_202", "cosine_similarity": 0.85}, {"student_id": "STD_203", "cosine_similarity": 0.55}]
    engine.add_evidence(candidates, track_id=42, bbox=(10, 10, 110, 110))

    time.sleep(0.2)
    engine.evidence_logger.close()

    assert log_file.exists()
    with open(log_file, "r", encoding="utf-8") as f:
        data = json.loads(f.readline())
        assert data["student_id"] == "STD_202"
        assert round(data["faiss_top1_sim"], 2) == 0.85
        assert round(data["top1_top2_margin"], 2) == 0.30



@pytest.mark.asyncio
async def test_get_checkpointer_context_manager():
    async with get_checkpointer() as saver:
        assert saver is not None
