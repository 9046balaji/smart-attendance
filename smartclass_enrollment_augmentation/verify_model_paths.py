"""
SmartClass EAP — Model Path Verifier

Checks all model paths required by the current configuration and runtime modules.

Usage:
    python verify_model_paths.py
    python verify_model_paths.py --config config/eap_config.yaml
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import sys
from typing import List, Tuple

from config.config_loader import load_config


def _check_path(label: str, path: str, expect_dir: bool = False) -> Tuple[bool, str]:
    ok = os.path.isdir(path) if expect_dir else os.path.isfile(path)
    kind = "dir" if expect_dir else "file"
    msg = f"{label:<30s} [{kind}] -> {path}"
    return ok, msg


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify SmartClass EAP model paths")
    parser.add_argument("--config", default="config/eap_config.yaml", help="Path to EAP config")
    args = parser.parse_args()

    try:
        cfg = load_config(args.config)
    except Exception as e:
        print(f"[ERROR] Config load failed: {e}")
        raise SystemExit(2)

    project_root = os.path.dirname(os.path.abspath(__file__))

    checks: List[Tuple[bool, str]] = []
    checks.append(_check_path("detector", cfg["models"]["detector"]))
    checks.append(_check_path("recognizer", cfg["models"]["recognizer"]))

    # Runtime dependencies used by FaceSwapper and Tier-2.
    checks.append(_check_path("inswapper", os.path.join(project_root, "models", "inswapper_128.onnx")))
    checks.append(_check_path("buffalo_m pack", os.path.join(project_root, "models", "buffalo_m"), expect_dir=True))
    checks.append(_check_path("face_landmarker", os.path.join(project_root, "models", "face_landmarker.task")))

    # Optional CVLFace locations.
    cvlface_dir = cfg.get("cvlface", {}).get("model_cache_dir", "./models/cvlface/")
    if not os.path.isabs(cvlface_dir):
        cvlface_dir = os.path.join(project_root, cvlface_dir)
    checks.append(_check_path("cvlface config path (optional)", cvlface_dir, expect_dir=True))

    # Common local bundled location (used only if config path points to it).
    bundled_cvlface = os.path.join(project_root, "models", "cvlface_adaface_vit_base_kprpe_webface12m")
    checks.append(_check_path("cvlface bundled path (optional)", bundled_cvlface, expect_dir=True))

    print("=" * 80)
    print("SmartClass EAP Model Path Verification")
    print("=" * 80)

    failed_required = 0
    for ok, msg in checks:
        required = "optional" not in msg
        state = "OK" if ok else ("MISSING (optional)" if not required else "MISSING")
        print(f"[{state:<18s}] {msg}")
        if required and not ok:
            failed_required += 1

    print("=" * 80)
    if failed_required:
        print(f"[RESULT] FAILED: {failed_required} required model path(s) missing.")
        print("Run: python download_models.py")
        raise SystemExit(1)

    torch_ok = importlib.util.find_spec("torch") is not None
    transformers_ok = importlib.util.find_spec("transformers") is not None
    pil_ok = importlib.util.find_spec("PIL") is not None
    print(
        "[INFO] CVLFace optional deps: "
        f"torch={'OK' if torch_ok else 'MISSING'}, "
        f"transformers={'OK' if transformers_ok else 'MISSING'}, "
        f"PIL={'OK' if pil_ok else 'MISSING'}"
    )

    print("[RESULT] PASSED: required model paths are correctly resolved.")


if __name__ == "__main__":
    main()
