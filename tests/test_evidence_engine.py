"""Unit tests for IdentityEvidenceEngine."""

import time
from collections import namedtuple

import pytest

from src.decision.evidence import IdentityEvidenceEngine

# Simple mock for SearchCandidate
SearchCandidate = namedtuple(
    "SearchCandidate",
    ["student_id", "student_name", "cosine_similarity", "confidence", "matched"],
    defaults=["", "", 0.0, 0.0, False],
)


@pytest.fixture
def engine():
    # Base threshold = 0.65, meaning floor is 0.52
    return IdentityEvidenceEngine(base_threshold=0.65, max_evidence_age=1.0, cleanup_interval=0.5)


def test_add_evidence_and_evaluate(engine):
    """Test basic addition of evidence and subsequent evaluation."""
    candidates = [
        SearchCandidate(student_id="STU001", student_name="Alice", cosine_similarity=0.7)
    ]
    # bbox with width=120, height=120 -> quality weight = 1.0
    engine.add_evidence(candidates, track_id=1, bbox=(0, 0, 120, 120))

    accepted = engine.evaluate()
    assert len(accepted) == 1
    student_id, avg_score, count, track_ids = accepted[0]
    assert student_id == "STU001"
    assert avg_score >= 0.65
    assert count == 1
    assert 1 in track_ids


def test_quality_weighting(engine):
    """Test that face size affects the similarity weighting."""
    # Small face -> quality weight = 0.5
    candidates = [
        SearchCandidate(student_id="STU001", student_name="Alice", cosine_similarity=0.8)
    ]
    engine.add_evidence(candidates, track_id=1, bbox=(0, 0, 40, 40))

    # Weighted similarity = 0.8 * 0.5 = 0.4.
    # Count = 1 requires score >= 0.65. Weighted score is 0.4, so it should not be accepted.
    accepted = engine.evaluate()
    assert len(accepted) == 0

    # Let's add multiple small face evidences to test aggregation
    for _ in range(5):
        engine.add_evidence(candidates, track_id=1, bbox=(0, 0, 40, 40))

    # Average score = 0.4.
    # Count = 5 requires threshold = 0.65 - 0.11 = 0.54. Average is 0.4, still rejected.
    accepted = engine.evaluate()
    assert len(accepted) == 0


def test_temporal_expiry(engine):
    """Test that old evidence is correctly expired and cleaned up."""
    candidates = [
        SearchCandidate(student_id="STU001", student_name="Alice", cosine_similarity=0.75)
    ]
    engine.add_evidence(candidates, track_id=1, bbox=(0, 0, 100, 100))

    time.sleep(1.1)  # Sleep past max_evidence_age of 1.0 seconds

    accepted = engine.evaluate()
    assert len(accepted) == 0


def test_adaptive_threshold_levels(engine):
    """Test adaptive thresholds depending on the frame count."""
    cand = SearchCandidate(student_id="STU002", student_name="Bob", cosine_similarity=0.6)

    # 1. Count = 1 (threshold = 0.65). Score 0.6 is below 0.65 -> Rejected.
    engine.add_evidence([cand], track_id=1, bbox=(0, 0, 100, 100))
    assert len(engine.evaluate()) == 0

    # 2. Count = 2 (threshold = 0.65 - 0.07 = 0.58). Score 0.6 is >= 0.58 -> Accepted.
    engine.add_evidence([cand], track_id=1, bbox=(0, 0, 100, 100))
    accepted = engine.evaluate()
    assert len(accepted) == 1
    assert accepted[0][0] == "STU002"

    engine.clear_identity("STU002")

    # 3. Count = 4 (threshold = 0.65 - 0.11 = 0.54). Score 0.55 should be accepted.
    cand_low = SearchCandidate(student_id="STU002", student_name="Bob", cosine_similarity=0.55)
    for _ in range(4):
        engine.add_evidence([cand_low], track_id=1, bbox=(0, 0, 100, 100))
    accepted = engine.evaluate()
    assert len(accepted) == 1

    engine.clear_identity("STU002")

    # 4. Count > 6 with high_sim_frames >= 3 (threshold = floor = 0.52).
    # Let's add 7 items with similarity 0.53. Under standard count > 6 threshold,
    # if high_sim_frames < 3, threshold is 0.54 (rejected since average is 0.53).
    # But if we add 3 high-similarity frames (> 0.4), wait, 0.53 is > 0.4, so all 7 are high-similarity.
    # Therefore, threshold becomes floor (0.52). 0.53 >= 0.52 -> Accepted.
    for _ in range(7):
        engine.add_evidence([cand_low], track_id=1, bbox=(0, 0, 100, 100))
    accepted = engine.evaluate()
    assert len(accepted) == 1


def test_clear_identity(engine):
    """Test that clearing identity purges evidence for that student."""
    candidates = [
        SearchCandidate(student_id="STU001", student_name="Alice", cosine_similarity=0.7)
    ]
    engine.add_evidence(candidates, track_id=1, bbox=(0, 0, 100, 100))
    assert len(engine.evaluate()) == 1

    engine.clear_identity("STU001")
    assert len(engine.evaluate()) == 0


def test_max_pool_size_eviction(engine):
    """Test that pool size is capped at MAX_POOL_SIZE and evicts oldest items."""
    # Temporarily reduce cap for testing
    engine.MAX_POOL_SIZE = 3

    # Add 4 distinct student IDs
    for i in range(4):
        sid = f"STU{i}"
        cand = SearchCandidate(student_id=sid, student_name=f"Student {i}", cosine_similarity=0.7)
        engine.add_evidence([cand], track_id=1, bbox=(0, 0, 100, 100))
        # Add a tiny sleep to guarantee distinct timestamps for LRU sorting
        time.sleep(0.01)

    # We added: STU0 (oldest ts), STU1, STU2, STU3 (newest ts).
    # STU0 should have been evicted.
    assert "STU0" not in engine.pool
    assert "STU1" in engine.pool
    assert "STU2" in engine.pool
    assert "STU3" in engine.pool
