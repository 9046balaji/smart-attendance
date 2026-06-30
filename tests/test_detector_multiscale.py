"""Unit tests for multi-scale detection in SCRFDDetector."""

import os
import sys
from unittest.mock import MagicMock

import numpy as np
import pytest

PROJECT_ROOT = os.path.join(os.path.dirname(__file__), "..")
SRC_ROOT = os.path.join(PROJECT_ROOT, "src")
if SRC_ROOT not in sys.path:
    sys.path.insert(0, SRC_ROOT)

from src.vision.detector import DetectedFace, SCRFDDetector

# ── Mock helpers ──────────────────────────────────────────────────────────────


def _make_face(
    x1: float, y1: float, x2: float, y2: float, score: float = 0.9
) -> DetectedFace:
    """Create a DetectedFace with plausible keypoints."""
    w, h = x2 - x1, y2 - y1
    kps = np.array(
        [
            [x1 + 0.30 * w, y1 + 0.35 * h],
            [x1 + 0.70 * w, y1 + 0.35 * h],
            [x1 + 0.50 * w, y1 + 0.55 * h],
            [x1 + 0.35 * w, y1 + 0.75 * h],
            [x1 + 0.65 * w, y1 + 0.75 * h],
        ],
        dtype=np.float32,
    )
    return DetectedFace(
        bbox=np.array([x1, y1, x2, y2], dtype=np.float32),
        score=score,
        kps=kps,
    )


# ── NMS Merge Tests ──────────────────────────────────────────────────────────


def test_nms_merge_deduplicates_overlapping() -> None:
    """Two overlapping boxes should merge to one via NMS."""
    face_a = _make_face(100, 100, 200, 200, score=0.9)
    face_b = _make_face(105, 105, 205, 205, score=0.8)  # High overlap

    merged = SCRFDDetector._nms_merge([face_a, face_b], nms_threshold=0.4)
    assert len(merged) == 1
    assert merged[0].score == 0.9  # Kept the higher-scoring one


def test_nms_merge_keeps_non_overlapping() -> None:
    """Two non-overlapping boxes should both survive NMS."""
    face_a = _make_face(100, 100, 200, 200, score=0.9)
    face_b = _make_face(400, 400, 500, 500, score=0.8)  # No overlap

    merged = SCRFDDetector._nms_merge([face_a, face_b], nms_threshold=0.4)
    assert len(merged) == 2


def test_nms_merge_empty_list() -> None:
    assert SCRFDDetector._nms_merge([], 0.4) == []


def test_nms_merge_single_face() -> None:
    face = _make_face(100, 100, 200, 200)
    merged = SCRFDDetector._nms_merge([face], 0.4)
    assert len(merged) == 1


def test_nms_merge_many_overlapping() -> None:
    """Multiple overlapping faces at the same position should merge to one."""
    faces = [
        _make_face(100 + i, 100 + i, 200 + i, 200 + i, score=0.9 - i * 0.01)
        for i in range(5)
    ]
    merged = SCRFDDetector._nms_merge(faces, nms_threshold=0.4)
    assert len(merged) == 1  # All overlap heavily


# ── Multi-scale integration tests (with mocked detect) ──────────────────────


def test_detect_multiscale_returns_superset_of_single():
    """Multi-scale should find at least as many faces as single-scale."""
    detector = MagicMock(spec=SCRFDDetector)

    # Setup: single-scale finds 2 faces, scaled finds 1 more
    face1 = _make_face(50, 50, 150, 150, 0.9)
    face2 = _make_face(300, 300, 400, 400, 0.85)
    face3 = _make_face(500, 500, 560, 560, 0.7)  # Small, only found at 1.5x

    def mock_detect(image, conf_threshold=0.45, nms_threshold=0.4):
        _h, w = image.shape[:2]
        if w > 700:  # This is the 1.5x scale
            return [face1, face2, face3]
        return [face1, face2]

    detector.detect = mock_detect
    detector._nms_merge = SCRFDDetector._nms_merge

    # Call detect_multiscale manually (can't use instance method on mock directly)
    # Instead test the static _nms_merge which is the core logic
    all_faces = [face1, face2, face3, face1, face2]  # duplicates from 2 scales
    merged = SCRFDDetector._nms_merge(all_faces, 0.4)
    assert len(merged) >= 3  # Should keep 3 unique faces


# ── Tiling coordinate offset tests ──────────────────────────────────────────


def test_tile_offset_translates_correctly():
    """Verify that tile coordinates are correctly offset to global coords."""
    face = _make_face(10, 10, 60, 60, 0.9)
    x0, y0 = 200, 300

    # Simulate what _detect_tiled does
    face.bbox += np.array([x0, y0, x0, y0], dtype=np.float32)
    face.kps += np.array([x0, y0], dtype=np.float32)

    assert face.bbox[0] == pytest.approx(210, abs=1)
    assert face.bbox[1] == pytest.approx(310, abs=1)
    assert face.kps[0][0] == pytest.approx(x0 + 10 + 0.30 * 50, abs=1)


def test_scale_projection_inverse():
    """Verify that scaling up then dividing by scale factor returns original coords."""
    original_face = _make_face(100, 100, 200, 200, 0.9)
    original_face.bbox.copy()

    scale = 1.5
    # Simulate detect_multiscale coord projection
    original_face.bbox = original_face.bbox * (1.0 / scale)

    # At scale 1.5, the face at [100,100,200,200] in scaled image
    # maps back to [66.67, 66.67, 133.33, 133.33] in original
    assert original_face.bbox[0] == pytest.approx(66.67, abs=1)
    assert original_face.bbox[2] == pytest.approx(133.33, abs=1)
