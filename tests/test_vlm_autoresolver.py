"""Test suite for Phase 3: VLM Auto-Resolver for Borderline Reviews."""
from app.ai.agents.vlm_judge import VLMAutoResolver


def test_vlm_autoresolver_initialization():
    resolver = VLMAutoResolver(match_threshold=0.85, uncertain_threshold=0.50)
    assert resolver.match_threshold == 0.85
    assert resolver.uncertain_threshold == 0.50


def test_vlm_autoresolver_high_similarity_match():
    resolver = VLMAutoResolver()
    res = resolver.evaluate_borderline_match(
        student_id="221FA18101",
        initial_confidence=0.75,
        feature_distance=0.10,  # 1 - 0.10 = 0.90 -> MATCH
    )
    assert res["verdict"] == "MATCH"
    assert res["vlm_score"] == 0.90
    assert res["can_auto_commit"] is True


def test_vlm_autoresolver_uncertain_match():
    resolver = VLMAutoResolver()
    res = resolver.evaluate_borderline_match(
        student_id="221FA18101",
        initial_confidence=0.55,
        feature_distance=0.35,  # 1 - 0.35 = 0.65 -> UNCERTAIN
    )
    assert res["verdict"] == "UNCERTAIN"
    assert res["vlm_score"] == 0.65
    assert res["can_auto_commit"] is False


def test_vlm_autoresolver_mismatch():
    resolver = VLMAutoResolver()
    res = resolver.evaluate_borderline_match(
        student_id="UNKNOWN",
        initial_confidence=0.30,
        feature_distance=0.75,  # 1 - 0.75 = 0.25 -> MISMATCH
    )
    assert res["verdict"] == "MISMATCH"
    assert res["vlm_score"] == 0.25
    assert res["can_auto_commit"] is False
