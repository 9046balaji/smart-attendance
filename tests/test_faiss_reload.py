"""Tests for FAISS hot-reload A/B swap semantics and envelope validation."""

import pytest

pytest.importorskip("faiss")
from src.vision.faiss_search import FAISSIndex


class _FakeIndex:
    def __init__(self, ntotal: int, dim: int):
        self.ntotal = ntotal
        self.d = dim


def test_candidate_swap_prefers_new_files(tmp_path) -> None:
    index_path = tmp_path / "faiss_index.bin"
    map_path = tmp_path / "student_map.json"
    new_index_path = tmp_path / "faiss_index.bin.new"
    new_map_path = tmp_path / "student_map.json.new"

    new_index_path.write_bytes(b"x")
    new_map_path.write_text("{}", encoding="utf-8")

    idx = FAISSIndex(str(index_path), str(map_path), expected_embedding_dim=512)

    calls = []

    def fake_reader(idx_path: str, smap_path: str):
        calls.append((idx_path, smap_path))
        return _FakeIndex(2, 512), {
            "schema_version": 1,
            "model": "w600k_mbf.onnx",
            "embedding_dim": 512,
            "students": [{"id": "S1"}, {"id": "S2"}],
        }

    idx._read_index_and_map = fake_reader  # type: ignore[attr-defined]
    idx.load()

    assert calls
    assert calls[0][0].endswith(".new")
    assert calls[0][1].endswith(".new")
    assert idx.total_enrolled == 2


def test_invalid_candidate_does_not_clobber_active_index(tmp_path) -> None:
    idx = FAISSIndex(
        str(tmp_path / "index.bin"),
        str(tmp_path / "map.json"),
        expected_embedding_dim=512,
    )

    idx._index = _FakeIndex(1, 512)  # type: ignore[assignment]
    idx._student_ids = ["ACTIVE"]
    idx._student_names = ["ACTIVE"]

    def bad_reader(_idx_path: str, _smap_path: str):
        return _FakeIndex(2, 256), {
            "schema_version": 1,
            "model": "w600k_mbf.onnx",
            "embedding_dim": 512,
            "students": [{"id": "NEW1"}, {"id": "NEW2"}],
        }

    idx._read_index_and_map = bad_reader  # type: ignore[attr-defined]
    idx.load(
        candidate_index_path="candidate.index",
        candidate_student_map_path="candidate.map",
    )

    assert idx._student_ids == ["ACTIVE"]
    assert idx.total_enrolled == 1


def test_envelope_requires_dimension_match(tmp_path) -> None:
    idx = FAISSIndex(
        str(tmp_path / "index.bin"),
        str(tmp_path / "map.json"),
        expected_embedding_dim=512,
    )

    envelope = {
        "schema_version": 1,
        "model": "w600k_mbf.onnx",
        "embedding_dim": 256,
        "students": [{"id": "S1"}],
    }

    try:
        idx._normalize_student_map(envelope, index_dim=512)
        raise AssertionError("Expected ValueError for map/index dimension mismatch")
    except ValueError:
        pass


def test_dpdp_erasure_filtering(tmp_path) -> None:
    """Verify that single index search skips erased (removed) students and finds the next valid one."""
    idx = FAISSIndex(
        str(tmp_path / "index.bin"),
        str(tmp_path / "map.json"),
        cosine_threshold=0.55,
    )

    # Mock index search returning top candidates
    class MockIndex:
        def __init__(self):
            self.ntotal = 5
            self.d = 512

        def search(self, query, k):
            # top-1: idx=0 (dist=0.8), top-2: idx=1 (dist=0.7), top-3: idx=2 (dist=0.6)
            import numpy as np
            distances = np.array([[0.8, 0.7, 0.6] + [0.0] * (k - 3)], dtype=np.float32)
            indices = np.array([[0, 1, 2] + [-1] * (k - 3)], dtype=np.int32)
            return distances, indices

    idx._index = MockIndex()  # type: ignore[assignment]
    idx._student_ids = ["S1_DELETED", "S2_VALID", "S3_VALID"]
    idx._student_names = ["Deleted Student", "Valid Student 2", "Valid Student 3"]
    idx._student_roll_numbers = ["R1", "R2", "R3"]
    idx._student_branches = ["CSE", "CSE", "CSE"]
    idx._student_sections = ["A", "A", "A"]

    # Mark S1_DELETED as removed (erased)
    idx._removed_student_ids = {"S1_DELETED"}

    import numpy as np
    query = np.zeros(512, dtype=np.float32)

    # Search should skip S1_DELETED and return S2_VALID
    res = idx._search_single_index(
        idx._index,
        idx._student_ids,
        idx._student_names,
        idx._student_roll_numbers,
        idx._student_branches,
        idx._student_sections,
        query,
        top_k=1,
    )

    assert res.student_id == "S2_VALID"
    assert res.student_name == "Valid Student 2"
    assert abs(res.cosine_similarity - 0.7) < 1e-5
    assert res.matched is True

