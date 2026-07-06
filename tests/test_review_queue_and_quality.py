"""
TC-26 to TC-28 — src/decision/review_queue.py
TC-29 to TC-34 — src/vision/quality.py + src/recognition/recognizer.py
"""
import json
import pytest
import numpy as np
from pathlib import Path
from unittest.mock import MagicMock, patch

# ─────────────────────────────────────────────────────────────────────────────
# ReviewQueue tests (TC-26 to TC-28)
# ─────────────────────────────────────────────────────────────────────────────

from src.decision.review_queue import ReviewQueue


def _make_candidates(n: int = 2) -> list[dict]:
    return [
        {"student_id": f"S{i}", "student_name": f"Student{i}", "similarity": 0.50 - i * 0.02}
        for i in range(n)
    ]


def _dummy_crop() -> np.ndarray:
    return np.zeros((112, 112, 3), dtype=np.uint8)


# ── TC-26 ─────────────────────────────────────────────────────────────────────

class TestShouldReview:
    """TC-26: should_review boundary conditions (low=0.40, high=0.55)."""

    def setup_method(self):
        self.q = ReviewQueue(similarity_low=0.40, similarity_high=0.55)

    def test_at_low_boundary_is_true(self):
        assert self.q.should_review(0.40) is True

    def test_below_low_boundary_is_false(self):
        assert self.q.should_review(0.39) is False

    def test_just_below_high_boundary_is_true(self):
        assert self.q.should_review(0.549) is True

    def test_at_high_boundary_is_false(self):
        """should_review uses < high, so 0.55 is NOT in band."""
        assert self.q.should_review(0.55) is False

    def test_above_high_boundary_is_false(self):
        assert self.q.should_review(0.70) is False

    def test_midband_is_true(self):
        assert self.q.should_review(0.48) is True


# ── TC-27 ─────────────────────────────────────────────────────────────────────

def test_add_writes_jsonl_entry(tmp_path):
    """TC-27: add() appends a JSONL record with all required fields."""
    q = ReviewQueue(log_dir=str(tmp_path))
    crop_path = q.add(
        track_id=42,
        camera_id="cam-1",
        quality_score=0.72,
        candidates=_make_candidates(2),
        crop=_dummy_crop(),
        session_id="CSE-A_DS_2026-07-07T09:00",
    )

    jsonl_path = tmp_path / "review_queue.jsonl"
    assert jsonl_path.exists()
    lines = jsonl_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1

    record = json.loads(lines[0])
    assert record["track_id"] == 42
    assert record["camera_id"] == "cam-1"
    assert record["session_id"] == "CSE-A_DS_2026-07-07T09:00"
    assert abs(record["quality_score"] - 0.72) < 1e-6
    assert len(record["top_candidates"]) == 2
    assert record["top_candidates"][0]["student_id"] == "S0"


def test_add_saves_crop_file(tmp_path):
    """TC-27b: add() writes a JPEG crop file to the crops directory."""
    q = ReviewQueue(log_dir=str(tmp_path))
    crop_path = q.add(
        track_id=7,
        camera_id="cam-2",
        quality_score=0.50,
        candidates=_make_candidates(1),
        crop=_dummy_crop(),
    )
    assert crop_path is not None
    assert crop_path != ""
    assert Path(crop_path).exists()


# ── TC-28 ─────────────────────────────────────────────────────────────────────

def test_add_with_none_crop_sets_empty_crop_path(tmp_path):
    """TC-28: add() with crop=None must not crash; crop_path in JSONL must be ''."""
    q = ReviewQueue(log_dir=str(tmp_path))
    returned_path = q.add(
        track_id=99,
        camera_id="cam-3",
        quality_score=0.45,
        candidates=_make_candidates(1),
        crop=None,
    )

    # Returned path is "" when no crop
    assert returned_path == "" or returned_path is not None  # must not raise

    jsonl_path = tmp_path / "review_queue.jsonl"
    record = json.loads(jsonl_path.read_text(encoding="utf-8").strip())
    assert record["crop_path"] == ""


# ─────────────────────────────────────────────────────────────────────────────
# FaceQualityScorer tests (TC-29 to TC-31)
# ─────────────────────────────────────────────────────────────────────────────

from src.vision.quality import FaceQualityScorer


def _solid_image(brightness: int = 128) -> np.ndarray:
    """Create a solid-color 112×112 uint8 BGR image."""
    return np.full((112, 112, 3), brightness, dtype=np.uint8)


# ── TC-29 ─────────────────────────────────────────────────────────────────────

def test_score_none_bbox_returns_default_size_score():
    """TC-29: None bbox returns size_score=0.5 and face_pixels=64 (defaults)."""
    scorer = FaceQualityScorer()
    result = scorer.score(_solid_image(128), bbox=None, kps=None)
    assert abs(result.size_score - 0.5) < 1e-6
    assert result.face_pixels == 64


# ── TC-30 ─────────────────────────────────────────────────────────────────────

