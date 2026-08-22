import json
import os
from unittest.mock import MagicMock

import faiss
import numpy as np
from edge.edge_compiler import compile_edge_bundle


def test_compile_edge_bundle_flat(tmp_path):
    """Verify compile_edge_bundle reads db records and creates Flat IP index bundle."""
    # Mock database
    db = MagicMock()

    # Mock students
    student = MagicMock()
    student.student_id = "CS001"
    student.name = "Alice"
    student.roll_number = "R001"
    db.get_students_in_subtree.return_value = [student]

    # Mock embedding rows
    emb_row = MagicMock()
    emb_row.get.side_effect = lambda key, default=None: {
        "session_version": 1,
        "vector": np.random.randn(512).astype(np.float32).tolist(),
        "timestamp": "2026-03-26T00:00:00Z"
    }.get(key, default)
    db.get_active_embedding_rows_for_target.return_value = {"CS001": [emb_row]}

    output_dir = tmp_path / "bundle"

    # Run compiler with flat IP index
    compile_edge_bundle(
        target_path="2026/CSE/A",
        output_dir=str(output_dir),
        db=db,
        # Pinned explicitly: this test asserts one-vector-per-session layout,
        # which is the legacy mode. The default is now "sub-center" (3 vectors).
        aggregation_mode="session-centroid",
        use_hnsw=False
    )

    # Check files
    assert os.path.exists(output_dir / "faiss_index.bin")
    assert os.path.exists(output_dir / "student_map.json")
    assert os.path.exists(output_dir / "bundle_manifest.json")

    # Read student map
    with open(output_dir / "student_map.json") as f:
        student_map = json.load(f)
        assert student_map["schema_version"] == 2
        assert len(student_map["students"]) == 1
        assert student_map["students"][0]["id"] == "CS001"

    # Read FAISS index
    index = faiss.read_index(str(output_dir / "faiss_index.bin"))
    assert index.ntotal == 1
    assert index.d == 512

def test_compile_edge_bundle_hnsw(tmp_path):
    """Verify compile_edge_bundle creates HNSW Flat index bundle."""
    db = MagicMock()
    student = MagicMock()
    student.student_id = "CS002"
    student.name = "Bob"
    student.roll_number = "R002"
    db.get_students_in_subtree.return_value = [student]

    emb_row = MagicMock()
    emb_row.get.side_effect = lambda key, default=None: {
        "session_version": 1,
        "vector": np.random.randn(512).astype(np.float32).tolist(),
        "timestamp": "2026-03-26T00:00:00Z"
    }.get(key, default)
    db.get_active_embedding_rows_for_target.return_value = {"CS002": [emb_row]}

    output_dir = tmp_path / "bundle_hnsw"

    # Run compiler with HNSW index
    compile_edge_bundle(
        target_path="ALL",
        output_dir=str(output_dir),
        db=db,
        aggregation_mode="session-centroid",
        use_hnsw=True,
        hnsw_M=16
    )

    assert os.path.exists(output_dir / "faiss_index.bin")
    index = faiss.read_index(str(output_dir / "faiss_index.bin"))
    assert index.ntotal == 1
    assert isinstance(index, faiss.IndexHNSWFlat)
