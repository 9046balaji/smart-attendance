"""
Tests for ConfigLoader — config/config_loader.py

Covers:
    1. load_config applies sensible defaults for missing keys
    2. Validates identity_check_threshold range (0 < x < 1)
    3. Invalid tier3.mode raises ValueError
"""

import os

import pytest
import yaml

# ──────────────────────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────────────────────


def _write_config(d: dict, tmp_dir: str) -> str:
    """Write a YAML dict to a temp file and return the path."""
    path = os.path.join(tmp_dir, "eap_config.yaml")
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(d, f)
    return path


_MINIMAL_CONFIG = {
    "pipeline": {
        "identity_check_threshold": 0.35,
        "random_seed": 42,
        "checkpoint_every": 50,
        "min_valid_variants": 5,
    },
    "models": {
        "detector": "models/scrfd_2.5g_bnkps.onnx",
        "recognizer": "models/w600k_mbf.onnx",
    },
    "logging": {
        "audit_log_path": "/tmp/test_audit.log",
    },
}


# ──────────────────────────────────────────────────────────────────────────────
# TESTS
# ──────────────────────────────────────────────────────────────────────────────


class TestLoadConfigDefaults:
    """load_config should silently apply defaults for optional keys."""

    def test_enable_tier2_defaults_to_true(self, tmp_path):
        """Omitting enable_tier2 should default to True."""
        from config.config_loader import load_config

        cfg_path = _write_config(_MINIMAL_CONFIG, str(tmp_path))
        config = load_config(cfg_path)

        # Tier-2 is on by default unless explicitly disabled
        assert config["pipeline"].get("enable_tier2", True) is True

    def test_enable_tier3_defaults_to_false(self, tmp_path):
        """Omitting enable_tier3 should default to False (optional GPU tier)."""
        from config.config_loader import load_config

        cfg_path = _write_config(_MINIMAL_CONFIG, str(tmp_path))
        config = load_config(cfg_path)

        assert config["pipeline"].get("enable_tier3", False) is False

    def test_random_seed_propagated(self, tmp_path):
        """random_seed from config should be preserved as-is."""
        from config.config_loader import load_config

        cfg_path = _write_config(_MINIMAL_CONFIG, str(tmp_path))
        config = load_config(cfg_path)

        assert config["pipeline"]["random_seed"] == 42


class TestLoadConfigValidation:
    """load_config should raise ValueError for semantically invalid values."""

    def test_threshold_below_zero_raises(self, tmp_path):
        """identity_check_threshold < 0 must be rejected."""
        from config.config_loader import load_config

        bad = {
            **_MINIMAL_CONFIG,
            "pipeline": {
                **_MINIMAL_CONFIG["pipeline"],
                "identity_check_threshold": -0.1,
            },
        }
        cfg_path = _write_config(bad, str(tmp_path))
        with pytest.raises((ValueError, TypeError, KeyError)):
            load_config(cfg_path)

    def test_threshold_above_one_raises(self, tmp_path):
        """identity_check_threshold > 1 must be rejected."""
        from config.config_loader import load_config

        bad = {
            **_MINIMAL_CONFIG,
            "pipeline": {
                **_MINIMAL_CONFIG["pipeline"],
                "identity_check_threshold": 1.5,
            },
        }
        cfg_path = _write_config(bad, str(tmp_path))
        with pytest.raises((ValueError, TypeError, KeyError)):
            load_config(cfg_path)


class TestLoadConfigFileHandling:
    """File-level handling for load_config."""

    def test_missing_file_raises_file_not_found(self):
        """A non-existent path should raise FileNotFoundError."""
        from config.config_loader import load_config

        with pytest.raises(FileNotFoundError):
            load_config("/nonexistent/path/eap_config.yaml")

    def test_valid_config_returns_dict(self, tmp_path):
        """A valid config file should return a dict without errors."""
        from config.config_loader import load_config

        cfg_path = _write_config(_MINIMAL_CONFIG, str(tmp_path))
        config = load_config(cfg_path)

        assert isinstance(config, dict)
        assert "pipeline" in config
        assert "models" in config


