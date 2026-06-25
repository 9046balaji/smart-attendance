"""
Tests for Preprocessor, Config Loader, Audit Logger, and Checkpoint Manager.

Preprocessor tests are limited since they require real ONNX models.
Config, audit, and checkpoint tests use mock data and temp files.
"""

import json
import os
import tempfile

import numpy as np
import pytest
import yaml

from config.config_loader import load_config, _deep_merge, _validate_config
from utils.audit_logger import AuditLogger
from pipeline.checkpoint_manager import CheckpointManager


# =========================================================================
# Config Loader Tests
# =========================================================================


class TestConfigLoader:
    """Test config loading, merging, and validation."""

    def test_load_default_config(self) -> None:
        """Should load the project's default config file."""
        config_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "config",
            "eap_config.yaml",
        )
        if os.path.exists(config_path):
            config = load_config(config_path)
            assert "pipeline" in config
            assert "models" in config
            assert "tier1" in config

    def test_missing_config_raises(self) -> None:
        """Should raise FileNotFoundError for non-existent config."""
        with pytest.raises(FileNotFoundError):
            load_config("/nonexistent/path.yaml")

    def test_deep_merge_overrides(self) -> None:
        """Deep merge should let override values take precedence."""
        base = {"a": {"x": 1, "y": 2}, "b": 3}
        override = {"a": {"x": 10}, "c": 4}
        result = _deep_merge(base, override)
        assert result["a"]["x"] == 10
        assert result["a"]["y"] == 2
        assert result["b"] == 3
        assert result["c"] == 4

    def test_validate_rejects_bad_threshold(self) -> None:
        """Should reject threshold outside (0, 1)."""
        config = {
            "pipeline": {
                "identity_check_threshold": 1.5,
                "min_valid_variants": 10,
                "checkpoint_every": 500,
                "random_seed": 42,
            },
            "tier1": {
                "brightness_up_gamma": 1.4,
                "brightness_down_gamma": 0.7,
                "jpeg_compress_quality": 60,
            },
        }
        with pytest.raises(ValueError, match="identity_check_threshold"):
            _validate_config(config)

    def test_validate_rejects_zero_variants(self) -> None:
        """Should reject min_valid_variants < 1."""
        config = {
            "pipeline": {
                "identity_check_threshold": 0.35,
                "min_valid_variants": 0,
                "checkpoint_every": 500,
                "random_seed": 42,
            },
            "tier1": {
                "brightness_up_gamma": 1.4,
                "brightness_down_gamma": 0.7,
                "jpeg_compress_quality": 60,
            },
        }
        with pytest.raises(ValueError, match="min_valid_variants"):
            _validate_config(config)

    def test_custom_config_merges_with_defaults(self) -> None:
        """A minimal custom config should fill missing keys from defaults."""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = os.path.join(tmpdir, "test_config.yaml")
            with open(config_path, "w") as f:
                yaml.dump(
                    {"pipeline": {"min_valid_variants": 15}},
                    f,
                )
            config = load_config(config_path)
            assert config["pipeline"]["min_valid_variants"] == 15
            # Default should be filled in
            assert config["pipeline"]["identity_check_threshold"] == 0.48
            assert config["pipeline"]["random_seed"] == 42


# =========================================================================
# Audit Logger Tests
# =========================================================================


