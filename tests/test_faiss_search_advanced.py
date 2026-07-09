"""
TC-12 to TC-16 — src/vision/faiss_search.py
Covers: build_from_embeddings round-trip, V2 schema unroll with gaps,
        erasure-log disk persistence, encrypted path raises on missing key,
        search_batch with erasure filtering.
"""
import json
import os

import pytest

pytest.importorskip("faiss")
import faiss
import numpy as np

from src.vision.faiss_search import FAISSIndex


def _random_unit_vec(dim: int = 512) -> np.ndarray:
    v = np.random.default_rng(42).standard_normal(dim).astype(np.float32)
    return v / np.linalg.norm(v)


def _build_simple_index(tmp_path, n: int = 3, dim: int = 512) -> FAISSIndex:
    """Helper: build an index with n random students and return the loaded FAISSIndex."""
    idx_path = str(tmp_path / "faiss_index.bin")
    map_path = str(tmp_path / "student_map.json")
    idx = FAISSIndex(idx_path, map_path)

    rng = np.random.default_rng(0)
    embeddings = rng.standard_normal((n, dim)).astype(np.float32)
    faiss.normalize_L2(embeddings)
    ids = [f"S{i}" for i in range(n)]
    names = [f"Student{i}" for i in range(n)]
    idx.build_from_embeddings(embeddings, ids, names)
    return idx


# ── TC-12 ─────────────────────────────────────────────────────────────────────

def test_build_from_embeddings_round_trip(tmp_path):
    """TC-12: build_from_embeddings writes index; reload finds correct student."""
    idx = _build_simple_index(tmp_path, n=3)
    # Search with S0's exact embedding — should return S0
    rng = np.random.default_rng(0)
    embeddings = rng.standard_normal((3, 512)).astype(np.float32)
    faiss.normalize_L2(embeddings)

    result = idx.search(embeddings[0])
    assert result.student_id == "S0"
    assert result.matched is True
    assert result.cosine_similarity > 0.99


def test_build_from_embeddings_writes_valid_map_file(tmp_path):
    """TC-12b: The student_map.json written has correct schema_version and student count."""
    _build_simple_index(tmp_path, n=5)
    map_path = tmp_path / "student_map.json"
    data = json.loads(map_path.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["embedding_dim"] == 512
    assert len(data["students"]) == 5


# ── TC-13 ─────────────────────────────────────────────────────────────────────

def test_normalize_student_map_v2_gap_fill(tmp_path):
    """TC-13: V2 schema with embedding_indices gap produces UNKNOWN_GAP placeholder."""
    idx = FAISSIndex(str(tmp_path / "x.bin"), str(tmp_path / "x.json"))

    # embedding_indices=[0,2] → slot 1 is a gap
    envelope = {
        "schema_version": 2,
        "model": "adaface",
        "embedding_dim": 512,
        "students": [
            {"id": "S0", "name": "Alice", "embedding_indices": [0, 2]},
        ],
    }
    normalized = idx._normalize_student_map(envelope, index_dim=512)
    assert len(normalized) == 3                     # indices 0, 1, 2
    assert normalized[0]["id"] == "S0"
    assert normalized[1]["id"].startswith("UNKNOWN_GAP")
    assert normalized[2]["id"] == "S0"


def test_normalize_student_map_v1_list_passthrough(tmp_path):
    """TC-13b: Plain list input is returned as-is."""
    idx = FAISSIndex(str(tmp_path / "x.bin"), str(tmp_path / "x.json"))
    raw = [{"id": "S1"}, {"id": "S2"}]
    result = idx._normalize_student_map(raw, index_dim=512)
    assert result is raw


def test_normalize_student_map_dim_mismatch_raises(tmp_path):
    """TC-13c: envelope dim != index dim raises ValueError."""
    idx = FAISSIndex(str(tmp_path / "x.bin"), str(tmp_path / "x.json"))
    envelope = {
        "schema_version": 1,
        "model": "m",
        "embedding_dim": 256,
        "students": [{"id": "S1"}],
    }
    with pytest.raises(ValueError, match="mismatch"):
        idx._normalize_student_map(envelope, index_dim=512)


# ── TC-14 ─────────────────────────────────────────────────────────────────────

def test_erasure_log_persists_across_reload(tmp_path):
    """TC-14: remove_student writes to disk; fresh FAISSIndex still blocks the ID."""
    idx = _build_simple_index(tmp_path, n=3)
    assert idx.is_enrolled("S1")

    idx.remove_student("S1")

    # Check disk file
    log_path = tmp_path / "faiss_index_erasure_log.json"
    assert log_path.exists()
    log_data = json.loads(log_path.read_text())
    assert "S1" in log_data["removed_ids"]

    # Reload from scratch
    idx2 = FAISSIndex(
        str(tmp_path / "faiss_index.bin"),
        str(tmp_path / "student_map.json"),
    )
    # S1 should still be blocked after reload
    assert not idx2.is_enrolled("S1")
    assert "S1" in idx2._removed_student_ids


# ── TC-15 ─────────────────────────────────────────────────────────────────────

def test_encrypted_enc_path_raises_when_key_missing(tmp_path):
    """TC-15: .enc paths with no key file must raise FileNotFoundError, not silently fall back."""
    idx_enc = str(tmp_path / "index.enc")
    map_enc = str(tmp_path / "map.enc")

    # Touch the enc files so they exist
    open(idx_enc, "wb").close()
    open(map_enc, "wb").close()

    idx = FAISSIndex(idx_enc, map_enc)
    # No key file present; FAISS_KEY_PATH points to non-existent location
    os.environ.pop("FAISS_KEY_PATH", None)

    with pytest.raises(FileNotFoundError):
        idx._read_index_and_map(idx_enc, map_enc)


# ── TC-16 ─────────────────────────────────────────────────────────────────────

def test_search_batch_filters_erased_students(tmp_path):
    """TC-16: search_batch must not return a student that has been erased."""
    idx = _build_simple_index(tmp_path, n=3)

    # Erase S0
    idx.remove_student("S0")

    # Build query identical to S0's vector (should have matched but is erased)
    rng = np.random.default_rng(0)
    embeddings = rng.standard_normal((3, 512)).astype(np.float32)
    faiss.normalize_L2(embeddings)
    query = embeddings[0:1]   # S0's exact embedding

    results = idx.search_batch(query, top_k=3)
    assert len(results) == 1
    candidate_ids = [c.student_id for c in results[0].candidates]
    assert "S0" not in candidate_ids, "Erased student S0 must not appear in batch results"
