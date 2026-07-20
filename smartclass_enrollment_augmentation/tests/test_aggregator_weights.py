"""
Tests for EmbeddingAggregator weighting behavior.

Covers:
    - Default centroid-sim weighting produces correct output
    - External weights override centroid-sim when valid
    - Invalid external weights fallback to centroid-sim
    - Weight diagnostics present in student stats
    - Single embedding edge case
    - Deterministic behavior with same inputs
"""

# Mock faiss before importing aggregator
import sys
from unittest.mock import MagicMock

import numpy as np
import pytest

# Create a mock faiss module for testing without faiss installed
_mock_faiss = MagicMock()
_mock_faiss.IndexFlatIP = MagicMock


class MockIndex:
    """Mock FAISS IndexFlatIP for testing."""

    def __init__(self, dim=512):
        self.dim = dim
        self.vectors = []
        self.ntotal = 0

    def add(self, vec):
        self.vectors.append(vec.copy())
        self.ntotal += vec.shape[0]


@pytest.fixture
def mock_faiss(monkeypatch):
    """Patch faiss to use mock implementation."""
    mock_module = MagicMock()
    mock_module.IndexFlatIP = MockIndex
    mock_module.write_index = MagicMock()
    monkeypatch.setitem(sys.modules, "faiss", mock_module)

    # Re-import to pick up mock
    from pipeline import embedding_aggregator

    monkeypatch.setattr(embedding_aggregator, "_FAISS_AVAILABLE", True)
    monkeypatch.setattr(embedding_aggregator, "faiss", mock_module)

    return mock_module


@pytest.fixture
def aggregator(mock_faiss):
    """Create an EmbeddingAggregator with mocked faiss."""
    from pipeline.embedding_aggregator import EmbeddingAggregator

    agg = EmbeddingAggregator(embedding_dim=512)
    # Replace with our mock index
    agg.index = MockIndex(512)
    return agg


def _make_embeddings(n: int, dim: int = 512, seed: int = 42) -> list[np.ndarray]:
    """Generate N random L2-normalized embeddings."""
    rng = np.random.RandomState(seed)
    embeddings = []
    for _ in range(n):
        vec = rng.randn(dim).astype(np.float32)
        vec /= np.linalg.norm(vec)
        embeddings.append(vec)
    return embeddings


def _add_student_kwargs(student_id="S001", embeddings=None, **overrides):
    """Helper to create default add_student kwargs."""
    base = {
        "student_id": student_id,
        "name": "Test Student",
        "roll_number": "R001",
        "branch": "CSE",
        "year": 2026,
        "section": "A",
        "dob": "2000-01-01",
        "augmentation_used": True,
        "embeddings": embeddings if embeddings is not None else _make_embeddings(5),
        "source_quality_score": 0.95,
    }
    base.update(overrides)
    return base


class TestDefaultWeighting:
    """Test default centroid-sim weighting behavior."""

    def test_single_embedding(self, aggregator):
        """Single embedding should be added as-is (after L2 norm)."""
        embs = _make_embeddings(1)
        idx = aggregator.add_student(**_add_student_kwargs(embeddings=embs))
        assert idx == 0
        assert aggregator.index.ntotal == 1
        # The stored vector should be L2-normalized
        stored = aggregator.index.vectors[0][0]
        assert abs(np.linalg.norm(stored) - 1.0) < 1e-5

    def test_multiple_embeddings(self, aggregator):
        """Multiple embeddings should produce a single weighted centroid."""
        embs = _make_embeddings(10)
        idx = aggregator.add_student(**_add_student_kwargs(embeddings=embs))
        assert idx == 0
        assert aggregator.index.ntotal == 1

    def test_deterministic(self, aggregator):
        """Same inputs should produce same output."""
        embs = _make_embeddings(5, seed=99)
        aggregator.add_student(
            **_add_student_kwargs(student_id="S001", embeddings=embs.copy())
        )

        # Create a second aggregator
        from pipeline.embedding_aggregator import EmbeddingAggregator

        agg2 = EmbeddingAggregator(embedding_dim=512)
        agg2.index = MockIndex(512)
        agg2.add_student(
            **_add_student_kwargs(student_id="S002", embeddings=embs.copy())
        )

        vec1 = aggregator.index.vectors[0][0]
        vec2 = agg2.index.vectors[0][0]
        np.testing.assert_allclose(vec1, vec2, atol=1e-6)