class TestAuditLogger:
    """Test DPDP-compliant audit logging."""

    def test_writes_jsonl_format(self) -> None:
        """Each entry should be a valid JSON line."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "audit.jsonl")
            with AuditLogger(log_path) as audit:
                audit.log_enrollment_start("STU001", "abc123hash")
                audit.log_enrollment_complete("STU001", 25, 20, 5, 0.65)

            with open(log_path) as f:
                lines = f.readlines()
            assert len(lines) == 2
            for line in lines:
                entry = json.loads(line)
                assert "event" in entry
                assert "timestamp" in entry

    def test_student_id_is_hashed(self) -> None:
        """student_id should be SHA-256 hashed, not cleartext."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "audit.jsonl")
            with AuditLogger(log_path) as audit:
                audit.log_enrollment_start("STU001", "hash123")

            with open(log_path) as f:
                entry = json.loads(f.readline())

            # Should be SHA-256 hash (64 hex chars), not "STU001"
            assert entry["student_id_hash"] != "STU001"
            assert len(entry["student_id_hash"]) == 64

    def test_no_pii_in_log(self) -> None:
        """No names or image data should appear in audit log."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "audit.jsonl")
            with AuditLogger(log_path) as audit:
                audit.log_enrollment_start("STU001", "hash")
                audit.log_enrollment_complete("STU001", 25, 20, 5, 0.65)
                audit.log_enrollment_failed("STU001", "no_face_detected")

            with open(log_path) as f:
                content = f.read()

            # Raw student ID and name should NOT appear
            assert "STU001" not in content

    def test_batch_summary_has_all_fields(self) -> None:
        """Batch summary should include all aggregate metrics."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "audit.jsonl")
            with AuditLogger(log_path) as audit:
                audit.log_batch_summary(
                    total_students=100,
                    enrolled=95,
                    failed=5,
                    low_variant=3,
                    total_variants_accepted=2500,
                    total_variants_rejected=200,
                    duration_seconds=3600.0,
                )

            with open(log_path) as f:
                entry = json.loads(f.readline())

            assert entry["event"] == "batch_summary"
            assert entry["total_students"] == 100
            assert entry["enrolled"] == 95


# =========================================================================
# Checkpoint Manager Tests
# =========================================================================


class TestCheckpointManager:
    """Test checkpoint save/load/resume."""

    def test_should_checkpoint_at_interval(self) -> None:
        """should_checkpoint returns True at multiples of checkpoint_every."""
        with tempfile.TemporaryDirectory() as tmpdir:
            mgr = CheckpointManager(tmpdir, checkpoint_every=100)
            assert not mgr.should_checkpoint(0)
            assert not mgr.should_checkpoint(50)
            assert mgr.should_checkpoint(100)
            assert not mgr.should_checkpoint(150)
            assert mgr.should_checkpoint(200)

    def test_save_and_load_roundtrip(self) -> None:
        """Saved checkpoint should be loadable with same data."""
        import faiss

        with tempfile.TemporaryDirectory() as tmpdir:
            mgr = CheckpointManager(tmpdir, checkpoint_every=10)

            # Create test data
            index = faiss.IndexFlatIP(512)
            emb = np.random.randn(512).astype(np.float32)
            emb /= np.linalg.norm(emb)
            index.add(emb.reshape(1, -1))

            student_map = {"0": {"student_id": "STU001", "name": "Test"}}
            stats = {"enrolled": 1, "total": 1}

            # Save
            mgr.save_checkpoint(0, index, student_map, stats)

            # Load
            result = mgr.load_checkpoint()
            assert result is not None

            loaded_idx, loaded_index, loaded_map, loaded_stats = result
            assert loaded_idx == 0
            assert loaded_index.ntotal == 1
            assert loaded_map["0"]["student_id"] == "STU001"
            assert loaded_stats["enrolled"] == 1

    def test_no_checkpoint_returns_none(self) -> None:
        """load_checkpoint returns None when no checkpoint exists."""
        with tempfile.TemporaryDirectory() as tmpdir:
            mgr = CheckpointManager(tmpdir)
            assert mgr.load_checkpoint() is None

    def test_clear_checkpoint_removes_files(self) -> None:
        """clear_checkpoint should remove all checkpoint files."""
        import faiss

        with tempfile.TemporaryDirectory() as tmpdir:
            mgr = CheckpointManager(tmpdir)
            index = faiss.IndexFlatIP(512)
            mgr.save_checkpoint(0, index, {}, {})

            # Verify files exist
            cp_dir = os.path.join(tmpdir, "checkpoints")
            assert os.path.isdir(cp_dir)

            # Clear
            mgr.clear_checkpoint()
            assert mgr.load_checkpoint() is None