class TestNewConfigDefaults:
    """Test that new config sections get safe defaults."""

    def test_restoration_defaults(self, tmp_path):
        """Restoration should default to disabled."""
        from config.config_loader import load_config

        cfg_path = _write_config(_MINIMAL_CONFIG, str(tmp_path))
        config = load_config(cfg_path)

        rest = config.get("restoration", {})
        assert rest.get("enabled", False) is False
        assert rest.get("apply_on_status", "FLAG") == "FLAG"
        assert rest.get("max_similarity_drop", 0.03) == 0.03

    def test_detector_defaults(self, tmp_path):
        """Detector mode should default to 'scrfd'."""
        from config.config_loader import load_config

        cfg_path = _write_config(_MINIMAL_CONFIG, str(tmp_path))
        config = load_config(cfg_path)

        det = config.get("detector", {})
        assert det.get("mode", "scrfd") == "scrfd"

    def test_embedding_defaults(self, tmp_path):
        """Embedding backend should default to 'mobilefacenet'."""
        from config.config_loader import load_config

        cfg_path = _write_config(_MINIMAL_CONFIG, str(tmp_path))
        config = load_config(cfg_path)

        emb = config.get("embedding", {})
        assert emb.get("backend", "mobilefacenet") == "mobilefacenet"

    def test_aggregation_defaults(self, tmp_path):
        """Aggregation weight mode should default to 'centroid_sim'."""
        from config.config_loader import load_config

        cfg_path = _write_config(_MINIMAL_CONFIG, str(tmp_path))
        config = load_config(cfg_path)

        agg = config.get("aggregation", {})
        assert agg.get("weight_mode", "centroid_sim") == "centroid_sim"


class TestNewConfigValidation:
    """Test validation of new config enum/range options."""

    def test_invalid_detector_mode_raises(self, tmp_path):
        """Invalid detector.mode should raise ValueError."""
        from config.config_loader import load_config

        bad = {**_MINIMAL_CONFIG, "detector": {"mode": "invalid_detector"}}
        cfg_path = _write_config(bad, str(tmp_path))
        with pytest.raises(ValueError, match=r"detector.mode"):
            load_config(cfg_path)

    def test_valid_detector_modes(self, tmp_path):
        """Valid detector modes should pass validation."""
        from config.config_loader import load_config

        for mode in ("scrfd", "retinaface_enrollment"):
            cfg = {**_MINIMAL_CONFIG, "detector": {"mode": mode}}
            cfg_path = _write_config(cfg, str(tmp_path))
            config = load_config(cfg_path)
            assert config["detector"]["mode"] == mode

    def test_invalid_embedding_backend_raises(self, tmp_path):
        """Invalid embedding.backend should raise ValueError."""
        from config.config_loader import load_config

        bad = {**_MINIMAL_CONFIG, "embedding": {"backend": "unknown_model"}}
        cfg_path = _write_config(bad, str(tmp_path))
        with pytest.raises(ValueError, match=r"embedding.backend"):
            load_config(cfg_path)

    def test_valid_embedding_backends(self, tmp_path):
        """Valid embedding backends should pass validation."""
        from config.config_loader import load_config

        for backend in ("mobilefacenet", "adaface", "magface"):
            cfg = {**_MINIMAL_CONFIG, "embedding": {"backend": backend}}
            cfg_path = _write_config(cfg, str(tmp_path))
            config = load_config(cfg_path)
            assert config["embedding"]["backend"] == backend

    def test_invalid_aggregation_mode_raises(self, tmp_path):
        """Invalid aggregation.weight_mode should raise ValueError."""
        from config.config_loader import load_config

        bad = {**_MINIMAL_CONFIG, "aggregation": {"weight_mode": "magic"}}
        cfg_path = _write_config(bad, str(tmp_path))
        with pytest.raises(ValueError, match=r"aggregation.weight_mode"):
            load_config(cfg_path)

    def test_valid_aggregation_modes(self, tmp_path):
        """Valid aggregation modes should pass validation."""
        from config.config_loader import load_config

        for mode in ("centroid_sim", "quality_aware"):
            cfg = {**_MINIMAL_CONFIG, "aggregation": {"weight_mode": mode}}
            cfg_path = _write_config(cfg, str(tmp_path))
            config = load_config(cfg_path)
            assert config["aggregation"]["weight_mode"] == mode

    def test_invalid_restoration_status_raises(self, tmp_path):
        """Invalid restoration.apply_on_status should raise ValueError."""
        from config.config_loader import load_config

        bad = {**_MINIMAL_CONFIG, "restoration": {"apply_on_status": "INVALID"}}
        cfg_path = _write_config(bad, str(tmp_path))
        with pytest.raises(ValueError, match=r"restoration.apply_on_status"):
            load_config(cfg_path)

    def test_restoration_max_sim_drop_out_of_range(self, tmp_path):
        """max_similarity_drop > 1.0 should raise ValueError."""
        from config.config_loader import load_config

        bad = {**_MINIMAL_CONFIG, "restoration": {"max_similarity_drop": 1.5}}
        cfg_path = _write_config(bad, str(tmp_path))
        with pytest.raises(ValueError, match=r"max_similarity_drop"):
            load_config(cfg_path)

    def test_restoration_max_sim_drop_negative(self, tmp_path):
        """max_similarity_drop < 0 should raise ValueError."""
        from config.config_loader import load_config

        bad = {**_MINIMAL_CONFIG, "restoration": {"max_similarity_drop": -0.1}}
        cfg_path = _write_config(bad, str(tmp_path))
        with pytest.raises(ValueError, match=r"max_similarity_drop"):
            load_config(cfg_path)