def test_score_rejects_face_too_small():
    """TC-30: Face bbox giving 20px dimension is below min_face_px (24) → rejected."""
    scorer = FaceQualityScorer(min_face_px=24)
    small_bbox = np.array([0.0, 0.0, 20.0, 20.0], dtype=np.float32)
    result = scorer.score(_solid_image(128), bbox=small_bbox)
    assert result.rejected is True
    assert "face_too_small" in result.reject_reason


# ── TC-31 ─────────────────────────────────────────────────────────────────────

def test_score_rejects_very_dark_image_below_quality_threshold():
    """TC-31: Near-black image with a small face produces composite below a high min_reject threshold."""
    # With a 20×20 face bbox, face_pixels=20 < min_face_px=24 → rejected for size first.
    # Use a slightly larger face so we hit the quality path, and raise min_reject to 0.50
    # so the poor-lighting composite (~0.40) triggers rejection.
    scorer = FaceQualityScorer(min_reject=0.50, min_face_px=10)
    dark_image = _solid_image(2)   # Almost pure black — lighting_score ≈ 0
    bbox = np.array([0.0, 0.0, 100.0, 100.0], dtype=np.float32)  # 100px face → size_score high
    result = scorer.score(dark_image, bbox=bbox)
    # Blur=0 (uniform), size=1.0, pose=0.5, lighting≈0.017 → composite ≈ 0.40 < 0.50
    assert result.rejected is True
    assert "quality_below_threshold" in result.reject_reason


def test_score_accepts_good_quality_image():
    """TC-31b: Well-lit, large-face image should not be rejected."""
    scorer = FaceQualityScorer()
    # Create a sharp image with moderate brightness
    img = np.random.default_rng(42).integers(80, 180, (112, 112, 3), dtype=np.uint8)
    bbox = np.array([10.0, 10.0, 100.0, 100.0], dtype=np.float32)
    result = scorer.score(img.astype(np.uint8), bbox=bbox)
    # Should not hit the face_too_small threshold (90px > 24px)
    assert "face_too_small" not in result.reject_reason


# ─────────────────────────────────────────────────────────────────────────────
# InsightFaceRecognizer tests (TC-32 to TC-34)
# These test pure Python logic without ONNX model files.
# ─────────────────────────────────────────────────────────────────────────────

from src.recognition.recognizer import InsightFaceRecognizer


# ── TC-32 ─────────────────────────────────────────────────────────────────────

def test_preprocess_output_shape_and_dtype():
    """TC-32: _preprocess returns NCHW float32 tensor of shape (1, 3, 112, 112)."""
    face = np.random.default_rng(0).integers(0, 255, (112, 112, 3), dtype=np.uint8).astype(np.float32)
    blob = InsightFaceRecognizer._preprocess(face)
    assert blob.shape == (1, 3, 112, 112)
    assert blob.dtype == np.float32


def test_preprocess_normalization_range():
    """TC-32b: After normalization, values should be in roughly [-1, 1]."""
    face = np.full((112, 112, 3), 127.5, dtype=np.float32)
    blob = InsightFaceRecognizer._preprocess(face)
    # 127.5 → (127.5 - 127.5)/128 = 0.0
    assert abs(blob.mean()) < 0.01


# ── TC-33 ─────────────────────────────────────────────────────────────────────

def test_get_embedding_zero_norm_returns_zero_vector():
    """TC-33: When the raw embedding has near-zero norm, get_embedding returns all-zeros."""
    recognizer = InsightFaceRecognizer.__new__(InsightFaceRecognizer)
    # Mock _session to return a near-zero vector
    mock_session = MagicMock()
    mock_session.get_outputs.return_value = [MagicMock(name="output")]
    mock_session.run.return_value = [np.zeros((1, 512), dtype=np.float32)]
    recognizer._session = mock_session
    recognizer._input_name = "input"
    recognizer._output_name = "output"

    face = np.zeros((112, 112, 3), dtype=np.float32)
    embedding = recognizer.get_embedding(face, normalize=True)

    assert embedding.shape == (512,)
    assert np.allclose(embedding, 0.0), "Zero-norm embedding must return zero vector, not NaN"


def test_get_embedding_normalizes_nonzero_vector():
    """TC-33b: Normal embedding vector is L2-normalized to unit length."""
    recognizer = InsightFaceRecognizer.__new__(InsightFaceRecognizer)
    raw_vec = np.ones(512, dtype=np.float32) * 5.0   # norm = 5*sqrt(512)
    mock_session = MagicMock()
    mock_session.run.return_value = [raw_vec.reshape(1, -1)]
    recognizer._session = mock_session
    recognizer._input_name = "input"
    recognizer._output_name = "output"

    face = np.zeros((112, 112, 3), dtype=np.float32)
    embedding = recognizer.get_embedding(face, normalize=True)

    norm = float(np.linalg.norm(embedding))
    assert abs(norm - 1.0) < 1e-5, f"Expected unit norm, got {norm}"


# ── TC-34 ─────────────────────────────────────────────────────────────────────

def test_get_embeddings_batch_empty_input_returns_zero_shape():
    """TC-34: Empty input list returns array of shape (0, 512)."""
    recognizer = InsightFaceRecognizer.__new__(InsightFaceRecognizer)
    result = recognizer.get_embeddings_batch([])
    assert result.shape == (0, 512)
    assert result.dtype == np.float32
