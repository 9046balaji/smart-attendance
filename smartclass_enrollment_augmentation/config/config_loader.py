"""
SmartClass EAP — Configuration Loader

Loads eap_config.yaml with validation and sensible defaults.
"""

import logging
import os
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

# Default values applied when keys are missing from the YAML
_DEFAULTS: dict[str, Any] = {
    "pipeline": {
        "enable_tier2": True,
        "enable_tier3": False,
        "min_valid_variants": 10,
        "identity_check_threshold": 0.48,  # P0-1: FAR=10^-5 calibrated value (was 0.35)
        "random_seed": 42,
        "checkpoint_every": 500,
        "use_gpu": False,
    },
    "models": {
        "detector": "models/scrfd_2.5g_bnkps.onnx",
        "recognizer": "models/w600k_mbf.onnx",
    },
    "tier1": {
        "brightness_up_gamma": 1.4,
        "brightness_down_gamma": 0.7,
        "rotate_left_deg": -15.0,
        "rotate_right_deg": 15.0,
        "gaussian_noise_sigma": 10.0,
        "jpeg_compress_quality": 60,
        "clahe_clip_limit": 3.0,
        "clahe_grid_size": [8, 8],
        "blur_kernel_size": 3,
        "blur_sigma": 1.0,
    },
    "tier2": {
        "yaw_soft_deg": 20.0,
        "yaw_hard_deg": 35.0,
        "pitch_deg": 15.0,
        "roll_deg": 10.0,
        "illum_bright": 1.35,
        "illum_dark": 0.55,
        "occlusion_top_ratio": 0.20,
        "occlusion_side_ratio": 0.30,
        "distance_far_scale": 0.5,
        "distance_close_scale": 1.3,
        "glasses_library": "assets/glasses_library/",
    },
    "tier3": {
        "api_key": "",
        "num_variants": 8,
        "steps": 4,
        "seed": 42,
        "width": 512,
        "height": 512,
        "mode": "img2img",
        "strength": 0.60,
        "timeout_s": 45,
        "retry_count": 2,
        "retry_delay_s": 3.0,
    },
    "cvlface": {
        "enabled": False,
        "model_cache_dir": "./models/cvlface/",
        "threshold": 0.40,  # P0-1: Raised to match primary validator (was 0.25)
    },
    "restoration": {
        "enabled": False,
        "model_path": "",
        "apply_on_status": "FLAG",
        "max_similarity_drop": 0.03,
        "fidelity_weight": 0.7,
        "device": "cpu",
    },
    "detector": {
        "mode": "scrfd",
    },
    "embedding": {
        "backend": "mobilefacenet",
    },
    "aggregation": {
        "weight_mode": "centroid_sim",
    },
    "output": {
        "bundle_dir": "./faiss_bundle/",
    },
    "database": {
        "url": "",
    },
    "logging": {
        "log_level": "INFO",
        "audit_log_path": "./faiss_bundle/audit_log.jsonl",
    },
    "compositor": {
        "enabled": False,
        "reference_dir": "",
        "blend_mode": "poisson",
        "max_variants": 3,
    },
    "sub_center": {  # P0-2: K-Means sub-center configuration
        "enabled": True,
        "k": 3,
        "kmeans_algorithm": "spherical",
        "max_iterations": 20,
        "random_state": 42,
    },
    "hnsw": {  # P0-3: HNSW index configuration
        "enabled": True,
        "M": 32,
        "efConstruction": 200,
        "efSearch": 64,
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge override dict into base dict.

    Args:
        base: Default configuration dictionary.
        override: User-provided configuration that takes precedence.

    Returns:
        Merged dictionary with override values taking precedence.
    """
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _validate_config(config: dict) -> None:
    """Validate configuration values, raising ValueError on invalid entries.

    Args:
        config: Merged configuration dictionary.

    Raises:
        ValueError: If any configuration value is out of acceptable range.
    """
    pipeline = config["pipeline"]

    if not 0.0 < pipeline["identity_check_threshold"] < 1.0:
        raise ValueError(
            f"identity_check_threshold must be in (0, 1), "
            f"got {pipeline['identity_check_threshold']}"
        )
    
    # P0-1: Warn if threshold is too low for production (< 0.48)
    if pipeline["identity_check_threshold"] < 0.48:
        logger.warning(
            "⚠️  CRITICAL: identity_check_threshold=%.2f is below FAR=10^-5 calibration (0.48). "
            "This allows profile faces (±70° yaw) to fail their own identity check. "
            "Recommend updating to >=0.48 for production deployment.",
            pipeline["identity_check_threshold"]
        )

    if pipeline["min_valid_variants"] < 1:
        raise ValueError(
            f"min_valid_variants must be >= 1, got {pipeline['min_valid_variants']}"
        )

    if pipeline["checkpoint_every"] < 1:
        raise ValueError(
            f"checkpoint_every must be >= 1, got {pipeline['checkpoint_every']}"
        )

    if pipeline["random_seed"] < 0:
        raise ValueError(f"random_seed must be >= 0, got {pipeline['random_seed']}")

    tier1 = config["tier1"]
    if tier1["brightness_up_gamma"] <= 0 or tier1["brightness_down_gamma"] <= 0:
        raise ValueError("Gamma values must be positive")

    if not 1 <= tier1["jpeg_compress_quality"] <= 100:
        raise ValueError(
            f"jpeg_compress_quality must be in [1, 100], "
            f"got {tier1['jpeg_compress_quality']}"
        )

    tier3 = config["tier3"]
    if tier3["mode"] not in ("img2img", "t2i"):
        raise ValueError(
            f"tier3.mode must be 'img2img' or 't2i', got {tier3['mode']}"
        )

    if tier3["num_variants"] < 1:
        raise ValueError(f"tier3.num_variants must be >= 1, got {tier3['num_variants']}")

    if not 0.0 <= tier3["strength"] <= 1.0:
        raise ValueError(f"tier3.strength must be in [0, 1], got {tier3['strength']}")

    if tier3["steps"] < 1:
        raise ValueError(f"tier3.steps must be >= 1, got {tier3['steps']}")

    if tier3["width"] < 64 or tier3["height"] < 64:
        raise ValueError(
            f"tier3.width and tier3.height must be >= 64, got "
            f"({tier3['width']}, {tier3['height']})"
        )

    if tier3["timeout_s"] < 1:
        raise ValueError(f"tier3.timeout_s must be >= 1, got {tier3['timeout_s']}")

    if tier3["retry_count"] < 0:
        raise ValueError(f"tier3.retry_count must be >= 0, got {tier3['retry_count']}")

    if tier3["retry_delay_s"] < 0:
        raise ValueError(
            f"tier3.retry_delay_s must be >= 0, got {tier3['retry_delay_s']}"
        )

    # --- Restoration validation ---
    restoration = config.get("restoration", {})
    valid_restore_statuses = ("FLAG", "REJECT", "PASS")
    apply_status = restoration.get("apply_on_status", "FLAG")
    if apply_status not in valid_restore_statuses:
        raise ValueError(
            f"restoration.apply_on_status must be one of {valid_restore_statuses}, "
            f"got '{apply_status}'"
        )
    max_sim_drop = restoration.get("max_similarity_drop", 0.03)
    if not 0.0 <= max_sim_drop <= 1.0:
        raise ValueError(
            f"restoration.max_similarity_drop must be in [0, 1], got {max_sim_drop}"
        )
    fidelity_weight = restoration.get("fidelity_weight", 0.7)
    if not 0.0 <= fidelity_weight <= 1.0:
        raise ValueError(
            f"restoration.fidelity_weight must be in [0, 1], got {fidelity_weight}"
        )
    device = restoration.get("device", "cpu")
    if device not in ("cpu", "cuda"):
        raise ValueError(
            f"restoration.device must be 'cpu' or 'cuda', got '{device}'"
        )

    # --- Detector mode validation ---
    detector = config.get("detector", {})
    valid_detector_modes = ("scrfd", "retinaface_enrollment")
    det_mode = detector.get("mode", "scrfd")
    if det_mode not in valid_detector_modes:
        raise ValueError(
            f"detector.mode must be one of {valid_detector_modes}, got '{det_mode}'"
        )

    # --- Embedding backend validation ---
    embedding = config.get("embedding", {})
    valid_backends = ("mobilefacenet", "adaface", "magface")
    backend = embedding.get("backend", "mobilefacenet")
    if backend not in valid_backends:
        raise ValueError(
            f"embedding.backend must be one of {valid_backends}, got '{backend}'"
        )

    # --- Aggregation weight mode validation ---
    aggregation = config.get("aggregation", {})
    valid_weight_modes = ("centroid_sim", "quality_aware")
    weight_mode = aggregation.get("weight_mode", "centroid_sim")
    if weight_mode not in valid_weight_modes:
        raise ValueError(
            f"aggregation.weight_mode must be one of {valid_weight_modes}, "
            f"got '{weight_mode}'"
        )
    
    # --- Sub-center configuration validation (P0-2) ---
    sub_center = config.get("sub_center", {})
    if sub_center.get("enabled", True):
        k = sub_center.get("k", 3)
        if not isinstance(k, int) or k < 1:
            raise ValueError(f"sub_center.k must be an integer >= 1, got {k}")
        if k > 10:
            logger.warning(
                "sub_center.k=%d is unusually high (typical: 3). "
                "This will increase FAISS bundle size by %d× and search time.",
                k, k,
            )
        max_iter = sub_center.get("max_iterations", 20)
        if not isinstance(max_iter, int) or max_iter < 1:
            raise ValueError(
                f"sub_center.max_iterations must be an integer >= 1, got {max_iter}"
            )

    # --- HNSW index configuration validation (P0-3) ---
    hnsw = config.get("hnsw", {})
    if hnsw.get("enabled", True):
        m_val = hnsw.get("M", 32)
        if not isinstance(m_val, int) or m_val < 2:
            raise ValueError(f"hnsw.M must be an integer >= 2, got {m_val}")
        if m_val > 128:
            logger.warning(
                "hnsw.M=%d is unusually high (typical: 16–64). "
                "This increases RAM usage significantly.", m_val,
            )
        ef_construction = hnsw.get("efConstruction", 200)
        if not isinstance(ef_construction, int) or ef_construction < 1:
            raise ValueError(
                f"hnsw.efConstruction must be an integer >= 1, got {ef_construction}"
            )
        ef_search = hnsw.get("efSearch", 64)
        if not isinstance(ef_search, int) or ef_search < 1:
            raise ValueError(
                f"hnsw.efSearch must be an integer >= 1, got {ef_search}"
            )


def _resolve_project_root(config_path: str) -> str:
    """Resolve project root with environment and Colab-aware fallbacks.

    Priority:
    1. EAP_PROJECT_ROOT (explicit override)
    2. Parent of config directory
    3. Colab common path fallback if present
    """
    env_root = os.environ.get("EAP_PROJECT_ROOT", "").strip()
    if env_root:
        return os.path.abspath(env_root)

    inferred_root = os.path.dirname(os.path.dirname(config_path))
    if os.path.isdir(inferred_root):
        return inferred_root

    # Colab fallback for cases where config is copied/executed from another path.
    colab_default = "/content/smart_attendance/smartclass_enrollment_augmentation"
    if os.path.isdir(colab_default):
        return colab_default

    return inferred_root


def load_config(config_path: str) -> dict:
    """Load and validate EAP configuration from a YAML file.

    Merges user config with defaults so missing keys are filled in.
    Resolves relative model paths against the config file's directory.

    Args:
        config_path: Absolute or relative path to eap_config.yaml.

    Returns:
        Validated configuration dictionary with all keys populated.

    Raises:
        FileNotFoundError: If config_path does not exist.
        yaml.YAMLError: If the file is not valid YAML.
        ValueError: If any configuration value is invalid.
    """
    config_path = str(Path(config_path).resolve())

    if not os.path.isfile(config_path):
        raise FileNotFoundError(f"Config file not found: {config_path}")

    try:
        with open(config_path, "r", encoding="utf-8") as f:
            user_config = yaml.safe_load(f) or {}
    except yaml.YAMLError as e:
        raise yaml.YAMLError(f"Failed to parse config file {config_path}: {e}") from e

    # Merge user config over defaults
    config = _deep_merge(_DEFAULTS, user_config)

    # Resolve relative paths against project root (parent of config directory)
    # This is because eap_config.yaml lives in eap/config/ but paths like
    # "models/scrfd_2.5g_bnkps.onnx" are relative to the eap/ root.
    project_root = _resolve_project_root(config_path)
    for key in ("detector", "recognizer"):
        model_path = config["models"][key]
        if not os.path.isabs(model_path):
            config["models"][key] = os.path.join(project_root, model_path)

    # Resolve glasses library path
    glasses_path = config["tier2"]["glasses_library"]
    if not os.path.isabs(glasses_path):
        config["tier2"]["glasses_library"] = os.path.join(project_root, glasses_path)

    # Resolve output/logging paths
    for section, key in [("output", "bundle_dir"), ("logging", "audit_log_path")]:
        path = config[section][key]
        if not os.path.isabs(path):
            config[section][key] = os.path.join(project_root, path)

    _validate_config(config)

    return config
