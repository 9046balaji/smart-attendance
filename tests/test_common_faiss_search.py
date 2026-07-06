"""
TC-17 to TC-20 — smartclass_common/faiss_search.py
Covers: add_student+search round-trip, remove_student filtering,
        _migrate_schema v0→v1, save()+load() round-trip with erasure log.
"""
import json
import pytest

pytest.importorskip("faiss")
import numpy as np
import faiss

from smartclass_common.faiss_search import FAISSIndex, EMBEDDING_DIM


def _unit_vec(seed: int = 0, dim: int = EMBEDDING_DIM) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.standard_normal(dim).astype(np.float32)
    return v / np.linalg.norm(v)


# ── TC-17 ─────────────────────────────────────────────────────────────────────

def test_add_student_and_search_returns_correct_match(tmp_path):
    """TC-17: add_student then search with same embedding returns correct student above threshold."""
    idx = FAISSIndex(
        index_path=str(tmp_path / "faiss_index.bin"),
        map_path=str(tmp_path / "student_map.json"),
        auto_load=False,
    )
    vec_alice = _unit_vec(seed=1)
    vec_bob   = _unit_vec(seed=2)

    idx.add_student("alice", "Alice Smith", vec_alice.copy())
    idx.add_student("bob",   "Bob Jones",   vec_bob.copy())

    results = idx.search(vec_alice.reshape(1, -1), k=2, threshold=0.90)
    assert len(results) >= 1
    assert results[0]["student_id"] == "alice"
    assert results[0]["matched"] is True
    assert results[0]["score"] >= 0.90


def test_add_student_with_different_embedding_does_not_match(tmp_path):
    """TC-17b: Embedding far from enrolled vectors returns empty results above high threshold."""
    idx = FAISSIndex(
        index_path=str(tmp_path / "faiss_index.bin"),
        map_path=str(tmp_path / "student_map.json"),
        auto_load=False,
    )
    idx.add_student("alice", "Alice Smith", _unit_vec(seed=1).copy())

    # Very different embedding (opposite direction)
    query = -_unit_vec(seed=1).reshape(1, -1)
    results = idx.search(query.astype(np.float32), k=1, threshold=0.90)
    assert len(results) == 0


# ── TC-18 ─────────────────────────────────────────────────────────────────────

def test_remove_student_blocks_from_search_results(tmp_path):
    """TC-18: After remove_student, the student must not appear in search results."""
    idx = FAISSIndex(
        index_path=str(tmp_path / "faiss_index.bin"),
        map_path=str(tmp_path / "student_map.json"),
        auto_load=False,
    )
    vec = _unit_vec(seed=10)
    idx.add_student("carol", "Carol", vec.copy())

    # Confirm carol is initially returned
    pre = idx.search(vec.reshape(1, -1), k=1, threshold=0.50)
    assert any(r["student_id"] == "carol" for r in pre)

    idx.remove_student("carol")

    post = idx.search(vec.reshape(1, -1), k=1, threshold=0.50)
    assert not any(r["student_id"] == "carol" for r in post), (
        "Erased student 'carol' must not appear in search results"
    )


def test_remove_student_adds_to_removed_set(tmp_path):
    """TC-18b: remove_student adds id to _removed_student_ids set."""
    idx = FAISSIndex(
        index_path=str(tmp_path / "faiss_index.bin"),
        map_path=str(tmp_path / "student_map.json"),
        auto_load=False,
    )
    idx.add_student("dave", "Dave", _unit_vec(seed=5).copy())
    assert "dave" not in idx._removed_student_ids

    idx.remove_student("dave")
    assert "dave" in idx._removed_student_ids


# ── TC-19 ─────────────────────────────────────────────────────────────────────

def test_migrate_schema_v0_to_v1_preserves_students(tmp_path):
    """TC-19: _migrate_schema converts flat {id: name} dict to v1 envelope."""
    map_path = tmp_path / "student_map.json"
    map_path.write_text(
        json.dumps({"alice": "Alice Smith", "bob": "Bob Jones"}),
        encoding="utf-8",
    )

    idx = FAISSIndex(
        index_path=str(tmp_path / "faiss_index.bin"),
        map_path=str(map_path),
        auto_load=False,
    )
    idx._student_map = json.loads(map_path.read_text())
    idx._migrate_schema()

    assert idx._student_map.get("schema_version") == 1
    students = idx._student_map.get("students", [])
    assert len(students) == 2
    student_ids = {s["id"] for s in students}
    assert "alice" in student_ids
    assert "bob" in student_ids


def test_migrate_schema_already_v1_is_noop(tmp_path):
    """TC-19b: schema already at v1 is left unchanged."""
    idx = FAISSIndex(
        index_path=str(tmp_path / "faiss_index.bin"),
        map_path=str(tmp_path / "student_map.json"),
        auto_load=False,
    )
    v1_map = {
        "schema_version": 1,
        "model": "adaface_ir_18.onnx",
        "embedding_dim": EMBEDDING_DIM,
        "students": [{"id": "alice", "name": "Alice"}],
    }
    idx._student_map = v1_map.copy()
    idx._migrate_schema()
    assert idx._student_map["schema_version"] == 1
    assert len(idx._student_map["students"]) == 1


# ── TC-20 ─────────────────────────────────────────────────────────────────────

def test_save_and_load_round_trip_preserves_erasure_log(tmp_path):
    """TC-20: save() + fresh load() preserves removed_student_ids (DPDP erasure log)."""
    idx_path = str(tmp_path / "faiss_index.bin")
    map_path = str(tmp_path / "student_map.json")

    idx = FAISSIndex(index_path=idx_path, map_path=map_path, auto_load=False)
    idx.add_student("alice", "Alice", _unit_vec(seed=1).copy())
    idx.add_student("bob",   "Bob",   _unit_vec(seed=2).copy())

    idx.remove_student("alice")
    assert "alice" in idx._removed_student_ids

    idx.save()

    # Load into a completely fresh instance
    idx2 = FAISSIndex(index_path=idx_path, map_path=map_path, auto_load=True)
    assert "alice" in idx2._removed_student_ids, (
        "Erasure log must survive a save+load cycle"
    )


def test_save_and_load_round_trip_index_vectors(tmp_path):
    """TC-20b: After save+load the index vector count matches original."""
    idx_path = str(tmp_path / "faiss_index.bin")
    map_path = str(tmp_path / "student_map.json")

    idx = FAISSIndex(index_path=idx_path, map_path=map_path, auto_load=False)
    for i in range(4):
        idx.add_student(f"S{i}", f"Student{i}", _unit_vec(seed=i).copy())
    idx.save()

    idx2 = FAISSIndex(index_path=idx_path, map_path=map_path, auto_load=True)
    assert idx2._index is not None
    assert idx2._index.ntotal == 4
