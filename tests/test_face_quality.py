"""Unit tests for face quality scoring module."""

import os
import sys

import numpy as np
import pytest

PROJECT_ROOT = os.path.join(os.path.dirname(__file__), "..")
SRC_ROOT = os.path.join(PROJECT_ROOT, "src")
if SRC_ROOT not in sys.path:
    sys.path.insert(0, SRC_ROOT)

from src.vision.quality import FaceQualityScorer


@pytest.fixture
def scorer() -> FaceQualityScorer:
    return FaceQualityScorer(min_reject=0.25, min_preferred=0.50, min_face_px=24)


def _make_crop(brightness: int = 128, blur_kernel: int = 0) -> np.ndarray:
    """Create a synthetic 112x112 BGR crop with optional blur."""
    # Create a face-like pattern with some texture
    crop = np.full((112, 112, 3), brightness, dtype=np.uint8)
    # Add random texture for Laplacian variance
    rng = np.random.RandomState(42)
    noise = rng.randint(0, 40, (112, 112, 3), dtype=np.uint8)
    crop = np.clip(crop.astype(np.int16) + noise.astype(np.int16), 0, 255).astype(
        np.uint8
    )
    if blur_kernel > 0:
        import cv2

        crop = cv2.GaussianBlur(crop, (blur_kernel, blur_kernel), 0)
    return crop.astype(np.float32)


def _make_bbox(width: int = 100, height: int = 120) -> np.ndarray:
    return np.array([100, 100, 100 + width, 100 + height], dtype=np.float32)


def _make_kps_frontal(bbox: np.ndarray) -> np.ndarray:
    """Generate frontal-looking keypoints inside a bbox."""
    x1, y1, x2, y2 = bbox
    w, h = x2 - x1, y2 - y1
    return np.array(
        [
            [x1 + 0.30 * w, y1 + 0.35 * h],  # left eye
            [x1 + 0.70 * w, y1 + 0.35 * h],  # right eye
            [x1 + 0.50 * w, y1 + 0.55 * h],  # nose
            [x1 + 0.35 * w, y1 + 0.75 * h],  # left mouth
            [x1 + 0.65 * w, y1 + 0.75 * h],  # right mouth
        ],
        dtype=np.float32,
    )


def _make_kps_profile(bbox: np.ndarray) -> np.ndarray:
    """Generate profile/side-looking keypoints (bad pose)."""
    x1, y1, x2, y2 = bbox
    w, h = x2 - x1, y2 - y1
    return np.array(
        [
            [x1 + 0.20 * w, y1 + 0.35 * h],
            [x1 + 0.25 * w, y1 + 0.40 * h],  # eyes very close = side view
            [x1 + 0.15 * w, y1 + 0.55 * h],  # nose off-center
            [x1 + 0.20 * w, y1 + 0.75 * h],
            [x1 + 0.25 * w, y1 + 0.75 * h],
        ],
        dtype=np.float32,
    )


# ── Blur Detection Tests ──────────────────────────────────────────────────────


def test_sharp_crop_has_high_blur_score(scorer: FaceQualityScorer) -> None:
    crop = _make_crop(brightness=128, blur_kernel=0)
    bbox = _make_bbox()
    kps = _make_kps_frontal(bbox)
    result = scorer.score(crop, bbox, kps)
    assert (
        result.blur_score > 0.3
    ), f"Sharp crop should have high blur score, got {result.blur_score}"


def test_blurry_crop_has_low_blur_score(scorer: FaceQualityScorer) -> None:
    crop = _make_crop(brightness=128, blur_kernel=31)
    bbox = _make_bbox()
    kps = _make_kps_frontal(bbox)
    result = scorer.score(crop, bbox, kps)
    assert (
        result.blur_score < 0.3
    ), f"Blurry crop should have low blur score, got {result.blur_score}"


# ── Size Scoring Tests ─────────────────────────────────────────────────────────


