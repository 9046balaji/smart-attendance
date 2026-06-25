"""
Shared pytest fixtures for the SmartClass EAP test suite.

Provides:
    synthetic_face_112  — deterministic 112x112 uint8 BGR face (no real PII)
    synthetic_face_flat — same as above but flat (1D) for shape checks
    tmp_config          — minimal valid configuration dict
"""

import os

os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import numpy as np
import pytest


@pytest.fixture(scope="session")
def synthetic_face_112() -> np.ndarray:
    """Deterministic 112x112 BGR uint8 synthetic face crop (no PII).

    Uses a fixed random seed so tests are reproducible across runs.
    Returned array is writable (C-contiguous, uint8, shape=(112, 112, 3)).
    """
    rng = np.random.RandomState(42)
    return rng.randint(0, 256, (112, 112, 3), dtype=np.uint8)


@pytest.fixture(scope="session")
def synthetic_face_64() -> np.ndarray:
    """Small 64x64 BGR face for shape-mismatch tests."""
    rng = np.random.RandomState(7)
    return rng.randint(0, 256, (64, 64, 3), dtype=np.uint8)


@pytest.fixture(scope="session")
def tmp_config(tmp_path_factory) -> dict:
    """Minimal valid configuration dict for testing without real model files.

    Tier-2 and Tier-3 are disabled; Tier-1 defaults are preserved.
    Model paths point to non-existent files so components that load lazily
    (e.g. FaceSwapper) fail gracefully rather than raising at import time.
    """
    tmp = tmp_path_factory.mktemp("config")
    audit_path = str(tmp / "audit.log")

    return {
        "pipeline": {
            "enable_tier2":             False,
            "enable_tier3":             False,
            "use_gpu":                  False,
            "random_seed":              42,
            "checkpoint_every":         50,
            "min_valid_variants":       5,
            "identity_check_threshold": 0.35,
        },
        "models": {
            "detector":   "models/scrfd_2.5g_bnkps.onnx",
            "recognizer": "models/w600k_mbf.onnx",
        },
        "tier1": {
            "brightness_range": [0.7, 1.3],
            "contrast_range":   [0.8, 1.2],
            "num_variants":     10,
        },
        "tier2": {},
        "tier3": {},
        "compositor": {"enabled": False},
        "database":   {"url": ""},
        "logging": {
            "log_level":      "WARNING",
            "audit_log_path": audit_path,
        },
    }
