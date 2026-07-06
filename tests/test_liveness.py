"""
Tests for TemporalLivenessChecker.
Covers: static spoof, rigid spoof, genuine live face, insufficient frames.
"""

import numpy as np
import pytest

from src.vision.liveness import TemporalLivenessChecker, LivenessResult


@pytest.fixture
def checker():
    return TemporalLivenessChecker(min_frames=5, min_motion_variance=1.5, max_rigid_variance=0.5)


def _make_history(centers, areas):
    """Build bbox history from lists of (cx, cy) centres and areas."""
    history = []
    for (cx, cy), area in zip(centers, areas, strict=False):
        w = np.sqrt(area)
        h = w  # square face for simplicity
        history.append({"bbox": np.array([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2])})
    return history


class TestTemporalLivenessChecker:
    """Tests for the TemporalLivenessChecker class."""

    def test_insufficient_frames(self, checker):
        """Fewer than min_frames should return insufficient_frames."""
        history = [{"bbox": np.array([10, 10, 50, 50])}] * 3
        result = checker.verify_liveness(history)
        assert not result.is_live
        assert result.reason == "insufficient_frames"

    def test_static_spoof_perfectly_still(self, checker):
        """Identical bboxes across 5 frames → static_spoof."""
        history = [{"bbox": np.array([100.0, 100.0, 200.0, 200.0])}] * 6
        result = checker.verify_liveness(history)
        assert not result.is_live
        assert result.reason == "static_spoof"

    def test_rigid_spoof_moving_printout(self, checker):
        """
        Printout held by hand: centre moves (passes motion threshold),
        but area stays constant (flat surface → no depth change).
        """
        centres = [(100 + i * 2, 100 + i * 1.5) for i in range(6)]
        # Constant area = 10000 px² (rigid)
        areas = [10000.0] * 6
        history = _make_history(centres, areas)
        result = checker.verify_liveness(history)
        assert not result.is_live
        assert result.reason == "rigid_spoof"

    def test_live_face_natural_motion(self, checker):
        """
        Real face: centre moves AND area varies (head tilts toward/away
        from camera produce natural scale changes).
        """
        np.random.seed(42)
        centres = [(100 + i * 2 + np.random.randn() * 0.5,
                     100 + i * 1.5 + np.random.randn() * 0.5) for i in range(8)]
        # Area changes naturally — e.g. leaning forward/back
        areas = [10000 + np.random.randn() * 200 for _ in range(8)]
        history = _make_history(centres, areas)
        result = checker.verify_liveness(history)
        assert result.is_live
        assert result.reason == "motion_validated"

    def test_missing_bboxes_in_history(self, checker):
        """History entries without bbox key should be skipped gracefully."""
        history = [{"bbox": np.array([100, 100, 200, 200])}] * 3 + [{}] * 4
        result = checker.verify_liveness(history)
        assert not result.is_live
        assert result.reason == "missing_bboxes"

    def test_edge_case_exactly_min_frames(self, checker):
        """Exactly min_frames entries should be processed, not rejected."""
        centres = [(100 + i * 3, 100 + i * 2) for i in range(5)]
        areas = [10000 + i * 100 for i in range(5)]
        history = _make_history(centres, areas)
        result = checker.verify_liveness(history)
        # Should produce a decision (not insufficient_frames)
        assert result.reason != "insufficient_frames"

    def test_confidence_is_bounded(self, checker):
        """Confidence should be in [0.5, 1.0] for live results."""
        centres = [(100 + i * 5, 100 + i * 3) for i in range(8)]
        areas = [10000 + i * 300 for i in range(8)]
        history = _make_history(centres, areas)
        result = checker.verify_liveness(history)
        if result.is_live:
            assert 0.5 <= result.confidence <= 1.0