def test_large_face_has_high_size_score(scorer: FaceQualityScorer) -> None:
    crop = _make_crop()
    bbox = _make_bbox(width=100, height=120)
    kps = _make_kps_frontal(bbox)
    result = scorer.score(crop, bbox, kps)
    assert (
        result.size_score >= 0.9
    ), f"Large face should have high size score, got {result.size_score}"


def test_tiny_face_rejected(scorer: FaceQualityScorer) -> None:
    crop = _make_crop()
    bbox = _make_bbox(width=16, height=16)
    kps = _make_kps_frontal(bbox)
    result = scorer.score(crop, bbox, kps)
    assert result.rejected, "Tiny face (16px) should be rejected"
    assert "face_too_small" in result.reject_reason


def test_small_face_has_low_size_score(scorer: FaceQualityScorer) -> None:
    crop = _make_crop()
    bbox = _make_bbox(width=30, height=30)
    kps = _make_kps_frontal(bbox)
    result = scorer.score(crop, bbox, kps)
    assert result.size_score < 0.5


# ── Pose Scoring Tests ─────────────────────────────────────────────────────────


def test_frontal_face_has_high_pose_score(scorer: FaceQualityScorer) -> None:
    crop = _make_crop()
    bbox = _make_bbox()
    kps = _make_kps_frontal(bbox)
    result = scorer.score(crop, bbox, kps)
    assert (
        result.pose_score > 0.5
    ), f"Frontal face should have high pose score, got {result.pose_score}"


def test_profile_face_has_low_pose_score(scorer: FaceQualityScorer) -> None:
    crop = _make_crop()
    bbox = _make_bbox()
    kps = _make_kps_profile(bbox)
    result = scorer.score(crop, bbox, kps)
    assert (
        result.pose_score < 0.5
    ), f"Profile face should have low pose score, got {result.pose_score}"


# ── Composite Score Tests ──────────────────────────────────────────────────────


def test_good_crop_has_high_composite(scorer: FaceQualityScorer) -> None:
    crop = _make_crop(brightness=128, blur_kernel=0)
    bbox = _make_bbox(width=100, height=120)
    kps = _make_kps_frontal(bbox)
    result = scorer.score(crop, bbox, kps)
    assert (
        result.quality_score > 0.5
    ), f"Good crop should have high composite, got {result.quality_score}"
    assert not result.rejected


def test_bad_crop_below_reject_threshold() -> None:
    strict_scorer = FaceQualityScorer(
        min_reject=0.60, min_preferred=0.80, min_face_px=24
    )
    crop = _make_crop(brightness=128, blur_kernel=31)  # blurry
    bbox = _make_bbox(width=30, height=30)  # small
    kps = _make_kps_profile(bbox)  # bad pose
    result = strict_scorer.score(crop, bbox, kps)
    assert result.rejected, f"Bad crop should be rejected, score={result.quality_score}"


def test_score_without_bbox_returns_defaults(scorer: FaceQualityScorer) -> None:
    crop = _make_crop()
    result = scorer.score(crop, None, None)
    assert 0.0 <= result.quality_score <= 1.0
    assert result.size_score == 0.5  # default when no bbox
    assert result.pose_score == 0.5  # default when no kps


# ── Lighting Tests ─────────────────────────────────────────────────────────────


def test_normal_lighting_high_score(scorer: FaceQualityScorer) -> None:
    crop = _make_crop(brightness=128)
    bbox = _make_bbox()
    kps = _make_kps_frontal(bbox)
    result = scorer.score(crop, bbox, kps)
    assert result.lighting_score > 0.5


def test_very_dark_low_lighting_score(scorer: FaceQualityScorer) -> None:
    crop = _make_crop(brightness=20)
    bbox = _make_bbox()
    kps = _make_kps_frontal(bbox)
    result = scorer.score(crop, bbox, kps)
    assert result.lighting_score < 0.5
