"""
Regression tests for the edge/ and hub/ defects found in the module audit.

Each class pins one previously-broken behaviour:

  * IndexHNSWSQ was constructed with a quantizer object, which is not a valid
    overload, and was never trained — the "hnsw_sq8" bundle option could not
    build at all.
  * The bundle manifest recorded no index type, so an edge node could not tell
    IndexHNSWFlat from IndexFlatIP and had no basis for setting efSearch.
  * DriftHealer mapped DBSCAN outlier positions onto a differently-ordered
    re-query, so auto-heal could deactivate healthy embeddings.
  * LRUSubCenterPool keyed its candidate buffer on exact vector bytes, so two
    sightings of the same face never collided and the multi-day stability gate
    could never be satisfied.
  * The edge bundle server served no bundles and had no path-traversal guard.
"""

import json
from pathlib import Path

import faiss
import numpy as np
import pytest
from edge.edge_compiler import _build_index, compile_edge_bundle
from hub.drift_healer import DriftHealer, DriftHealerConfig
from hub.lru_subcenter_pool import LRUSubCenterPool, PoolConfig


def _unit(rng: np.random.RandomState, n: int = 1) -> np.ndarray:
    v = rng.randn(n, 512).astype(np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


# ──────────────────────────────────────────────────────────────────────────────
# EDGE COMPILER — INDEX CONSTRUCTION
# ──────────────────────────────────────────────────────────────────────────────


class TestBuildIndex:
    def test_hnsw_sq8_constructs_and_trains(self) -> None:
        """The quantized path must build, train and search end to end."""
        index, name = _build_index(
            index_type="hnsw_sq8",
            use_hnsw=True,
            hnsw_M=32,
            hnsw_efConstruction=40,
            hnsw_efSearch=16,
        )
        assert name == "IndexHNSWSQ"
        assert not index.is_trained

        vectors = _unit(np.random.RandomState(0), 64)
        index.train(vectors)
        index.add(vectors)
        assert index.ntotal == 64

        _, ids = index.search(vectors[:3], 1)
        assert ids.shape == (3, 1)

    def test_hnsw_flat_is_default(self) -> None:
        index, name = _build_index(
            index_type="hnsw",
            use_hnsw=True,
            hnsw_M=16,
            hnsw_efConstruction=40,
            hnsw_efSearch=32,
        )
        assert name == "IndexHNSWFlat"
        assert index.is_trained
        assert index.hnsw.efSearch == 32

    def test_flat_when_hnsw_disabled(self) -> None:
        index, name = _build_index(
            index_type="flat",
            use_hnsw=False,
            hnsw_M=32,
            hnsw_efConstruction=40,
            hnsw_efSearch=16,
        )
        assert name == "IndexFlatIP"
        assert index.is_trained


# ──────────────────────────────────────────────────────────────────────────────
# EDGE COMPILER — BUNDLE MANIFEST
# ──────────────────────────────────────────────────────────────────────────────


class _FakeStudent:
    def __init__(self, sid: str) -> None:
        self.student_id = sid
        self.name = f"Student {sid}"
        self.roll_number = sid


class _FakeDB:
    """Minimal DatabaseManager stand-in for compile_edge_bundle."""

    def __init__(self, n_students: int = 4, per_student: int = 3) -> None:
        rng = np.random.RandomState(7)
        self._students = [_FakeStudent(f"S{i:03d}") for i in range(n_students)]
        self._rows = {
            s.student_id: [
                {"vector": _unit(rng)[0], "session_version": 1, "timestamp": ""}
                for _ in range(per_student)
            ]
            for s in self._students
        }

    def get_students_in_subtree(self, target: str) -> list:
        return self._students

    def get_active_embedding_rows_for_target(self, target: str) -> dict:
        return self._rows


def _compile(tmp_path: Path, **kwargs) -> dict:
    out = compile_edge_bundle("ALL", str(tmp_path), _FakeDB(), **kwargs)
    with open(Path(out) / "bundle_manifest.json", encoding="utf-8") as f:
        return json.load(f)


class TestManifestRecordsIndex:
    def test_manifest_names_the_index_actually_built(self, tmp_path: Path) -> None:
        manifest = _compile(tmp_path, aggregation_mode="all")
        assert manifest["index"]["type"] == "IndexHNSWFlat"

    def test_manifest_carries_search_parameters(self, tmp_path: Path) -> None:
        """Without efSearch an edge node cannot reproduce intended recall."""
        manifest = _compile(tmp_path, aggregation_mode="all", hnsw_efSearch=96)
        assert manifest["index"]["hnsw_efSearch"] == 96
        assert manifest["index"]["metric"] == "METRIC_INNER_PRODUCT"

    def test_flat_bundle_reports_flat(self, tmp_path: Path) -> None:
        manifest = _compile(tmp_path, aggregation_mode="all", use_hnsw=False, index_type="flat")
        assert manifest["index"]["type"] == "IndexFlatIP"
        assert manifest["index"]["hnsw_efSearch"] is None

    def test_manifest_index_type_matches_written_file(self, tmp_path: Path) -> None:
        """The recorded type must match what faiss reads back off disk."""
        manifest = _compile(tmp_path, aggregation_mode="all")
        index = faiss.read_index(str(tmp_path / "faiss_index.bin"))
        assert type(index).__name__ == manifest["index"]["type"]
        assert index.ntotal == manifest["total_vectors"]

    def test_sq8_bundle_compiles(self, tmp_path: Path) -> None:
        """The previously-uninstantiable path must now produce a real bundle."""
        manifest = _compile(tmp_path, aggregation_mode="all", index_type="hnsw_sq8")
        assert manifest["index"]["type"] == "IndexHNSWSQ"
        assert manifest["total_vectors"] == 12
        index = faiss.read_index(str(tmp_path / "faiss_index.bin"))
        assert index.ntotal == 12


# ──────────────────────────────────────────────────────────────────────────────
# DRIFT HEALER — ROW TARGETING
# ──────────────────────────────────────────────────────────────────────────────


class _RecordingDB:
    """Captures which embedding ids the healer asked to deactivate."""

    def __init__(self, rows_by_student: dict) -> None:
        self._rows = rows_by_student
        self.deactivated: list[int] = []

    def get_active_embedding_rows_for_target(self, target: str) -> dict:
        return self._rows

    def deactivate_embeddings_by_id(self, ids: list) -> int:
        self.deactivated.extend(int(i) for i in ids)
        return len(ids)


def _drifted_rows() -> list[dict]:
    """Eight tight in-cluster vectors plus two far outliers, with DB ids."""
    rng = np.random.RandomState(3)
    center = _unit(rng)[0]
    rows = []
    for i in range(8):
        v = center + rng.randn(512).astype(np.float32) * 0.01
        v /= np.linalg.norm(v)
        # Ids are deliberately non-sequential and unordered so a positional
        # implementation cannot accidentally produce the right answer.
        rows.append({"id": 500 + i * 7, "vector": v})
    for j in range(2):
        rows.append({"id": 900 + j, "vector": _unit(np.random.RandomState(50 + j))[0]})
    return rows


class TestDriftHealerTargetsRowsById:
    def test_deactivates_exactly_the_outlier_ids(self, tmp_path: Path) -> None:
        rows = _drifted_rows()
        db = _RecordingDB({"S1": rows})
        healer = DriftHealer(
            db_manager=db,
            config=DriftHealerConfig(auto_heal=True, report_dir=str(tmp_path)),
        )
        healer.heal_section("ALL", dry_run=False)

        outlier_ids = {900, 901}
        assert set(db.deactivated) == outlier_ids

    def test_never_touches_healthy_rows(self, tmp_path: Path) -> None:
        rows = _drifted_rows()
        db = _RecordingDB({"S1": rows})
        healer = DriftHealer(
            db_manager=db,
            config=DriftHealerConfig(auto_heal=True, report_dir=str(tmp_path)),
        )
        healer.heal_section("ALL", dry_run=False)

        healthy_ids = {500 + i * 7 for i in range(8)}
        assert not (set(db.deactivated) & healthy_ids)

    def test_dry_run_deactivates_nothing(self, tmp_path: Path) -> None:
        db = _RecordingDB({"S1": _drifted_rows()})
        healer = DriftHealer(
            db_manager=db,
            config=DriftHealerConfig(auto_heal=False, report_dir=str(tmp_path)),
        )
        healer.heal_section("ALL", dry_run=True)
        assert db.deactivated == []

    def test_rows_without_ids_are_refused(self, tmp_path: Path) -> None:
        """Positional deactivation is unsafe; the healer must decline it."""
        rows = [{"vector": r["vector"]} for r in _drifted_rows()]
        db = _RecordingDB({"S1": rows})
        healer = DriftHealer(
            db_manager=db,
            config=DriftHealerConfig(auto_heal=True, report_dir=str(tmp_path)),
        )
        healer.heal_section("ALL", dry_run=False)
        assert db.deactivated == []


# ──────────────────────────────────────────────────────────────────────────────
# LRU SUB-CENTER POOL — STABILITY BUFFER
# ──────────────────────────────────────────────────────────────────────────────


class _PoolDB:
    def __init__(self, anchor: np.ndarray, dynamic: list) -> None:
        self._rows = [{"slot_type": "anchor", "vector": anchor, "slot_index": 0}]
        for i, v in enumerate(dynamic, start=1):
            self._rows.append(
                {"slot_type": "dynamic", "vector": v, "slot_index": i, "match_count": i}
            )
        self.inserted: list = []

    def get_active_embeddings_for_student(self, sid: str) -> list:
        return self._rows

    def insert_pool_embedding(self, student_id, vector, slot_type, slot_index):
        self.inserted.append(slot_index)

    def deactivate_pool_slot(self, student_id, slot_index):
        pass


def _pool(tmp_path: Path) -> tuple:
    """Anchor plus one dynamic slot, leaving room for direct insertion."""
    rng = np.random.RandomState(11)
    anchor = _unit(rng)[0]
    other = _unit(np.random.RandomState(12))[0]
    db = _PoolDB(anchor, [other])
    pool = LRUSubCenterPool(
        db_manager=db,
        config=PoolConfig(stability_days=3, audit_dir=str(tmp_path)),
    )
    return pool, db, anchor


def _jitter(base: np.ndarray, seed: int, scale: float = 0.005) -> np.ndarray:
    """A near-identical but never bit-identical repeat sighting.

    Scale is chosen so successive sightings stay above the 0.88 stability
    threshold (cosine ~0.99), which is what two captures of the same face on
    consecutive days actually look like. Larger perturbations represent a
    genuinely different appearance and *should* open a separate buffer entry.
    """
    v = base + np.random.RandomState(seed).randn(512).astype(np.float32) * scale
    return v / np.linalg.norm(v)


class TestCandidateStabilityBuffer:
    def test_repeat_sightings_accumulate_days(self, tmp_path: Path) -> None:
        """Non-identical sightings of one face must land in the same entry."""
        pool, _db, anchor = _pool(tmp_path)
        candidate = (anchor * 0.75) + (_unit(np.random.RandomState(21))[0] * 0.25)
        candidate /= np.linalg.norm(candidate)

        first = pool.evaluate_candidate("S1", candidate, today="2026-01-01")
        assert first["action"] == "buffered"
        assert first["consecutive_days"] == 1

        second = pool.evaluate_candidate("S1", _jitter(candidate, 31), today="2026-01-02")
        assert second["action"] == "buffered"
        assert second["consecutive_days"] == 2, (
            "byte-keyed buffering would restart the counter at 1 here"
        )

    def test_promotion_occurs_after_stability_window(self, tmp_path: Path) -> None:
        pool, db, anchor = _pool(tmp_path)
        candidate = (anchor * 0.75) + (_unit(np.random.RandomState(22))[0] * 0.25)
        candidate /= np.linalg.norm(candidate)

        pool.evaluate_candidate("S1", candidate, today="2026-01-01")
        pool.evaluate_candidate("S1", _jitter(candidate, 41), today="2026-01-02")
        final = pool.evaluate_candidate("S1", _jitter(candidate, 42), today="2026-01-03")

        assert final["action"] == "inserted"
        assert db.inserted == [2]

    def test_only_one_buffer_entry_per_appearance(self, tmp_path: Path) -> None:
        pool, _db, anchor = _pool(tmp_path)
        candidate = (anchor * 0.75) + (_unit(np.random.RandomState(23))[0] * 0.25)
        candidate /= np.linalg.norm(candidate)

        for day, seed in enumerate(range(60, 62), start=1):
            pool.evaluate_candidate("S1", _jitter(candidate, seed), today=f"2026-02-0{day}")
        assert len(pool._candidate_buffer) == 1

    def test_distinct_appearances_get_distinct_entries(self, tmp_path: Path) -> None:
        """Dissimilar candidates must not be merged into one entry."""
        pool, _db, anchor = _pool(tmp_path)
        a = (anchor * 0.75) + (_unit(np.random.RandomState(24))[0] * 0.25)
        b = (anchor * 0.60) + (_unit(np.random.RandomState(25))[0] * 0.40)
        a /= np.linalg.norm(a)
        b /= np.linalg.norm(b)

        pool.evaluate_candidate("S1", a, today="2026-03-01")
        pool.evaluate_candidate("S1", b, today="2026-03-01")
        assert len(pool._candidate_buffer) == 2

    def test_buffer_keys_are_not_vector_derived(self, tmp_path: Path) -> None:
        pool, _db, anchor = _pool(tmp_path)
        candidate = (anchor * 0.75) + (_unit(np.random.RandomState(26))[0] * 0.25)
        candidate /= np.linalg.norm(candidate)
        pool.evaluate_candidate("S1", candidate, today="2026-04-01")
        assert list(pool._candidate_buffer) == ["S1#1"]


# ──────────────────────────────────────────────────────────────────────────────
# EDGE BUNDLE SERVER
# ──────────────────────────────────────────────────────────────────────────────


@pytest.fixture()
def bundle_client(tmp_path: Path, monkeypatch):
    """A TestClient over an api_server rooted at a real compiled bundle."""
    fastapi_testclient = pytest.importorskip("fastapi.testclient")

    root = tmp_path / "bundles"
    (root / "room_101").mkdir(parents=True)
    compile_edge_bundle("ALL", str(root / "room_101"), _FakeDB(), aggregation_mode="all")

    import edge.api_server as api_server

    monkeypatch.setattr(api_server, "BUNDLE_ROOT", root.resolve())
    return fastapi_testclient.TestClient(api_server.app), root


class TestEdgeBundleServer:
    def test_health_needs_no_bundles(self, bundle_client) -> None:
        client, _ = bundle_client
        assert client.get("/health").json()["status"] == "healthy"

    def test_lists_compiled_bundle(self, bundle_client) -> None:
        client, _ = bundle_client
        body = client.get("/api/v1/bundles").json()
        assert body["count"] == 1
        assert body["bundles"][0]["bundle_id"] == "room_101"

    def test_listing_exposes_index_parameters(self, bundle_client) -> None:
        client, _ = bundle_client
        entry = client.get("/api/v1/bundles").json()["bundles"][0]
        assert entry["index"]["type"] == "IndexHNSWFlat"

    def test_manifest_is_served(self, bundle_client) -> None:
        client, _ = bundle_client
        manifest = client.get("/api/v1/bundles/room_101/manifest").json()
        assert manifest["total_vectors"] == 12

    def test_index_download_carries_checksum_header(self, bundle_client) -> None:
        client, root = bundle_client
        resp = client.get("/api/v1/bundles/room_101/index")
        assert resp.status_code == 200
        expected = json.loads(
            (root / "room_101" / "bundle_manifest.json").read_text(encoding="utf-8")
        )["files"]["faiss_index.bin"]
        assert resp.headers["X-Bundle-Checksum"] == expected

    def test_student_map_download(self, bundle_client) -> None:
        client, _ = bundle_client
        body = client.get("/api/v1/bundles/room_101/student_map").json()
        assert body["schema_version"] == 2
        assert len(body["students"]) == 4

    def test_verify_reports_intact_bundle(self, bundle_client) -> None:
        client, _ = bundle_client
        assert client.get("/api/v1/bundles/room_101/verify").json()["valid"] is True

    def test_verify_detects_corruption(self, bundle_client) -> None:
        client, root = bundle_client
        index_file = root / "room_101" / "faiss_index.bin"
        index_file.write_bytes(index_file.read_bytes() + b"tampered")

        body = client.get("/api/v1/bundles/room_101/verify").json()
        assert body["valid"] is False
        assert body["files"]["faiss_index.bin"]["status"] == "checksum_mismatch"

    @pytest.mark.parametrize(
        "bundle_id",
        ["../etc", "..%2Fetc", "room_101/../..", ".ssh", "a" * 200],
    )
    def test_rejects_traversal_and_malformed_ids(self, bundle_client, bundle_id: str) -> None:
        client, _ = bundle_client
        resp = client.get(f"/api/v1/bundles/{bundle_id}/manifest")
        assert resp.status_code in (400, 404), bundle_id

    def test_unknown_bundle_is_404(self, bundle_client) -> None:
        client, _ = bundle_client
        assert client.get("/api/v1/bundles/room_999/manifest").status_code == 404

    def test_status_reports_inventory(self, bundle_client) -> None:
        client, _ = bundle_client
        body = client.get("/api/v1/status").json()
        assert body["service"] == "edge-bundle-server"
        assert body["bundle_count"] == 1


# ──────────────────────────────────────────────────────────────────────────────
# EDGE COMPILER — SUB-CENTER AGGREGATION (must equal the enrollment path)
# ──────────────────────────────────────────────────────────────────────────────


class _PosedFakeDB(_FakeDB):
    """Fake DB whose students have many pose-spread variants, like real enrollment.

    Three well-separated pose clusters per student so spherical k-means has
    something meaningful to find; a single tight blob would make the
    equivalence test pass even if clustering were broken.
    """

    def __init__(self, n_students: int = 3, per_cluster: int = 5) -> None:
        rng = np.random.RandomState(11)
        self._students = [_FakeStudent(f"P{i:03d}") for i in range(n_students)]
        self._rows = {}
        for s in self._students:
            poses = _unit(rng, 3)
            rows = []
            for pose in poses:
                for _ in range(per_cluster):
                    v = pose + rng.randn(512).astype(np.float32) * 0.15
                    v /= np.linalg.norm(v)
                    rows.append({"vector": v, "session_version": 1, "timestamp": ""})
            self._rows[s.student_id] = rows

    def variants(self, student_id: str) -> list:
        return [r["vector"] for r in self._rows[student_id]]


class TestSubCenterAggregation:
    def test_produces_three_vectors_per_student(self, tmp_path: Path) -> None:
        out = compile_edge_bundle("ALL", str(tmp_path), _PosedFakeDB())
        with open(Path(out) / "student_map.json", encoding="utf-8") as f:
            smap = json.load(f)
        assert smap["aggregation_mode"] == "sub-center"
        assert smap["sub_center_count"] == 3
        assert smap["total_vectors"] == 3 * smap["total_students"]
        for rec in smap["students"]:
            assert len(rec["embedding_indices"]) == 3
            assert rec["sub_center_count"] == 3

    def test_sub_center_is_the_default_mode(self, tmp_path: Path) -> None:
        manifest = _compile(tmp_path)
        assert manifest["aggregation_mode"] == "sub-center"
        assert manifest["sub_center_count"] == 3

    def test_manifest_index_block_survives(self, tmp_path: Path) -> None:
        """Adding sub_center_count must not displace the existing index block."""
        manifest = _compile(tmp_path, hnsw_efSearch=96)
        assert manifest["index"]["type"] == "IndexHNSWFlat"
        assert manifest["index"]["hnsw_efSearch"] == 96

    def test_legacy_modes_still_work(self, tmp_path: Path) -> None:
        centroid = _compile(tmp_path / "c", aggregation_mode="session-centroid")
        assert centroid["total_vectors"] == 4  # one per student, one session each
        assert centroid["sub_center_count"] is None
        every = _compile(tmp_path / "a", aggregation_mode="all")
        assert every["total_vectors"] == 12

    def test_unknown_mode_rejected(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="sub-center"):
            compile_edge_bundle("ALL", str(tmp_path), _FakeDB(), aggregation_mode="bogus")

    def test_matches_enrollment_aggregator_exactly(self, tmp_path: Path) -> None:
        """THE correctness property: recompiling from the Hub must reproduce
        the vectors enrollment put in the bundle, bit for bit.

        If these ever diverge, a recompiled bundle silently changes every
        accept/reject decision at the door while looking healthy.
        """
        from pipeline.embedding_aggregator_v2_subcenter import SubCenterEmbeddingAggregator

        db = _PosedFakeDB()
        out = compile_edge_bundle("ALL", str(tmp_path), db)
        compiled = faiss.read_index(str(Path(out) / "faiss_index.bin"))
        with open(Path(out) / "student_map.json", encoding="utf-8") as f:
            smap = json.load(f)

        aggregator = SubCenterEmbeddingAggregator(k_sub_centers=3, use_hnsw=False)
        for rec in smap["students"]:
            expected, _labels = aggregator._apply_spherical_kmeans(
                np.vstack(db.variants(rec["id"])).astype(np.float32)
            )
            actual = np.vstack(
                [compiled.reconstruct(int(i)) for i in rec["embedding_indices"]]
            )
            np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-6)


