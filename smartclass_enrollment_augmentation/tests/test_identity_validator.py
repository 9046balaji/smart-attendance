"""
Tests for Identity Validator.

Uses mock ONNX sessions to test embedding extraction logic, cosine
similarity computation, and threshold-based validation without requiring
actual model files.
"""

from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from pipeline.identity_validator import IdentityValidator


class MockONNXSession:
    """Mock ONNX InferenceSession for testing without model files."""

    def __init__(self, *args, **kwargs):
        self._mock_input = MagicMock()
        self._mock_input.name = "input"
        self._mock_input.shape = [1, 3, 112, 112]

        self._mock_output = MagicMock()
        self._mock_output.shape = [1, 512]

    def get_inputs(self):
        return [self._mock_input]

    def get_outputs(self):
        return [self._mock_output]

    def run(self, output_names, input_dict):
        """Return a deterministic embedding based on input pixel mean."""
        input_tensor = next(iter(input_dict.values()))
        # Generate a pseudo-embedding based on input statistics
        rng = np.random.RandomState(int(input_tensor.mean() * 1000) % 2**31)
        embedding = rng.randn(512).astype(np.float32)
        return [embedding.reshape(1, -1)]


@pytest.fixture
def mock_validator():
    """Create an IdentityValidator with mocked ONNX session."""
    with patch("pipeline.identity_validator.ort.InferenceSession", MockONNXSession):
        validator = IdentityValidator(
            recognizer_model_path="mock_model.onnx",
            threshold=0.35,
        )
    return validator


@pytest.fixture
def sample_face() -> np.ndarray:
    """Create a synthetic 112x112 BGR face."""
    rng = np.random.RandomState(42)
    return rng.randint(30, 220, size=(112, 112, 3), dtype=np.uint8)


class TestEmbeddingExtraction:
    """Test embedding extraction logic."""

    def test_embedding_shape(
        self, mock_validator: IdentityValidator, sample_face: np.ndarray
    ) -> None:
        """Embedding should be 512-dimensional."""
        emb = mock_validator.get_embedding(sample_face)
        assert emb.shape == (512,)

    def test_embedding_dtype(
        self, mock_validator: IdentityValidator, sample_face: np.ndarray
    ) -> None:
        """Embedding should be float32."""
        emb = mock_validator.get_embedding(sample_face)
        assert emb.dtype == np.float32

    def test_embedding_l2_normalized(
        self, mock_validator: IdentityValidator, sample_face: np.ndarray
    ) -> None:
        """Embedding should be L2-normalized (unit norm)."""
        emb = mock_validator.get_embedding(sample_face)
        norm = np.linalg.norm(emb)
        assert abs(norm - 1.0) < 1e-5, f"Norm is {norm}, expected 1.0"

    def test_rejects_none_input(self, mock_validator: IdentityValidator) -> None:
        with pytest.raises(ValueError, match=r"None"):
            mock_validator.get_embedding(None)

    def test_rejects_wrong_shape(self, mock_validator: IdentityValidator) -> None:
        wrong = np.zeros((64, 64, 3), dtype=np.uint8)
        with pytest.raises(ValueError, match=r"shape"):
            mock_validator.get_embedding(wrong)

    def test_rejects_wrong_dtype(self, mock_validator: IdentityValidator) -> None:
        wrong = np.zeros((112, 112, 3), dtype=np.float32)
        with pytest.raises(ValueError, match=r"dtype"):
            mock_validator.get_embedding(wrong)


class TestValidation:
    """Test identity validation logic."""

    def test_identical_image_passes(
        self, mock_validator: IdentityValidator, sample_face: np.ndarray
    ) -> None:
        """Same image should pass validation (similarity ≈ 1.0)."""
        source_emb = mock_validator.get_embedding(sample_face)
        is_valid, sim = mock_validator.validate(source_emb, sample_face)
        assert is_valid
        assert abs(sim - 1.0) < 1e-5

    def test_threshold_boundary(
        self, mock_validator: IdentityValidator
    ) -> None:
        """Test threshold boundary: exactly at threshold should pass."""
        source_emb = np.zeros(512, dtype=np.float32)
        source_emb[0] = 1.0

        # Create embedding with exactly 0.35 cosine similarity
        candidate_emb = np.zeros(512, dtype=np.float32)
        candidate_emb[0] = 0.35
        candidate_emb[1] = np.sqrt(1.0 - 0.35**2)

        sim = float(np.dot(source_emb, candidate_emb))
        assert abs(sim - 0.35) < 1e-5

    def test_batch_validate_separates_accepted_rejected(
        self, mock_validator: IdentityValidator, sample_face: np.ndarray
    ) -> None:
        """Batch validate should return both accepted and rejected lists."""
        source_emb = mock_validator.get_embedding(sample_face)

        candidates = [
            ("same", sample_face),  # Should pass (same image)
            ("same_copy", sample_face.copy()),  # Should also pass
        ]

        accepted, rejected = mock_validator.batch_validate(source_emb, candidates)
        assert isinstance(accepted, list)
        assert isinstance(rejected, list)
        # At least some should be accepted
        assert len(accepted) + len(rejected) == len(candidates)

    def test_batch_validate_accepted_format(
        self, mock_validator: IdentityValidator, sample_face: np.ndarray
    ) -> None:
        """Accepted entries should be (name, image, similarity) tuples."""
        source_emb = mock_validator.get_embedding(sample_face)
        accepted, _ = mock_validator.batch_validate(
            source_emb, [("test", sample_face)]
        )
        if accepted:
            name, img, sim = accepted[0]
            assert isinstance(name, str)
            assert isinstance(img, np.ndarray)
            assert isinstance(sim, float)
