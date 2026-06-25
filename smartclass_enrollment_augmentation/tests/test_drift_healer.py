"""
Unit tests for hub/drift_healer.py (P1-3).

Tests DBSCAN-based drift detection with synthetic embedding data.
Validates:
  - Healthy students (no outliers) produce no deactivation
  - Noisy outlier embeddings are correctly identified
  - Flagging students with drift_ratio > max_drift_ratio
  - Dry-run mode doesn't mutate the DB
  - Config parameter sensitivity (eps, min_samples)
"""

import json

import numpy as np
from hub.drift_healer import DriftHealer, DriftHealerConfig

# ──────────────────────────────────────────────────────────────────────────────
# FIXTURES
# ──────────────────────────────────────────────────────────────────────────────


def _make_cluster(center: np.ndarray, n: int, noise_std: float = 0.02) -> list:
    """Generate n embeddings near a center point on the unit sphere."""
    rng = np.random.RandomState(42)
    vectors = []
    for _ in range(n):
        v = center + rng.randn(512).astype(np.float32) * noise_std
        v /= np.linalg.norm(v)
        vectors.append(v)
    return vectors


def _make_random_vectors(n: int, seed: int = 99) -> list:
    """Generate n random unit vectors (outliers)."""
    rng = np.random.RandomState(seed)
    vectors = []
    for _ in range(n):
        v = rng.randn(512).astype(np.float32)
        v /= np.linalg.norm(v)
        vectors.append(v)
    return vectors


def _emb_rows_from_vectors(vectors: list) -> list[dict]:
    """Convert vectors to the dict format expected by drift healer."""
    return [{"vector": v, "id": i} for i, v in enumerate(vectors)]


class MockDBManager:
    """Mock DatabaseManager that returns predetermined embedding rows."""

    def __init__(self, embeddings_by_student: dict):
        self._data = embeddings_by_student

    def get_active_embedding_rows_for_target(self, section_path: str) -> dict:
        return self._data

    def close(self):
        pass


# ──────────────────────────────────────────────────────────────────────────────
# TEST: HEALTHY STUDENT
# ──────────────────────────────────────────────────────────────────────────────


class TestHealthyStudent:
    """Student with tight, well-clustered embeddings."""

    def test_no_outliers_detected(self, tmp_path):
        """A student with all embeddings in one tight cluster has no drift."""
        center = np.random.randn(512).astype(np.float32)
        center /= np.linalg.norm(center)
        vectors = _make_cluster(center, n=15, noise_std=0.01)

        db = MockDBManager({"STU001": _emb_rows_from_vectors(vectors)})
        config = DriftHealerConfig(
            eps=0.30,
            min_samples=3,
            report_dir=str(tmp_path),
        )
        healer = DriftHealer(db_manager=db, config=config)
        result = healer.heal_section("2026/CSE/A", dry_run=True)

        assert result["stats"]["total_students"] == 1
        assert result["stats"]["total_drifted_embeddings"] == 0
        assert result["students"][0]["status"] == "healthy"

    def test_skips_students_with_few_embeddings(self, tmp_path):
        """Students with < min_embeddings are skipped entirely."""
        center = np.random.randn(512).astype(np.float32)
        center /= np.linalg.norm(center)
        vectors = _make_cluster(center, n=3)

        db = MockDBManager({"STU002": _emb_rows_from_vectors(vectors)})
        config = DriftHealerConfig(
            eps=0.30,
            min_samples=3,
            min_embeddings=5,
            report_dir=str(tmp_path),
        )
        healer = DriftHealer(db_manager=db, config=config)
        result = healer.heal_section("2026/CSE/A", dry_run=True)

        assert result["students"][0]["status"] == "skipped"
        assert result["students"][0]["reason"] == "too_few_embeddings"


# ──────────────────────────────────────────────────────────────────────────────
# TEST: DRIFTED STUDENT
# ──────────────────────────────────────────────────────────────────────────────


class TestDriftedStudent:
    """Student with some outlier embeddings mixed in."""

    def test_outliers_detected_in_dry_run(self, tmp_path):
        """Outlier vectors (random noise) are detected as drifted."""
        center = np.random.randn(512).astype(np.float32)
        center /= np.linalg.norm(center)

        # 12 healthy + 3 random outliers
        healthy = _make_cluster(center, n=12, noise_std=0.01)
        outliers = _make_random_vectors(3, seed=77)
        all_vectors = healthy + outliers

        db = MockDBManager({"STU003": _emb_rows_from_vectors(all_vectors)})
        config = DriftHealerConfig(
            eps=0.30,
            min_samples=3,
            report_dir=str(tmp_path),
        )
        healer = DriftHealer(db_manager=db, config=config)
        result = healer.heal_section("2026/CSE/A", dry_run=True)

        student = result["students"][0]
        assert student["n_outliers"] >= 2  # At least the random vectors
        assert student["status"] in ("drifted", "flagged_for_reenrollment")
        # Dry run — no deactivation
        assert result["stats"]["total_deactivated"] == 0

    def test_drift_ratio_flag(self, tmp_path):
        """A student with > max_drift_ratio outliers is flagged."""
        center = np.random.randn(512).astype(np.float32)
        center /= np.linalg.norm(center)

        # 5 healthy + 6 random = 54% drift → should be flagged
        healthy = _make_cluster(center, n=5, noise_std=0.01)
        outliers = _make_random_vectors(6, seed=88)
        all_vectors = healthy + outliers

        db = MockDBManager({"STU004": _emb_rows_from_vectors(all_vectors)})
        config = DriftHealerConfig(
            eps=0.30,
            min_samples=3,
            max_drift_ratio=0.40,
            report_dir=str(tmp_path),
        )
        healer = DriftHealer(db_manager=db, config=config)
        result = healer.heal_section("2026/CSE/A", dry_run=True)

        student = result["students"][0]
        assert student["status"] == "flagged_for_reenrollment"
        assert result["stats"]["total_flagged_for_reenrollment"] >= 1