class TestSubCenterOrderInvariance:
    """The property that makes the equivalence real.

    ``test_matches_enrollment_aggregator_exactly`` feeds both producers the
    same rows in the same order, so it only proves they call the same
    function. In production they do NOT see the same order: enrollment
    clusters variants in generation order, while the Hub returns them ordered
    by ``FaceEmbedding.id`` — a uuid4, effectively random.

    Measured against the live hub before this was fixed, that permutation
    alone moved sub-centers by cosine 0.79-0.99, so a recompiled bundle was
    quietly different from the enrolled one. Clustering must therefore depend
    on the vector *set*, never on row order.
    """

    def _rows_permuted(self, db: "_PosedFakeDB", seed: int) -> "_PosedFakeDB":
        rng = np.random.RandomState(seed)
        for sid in db._rows:
            rows = db._rows[sid]
            db._rows[sid] = [rows[i] for i in rng.permutation(len(rows))]
        return db

    def test_bundle_is_identical_under_row_permutation(self, tmp_path: Path) -> None:
        base = compile_edge_bundle("ALL", str(tmp_path / "base"), _PosedFakeDB())
        idx_a = faiss.read_index(str(Path(base) / "faiss_index.bin"))
        vecs_a = idx_a.reconstruct_n(0, idx_a.ntotal)

        for seed in (1, 2, 3):
            shuffled = self._rows_permuted(_PosedFakeDB(), seed)
            out = compile_edge_bundle("ALL", str(tmp_path / f"p{seed}"), shuffled)
            idx_b = faiss.read_index(str(Path(out) / "faiss_index.bin"))
            vecs_b = idx_b.reconstruct_n(0, idx_b.ntotal)
            np.testing.assert_allclose(vecs_b, vecs_a, rtol=0, atol=1e-5)

    def test_kmeans_itself_is_order_invariant(self) -> None:
        from pipeline.spherical_kmeans import spherical_kmeans

        rng = np.random.RandomState(5)
        mat = rng.randn(45, 512).astype(np.float32)
        mat /= np.linalg.norm(mat, axis=1, keepdims=True)

        expected, _ = spherical_kmeans(mat, 3)
        for seed in range(5):
            perm = np.random.RandomState(seed).permutation(len(mat))
            got, _ = spherical_kmeans(mat[perm], 3)
            # Same set of sub-centers, allowing for cluster ordering.
            best = (expected @ got.T).max(axis=1)
            assert best.min() > 1 - 1e-5, f"seed {seed}: best-match {best}"

    def test_result_does_not_depend_on_random_state(self) -> None:
        """Init is now content-derived, so the seed cannot change the outcome."""
        from pipeline.spherical_kmeans import spherical_kmeans

        rng = np.random.RandomState(6)
        mat = rng.randn(40, 512).astype(np.float32)
        mat /= np.linalg.norm(mat, axis=1, keepdims=True)

        a, _ = spherical_kmeans(mat, 3, random_state=42)
        b, _ = spherical_kmeans(mat, 3, random_state=1234)
        np.testing.assert_allclose(a, b, rtol=0, atol=1e-6)
