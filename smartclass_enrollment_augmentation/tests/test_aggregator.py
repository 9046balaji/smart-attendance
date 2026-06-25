"""
Tests for Embedding Aggregator and FAISS Bundle Builder.

Tests quality-weighted mean computation, FAISS index operations,
student_map format, and bundle save/load compatibility.
"""

import json
import os
import tempfile

import numpy as np
import pytest
from pipeline.embedding_aggregator import EmbeddingAggregator


@pytest.fixture
def aggregator() -> EmbeddingAggregator:
    """Create a fresh embedding aggregator."""
    return EmbeddingAggregator(embedding_dim=512)


def _make_embedding(seed: int = 0) -> np.ndarray:
    """Create a deterministic L2-normalized 512-dim embedding."""
    rng = np.random.RandomState(seed)
    emb = rng.randn(512).astype(np.float32)
    emb /= np.linalg.norm(emb)
    return emb


class TestAddStudent:
    """Test student addition to the aggregator."""

    def test_add_single_student(self, aggregator: EmbeddingAggregator) -> None:
        """Adding one student should increment the index count."""
        embeddings = [_make_embedding(i) for i in range(5)]
        idx = aggregator.add_student(
            student_id="STU001",
            name="Test Student",
            roll_number="22CS001",
            branch="CSE",
            year=2,
            section="A",
            dob="2004-01-01",
            augmentation_used=True,
            embeddings=embeddings,
            source_quality_score=0.95,
        )
        assert idx == 0
        assert aggregator.get_index_count() == 1

    def test_add_multiple_students(self, aggregator: EmbeddingAggregator) -> None:
        """Adding multiple students should increment sequentially."""
        for i in range(3):
            embeddings = [_make_embedding(i * 10 + j) for j in range(5)]
            idx = aggregator.add_student(
                student_id=f"STU{i:03d}",
                name=f"Student {i}",
                roll_number=f"22CS{i:03d}",
                branch="CSE",
                year=2,
                section="A",
                dob="",
                augmentation_used=True,
                embeddings=embeddings,
                source_quality_score=0.9,
            )
            assert idx == i

        assert aggregator.get_index_count() == 3

    def test_rejects_empty_embeddings(self, aggregator: EmbeddingAggregator) -> None:
        """Should raise ValueError for empty embedding list."""
        with pytest.raises(ValueError, match=r"No valid embeddings"):
            aggregator.add_student(
                student_id="STU001",
                name="Test",
                roll_number="22CS001",
                branch="CSE",
                year=2,
                section="A",
                dob="",
                augmentation_used=False,
                embeddings=[],
                source_quality_score=0.9,
            )

    def test_rejects_wrong_dimension(self, aggregator: EmbeddingAggregator) -> None:
        """Should raise ValueError for wrong embedding dimension."""
        wrong = [np.zeros(256, dtype=np.float32)]
        with pytest.raises(ValueError, match=r"dimensional mismatch|shape"):
            aggregator.add_student(
                student_id="STU001",
                name="Test",
                roll_number="22CS001",
                branch="CSE",
                year=2,
                section="A",
                dob="",
                augmentation_used=False,
                embeddings=wrong,
                source_quality_score=0.9,
            )


class TestStudentMap:
    """Test student_map payload schema and id contract."""

    def test_map_contains_required_fields(
        self, aggregator: EmbeddingAggregator
    ) -> None:
        embeddings = [_make_embedding(0)]
        aggregator.add_student(
            "STU001", "Test", "22CS001", "CSE", 2, "A", "", False, embeddings, 0.9
        )
        entry = aggregator.student_map["0"]
        required_fields = {
            "id",
            "name",
            "roll_number",
            "branch",
            "year",
            "section",
            "dob",
            "augmentation_used",
            "embedding_idx",
            "variant_count",
            "source_quality_score",
            "enrollment_timestamp",
        }
        assert required_fields.issubset(set(entry.keys()))

    def test_student_id_preserved_as_id(self, aggregator: EmbeddingAggregator) -> None:
        embeddings = [_make_embedding(0)]
        aggregator.add_student(
            "STU_XYZ", "Test", "22CS001", "CSE", 2, "A", "", False, embeddings, 0.9
        )
        assert aggregator.student_map["0"]["id"] == "STU_XYZ"