# ──────────────────────────────────────────────────────────────────────────────
# TEST: CONFIG SENSITIVITY
# ──────────────────────────────────────────────────────────────────────────────


class TestConfigSensitivity:
    """Tests that DBSCAN parameters affect detection as expected."""

    def test_tighter_eps_finds_more_outliers(self, tmp_path):
        """Smaller eps → stricter neighbourhood → more outliers detected."""
        center = np.random.randn(512).astype(np.float32)
        center /= np.linalg.norm(center)
        vectors = _make_cluster(center, n=15, noise_std=0.05)

        db = MockDBManager({"STU005": _emb_rows_from_vectors(vectors)})

        # Loose eps
        cfg_loose = DriftHealerConfig(eps=0.50, min_samples=3, report_dir=str(tmp_path))
        r_loose = DriftHealer(db, cfg_loose).heal_section("X", dry_run=True)

        # Tight eps
        cfg_tight = DriftHealerConfig(eps=0.05, min_samples=3, report_dir=str(tmp_path))
        r_tight = DriftHealer(db, cfg_tight).heal_section("X", dry_run=True)

        loose_outliers = r_loose["students"][0].get("n_outliers", 0)
        tight_outliers = r_tight["students"][0].get("n_outliers", 0)

        assert tight_outliers >= loose_outliers

    def test_higher_min_samples_is_stricter(self, tmp_path):
        """Higher min_samples requires denser clusters, finding more outliers."""
        center = np.random.randn(512).astype(np.float32)
        center /= np.linalg.norm(center)
        vectors = _make_cluster(center, n=10, noise_std=0.03)
        outliers = _make_random_vectors(2, seed=55)

        db = MockDBManager({"STU006": _emb_rows_from_vectors(vectors + outliers)})

        cfg_low = DriftHealerConfig(eps=0.30, min_samples=2, report_dir=str(tmp_path))
        r_low = DriftHealer(db, cfg_low).heal_section("X", dry_run=True)

        cfg_high = DriftHealerConfig(eps=0.30, min_samples=8, report_dir=str(tmp_path))
        r_high = DriftHealer(db, cfg_high).heal_section("X", dry_run=True)

        low_outliers = r_low["students"][0].get("n_outliers", 0)
        high_outliers = r_high["students"][0].get("n_outliers", 0)

        assert high_outliers >= low_outliers


# ──────────────────────────────────────────────────────────────────────────────
# TEST: REPORT GENERATION
# ──────────────────────────────────────────────────────────────────────────────


class TestReportGeneration:
    """Tests that JSONL audit reports are written correctly."""

    def test_report_file_created(self, tmp_path):
        """A JSONL report file is created after healing."""
        center = np.random.randn(512).astype(np.float32)
        center /= np.linalg.norm(center)
        vectors = _make_cluster(center, n=10, noise_std=0.01)

        db = MockDBManager({"STU007": _emb_rows_from_vectors(vectors)})
        config = DriftHealerConfig(report_dir=str(tmp_path))
        healer = DriftHealer(db_manager=db, config=config)
        healer.heal_section("2026/CSE/A", dry_run=True)

        report_files = list(tmp_path.glob("healing_*.jsonl"))
        assert len(report_files) == 1

        # Validate JSONL structure
        with open(report_files[0]) as f:
            lines = f.readlines()
        assert len(lines) >= 2  # summary + at least 1 student

        summary = json.loads(lines[0])
        assert summary["type"] == "summary"
        assert "stats" in summary

    def test_multiple_students_in_report(self, tmp_path):
        """Multiple students appear in the same report."""
        c1 = np.random.randn(512).astype(np.float32)
        c1 /= np.linalg.norm(c1)
        c2 = np.random.randn(512).astype(np.float32)
        c2 /= np.linalg.norm(c2)

        db = MockDBManager(
            {
                "STU_A": _emb_rows_from_vectors(_make_cluster(c1, 8)),
                "STU_B": _emb_rows_from_vectors(_make_cluster(c2, 10)),
            }
        )
        config = DriftHealerConfig(report_dir=str(tmp_path))
        healer = DriftHealer(db, config)
        result = healer.heal_section("ALL", dry_run=True)

        assert result["stats"]["total_students"] == 2
