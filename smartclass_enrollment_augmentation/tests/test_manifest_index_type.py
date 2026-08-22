"""
Regression tests for bundle manifest accuracy.

The manifest's ``index_type`` was previously a hardcoded "IndexFlatIP" string
in both aggregators, so an HNSW bundle reported itself as a flat index. Edge
consumers read this field to decide how to load and tune the index, so a wrong
value silently misconfigures search. These tests pin the manifest to the index
that was actually built.
"""

import json
import os
import tempfile

import faiss
import numpy as np
import pytest
from pipeline.embedding_aggregator import EmbeddingAggregator
from pipeline.embedding_aggregator_v2_subcenter import SubCenterEmbeddingAggregator


def _make_embedding(seed: int = 0) -> np.ndarray:
    """Create a deterministic L2-normalized 512-dim embedding."""
    rng = np.random.RandomState(seed)
    emb = rng.randn(512).astype(np.float32)
    emb /= np.linalg.norm(emb)
    return emb


def _add_students(agg, count: int = 3, per_student: int = 8) -> None:
    for s in range(count):
        embeddings = [_make_embedding(s * 100 + i) for i in range(per_student)]
        agg.add_student(
            student_id=f"STU{s:03d}",
            name=f"Student {s}",
            roll_number=f"22CS{s:03d}",
            branch="AIML",
            year=3,
            section="A",
            dob="2004-05-15",
            augmentation_used=True,
            embeddings=embeddings,
            source_quality_score=0.92,
        )


def _saved_manifest(agg) -> tuple[dict, str]:
    tmpdir = tempfile.mkdtemp()
    agg.save_bundle(tmpdir)
    with open(os.path.join(tmpdir, "bundle_manifest.json"), encoding="utf-8") as f:
        return json.load(f), tmpdir


@pytest.mark.parametrize("use_hnsw,expected", [(True, "IndexHNSWFlat"), (False, "IndexFlatIP")])
def test_v1_manifest_reports_actual_index_type(use_hnsw: bool, expected: str) -> None:
    """EmbeddingAggregator manifest must name the index it actually built."""
    agg = EmbeddingAggregator(embedding_dim=512, use_hnsw=use_hnsw)
    _add_students(agg)
    manifest, _ = _saved_manifest(agg)
    assert manifest["index_type"] == expected


@pytest.mark.parametrize("use_hnsw,expected", [(True, "IndexHNSWFlat"), (False, "IndexFlatIP")])
def test_v2_manifest_reports_actual_index_type(use_hnsw: bool, expected: str) -> None:
    """SubCenterEmbeddingAggregator manifest must name the index it built."""
    agg = SubCenterEmbeddingAggregator(embedding_dim=512, use_hnsw=use_hnsw)
    _add_students(agg)
    manifest, _ = _saved_manifest(agg)
    assert manifest["index_type"] == expected


@pytest.mark.parametrize("use_hnsw", [True, False])
def test_manifest_matches_index_on_disk(use_hnsw: bool) -> None:
    """The declared index_type must describe the index FAISS reads back.

    FAISS does not round-trip class names exactly: an ``IndexFlatIP`` is read
    back as ``IndexFlat`` carrying ``METRIC_INNER_PRODUCT``, so the flat case is
    checked structurally rather than by class name.
    """
    agg = SubCenterEmbeddingAggregator(embedding_dim=512, use_hnsw=use_hnsw)
    _add_students(agg)
    manifest, tmpdir = _saved_manifest(agg)

    index = faiss.read_index(os.path.join(tmpdir, "faiss_index.bin"))

    if use_hnsw:
        assert manifest["index_type"] == "IndexHNSWFlat"
        assert type(index).__name__ == "IndexHNSWFlat"
    else:
        assert manifest["index_type"] == "IndexFlatIP"
        assert type(index).__name__ == "IndexFlat"
        assert index.metric_type == faiss.METRIC_INNER_PRODUCT