class TestBundleSave:
    """Test FAISS bundle save and load."""

    def test_save_creates_all_files(self, aggregator: EmbeddingAggregator) -> None:
        """save_bundle should create faiss_index.bin, student_map.json, bundle_manifest.json."""
        embeddings = [_make_embedding(0)]
        aggregator.add_student(
            "STU001", "Test", "22CS001", "CSE", 2, "A", "", False, embeddings, 0.9
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            aggregator.save_bundle(tmpdir)

            assert os.path.isfile(os.path.join(tmpdir, "faiss_index.bin"))
            assert os.path.isfile(os.path.join(tmpdir, "student_map.json"))
            assert os.path.isfile(os.path.join(tmpdir, "bundle_manifest.json"))

    def test_student_map_json_valid(self, aggregator: EmbeddingAggregator) -> None:
        """student_map.json should be valid envelope JSON."""
        embeddings = [_make_embedding(0)]
        aggregator.add_student(
            "STU001", "Test", "22CS001", "CSE", 2, "A", "", False, embeddings, 0.9
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            aggregator.save_bundle(tmpdir)
            with open(os.path.join(tmpdir, "student_map.json")) as f:
                loaded = json.load(f)

            assert loaded["schema_version"] >= 1
            assert isinstance(loaded["students"], list)
            assert loaded["students"][0]["id"] == "STU001"

    def test_manifest_has_checksums(self, aggregator: EmbeddingAggregator) -> None:
        """Manifest should contain SHA-256 checksums of index and map."""
        embeddings = [_make_embedding(0)]
        aggregator.add_student(
            "STU001", "Test", "22CS001", "CSE", 2, "A", "", False, embeddings, 0.9
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            aggregator.save_bundle(tmpdir)
            with open(os.path.join(tmpdir, "bundle_manifest.json")) as f:
                manifest = json.load(f)

            assert "checksums" in manifest
            assert "faiss_index_bin_sha256" in manifest["checksums"]
            assert len(manifest["checksums"]["faiss_index_bin_sha256"]) == 64

    def test_faiss_index_searchable(self, aggregator: EmbeddingAggregator) -> None:
        """Saved FAISS index should be loadable and searchable."""
        import faiss

        embeddings = [_make_embedding(i) for i in range(5)]
        aggregator.add_student(
            "STU001", "Test", "22CS001", "CSE", 2, "A", "", True, embeddings, 0.9
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            aggregator.save_bundle(tmpdir)
            loaded_index = faiss.read_index(os.path.join(tmpdir, "faiss_index.bin"))

            assert loaded_index.ntotal == 1
            assert loaded_index.d == 512

            # Search with the first embedding
            query = embeddings[0].reshape(1, -1)
            _distances, indices = loaded_index.search(query, 1)
            assert indices[0][0] == 0

    def test_single_embedding_preserved(self, aggregator: EmbeddingAggregator) -> None:
        """With only 1 embedding, the final should be the embedding itself."""
        import faiss

        emb = _make_embedding(42)
        aggregator.add_student(
            "STU001", "Test", "22CS001", "CSE", 2, "A", "", False, [emb], 0.9
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            aggregator.save_bundle(tmpdir)
            index = faiss.read_index(os.path.join(tmpdir, "faiss_index.bin"))
            stored = index.reconstruct(0)

            # Should be very close to the original embedding
            sim = float(np.dot(stored, emb))
            assert sim > 0.99, f"Similarity {sim} too low"

    def test_final_embedding_is_normalized(
        self, aggregator: EmbeddingAggregator
    ) -> None:
        """The stored embedding should be L2-normalized."""
        import faiss

        embeddings = [_make_embedding(i) for i in range(10)]
        aggregator.add_student(
            "STU001", "Test", "22CS001", "CSE", 2, "A", "", True, embeddings, 0.9
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            aggregator.save_bundle(tmpdir)
            index = faiss.read_index(os.path.join(tmpdir, "faiss_index.bin"))
            stored = index.reconstruct(0)

            norm = np.linalg.norm(stored)
            assert abs(norm - 1.0) < 1e-4, f"Norm is {norm}, expected ~1.0"
