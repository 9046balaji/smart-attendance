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