class TestExternalWeights:
    """Test external weight override behavior."""

    def test_valid_external_weights(self, aggregator):
        """Valid external weights should be used instead of centroid-sim."""
        embs = _make_embeddings(3)
        weights = [1.0, 0.5, 0.2]
        idx = aggregator.add_student(
            **_add_student_kwargs(
                embeddings=embs,
                external_weights=weights,
            )
        )
        assert idx == 0
        stats = aggregator.get_student_stats()
        assert stats[0]["weight_mode"] == "external"

    def test_invalid_length_fallback(self, aggregator):
        """Wrong-length weights should fallback to centroid_sim."""
        embs = _make_embeddings(5)
        weights = [1.0, 0.5]  # Wrong length
        aggregator.add_student(
            **_add_student_kwargs(
                embeddings=embs,
                external_weights=weights,
            )
        )
        stats = aggregator.get_student_stats()
        # BUG-03 fix: fallback from invalid external_weights now uses source_sim
        assert stats[0]["weight_mode"] == "source_sim"

    def test_zero_sum_fallback(self, aggregator):
        """All-zero weights should fallback to centroid_sim."""
        embs = _make_embeddings(3)
        weights = [0.0, 0.0, 0.0]
        aggregator.add_student(
            **_add_student_kwargs(
                embeddings=embs,
                external_weights=weights,
            )
        )
        stats = aggregator.get_student_stats()
        # BUG-03 fix: fallback from zero-sum external_weights now uses source_sim
        assert stats[0]["weight_mode"] == "source_sim"

    def test_negative_weights_fallback(self, aggregator):
        """Negative weights should fallback to centroid_sim."""
        embs = _make_embeddings(3)
        weights = [1.0, -0.5, 0.2]
        aggregator.add_student(
            **_add_student_kwargs(
                embeddings=embs,
                external_weights=weights,
            )
        )
        stats = aggregator.get_student_stats()
        # BUG-03 fix: fallback from negative external_weights now uses source_sim
        assert stats[0]["weight_mode"] == "source_sim"

    def test_none_weights_default(self, aggregator):
        """None external_weights should use centroid_sim."""
        embs = _make_embeddings(5)
        aggregator.add_student(
            **_add_student_kwargs(
                embeddings=embs,
                external_weights=None,
            )
        )
        stats = aggregator.get_student_stats()
        # BUG-03 fix: no external_weights → default is now source_sim
        assert stats[0]["weight_mode"] == "source_sim"


class TestWeightDiagnostics:
    """Test weight diagnostics in student stats."""

    def test_diagnostics_present(self, aggregator):
        """Weight diagnostics should be in student stats."""
        embs = _make_embeddings(5)
        aggregator.add_student(**_add_student_kwargs(embeddings=embs))
        stats = aggregator.get_student_stats()
        diag = stats[0].get("weight_diagnostics", {})
        assert "mean" in diag
        assert "min" in diag
        assert "max" in diag

    def test_diagnostics_values_reasonable(self, aggregator):
        """Weight diagnostics should have reasonable values."""
        embs = _make_embeddings(5)
        aggregator.add_student(**_add_student_kwargs(embeddings=embs))
        stats = aggregator.get_student_stats()
        diag = stats[0]["weight_diagnostics"]
        assert diag["min"] >= 0.0
        assert diag["max"] <= 1.0
        assert diag["min"] <= diag["mean"] <= diag["max"]

    def test_weight_mode_recorded(self, aggregator):
        """Weight mode should be recorded in stats."""
        embs = _make_embeddings(5)
        aggregator.add_student(**_add_student_kwargs(embeddings=embs))
        stats = aggregator.get_student_stats()
        assert stats[0]["weight_mode"] in (
            "centroid_sim",
            "source_sim",  # BUG-03 fix: new default anchor mode
            "external",
            "uniform_fallback",
        )


class TestEdgeCases:
    """Test edge cases in aggregation."""

    def test_empty_embeddings_raises(self, aggregator):
        """Empty embedding list should raise ValueError."""
        with pytest.raises(ValueError, match=r"No valid embeddings"):
            aggregator.add_student(**_add_student_kwargs(embeddings=[]))

    def test_dimension_mismatch_raises(self, aggregator):
        """Wrong dimension embeddings should raise ValueError."""
        bad_embs = [np.zeros(256, dtype=np.float32)]
        with pytest.raises(ValueError, match=r"mismatch"):
            aggregator.add_student(**_add_student_kwargs(embeddings=bad_embs))

    def test_multiple_students(self, aggregator):
        """Adding multiple students should increment index correctly."""
        for i in range(3):
            idx = aggregator.add_student(
                **_add_student_kwargs(
                    student_id=f"S{i:03d}",
                    embeddings=_make_embeddings(5, seed=i),
                )
            )
            assert idx == i
        assert aggregator.index.ntotal == 3
