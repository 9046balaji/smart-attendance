"""
SmartClass EAP — Colab GPU Setup Helper

Purpose:
- Detect if running in Google Colab
- Verify GPU/runtime capabilities
- Validate required model files
- Optionally write GPU settings into config/eap_config.yaml

Usage:
    python colab_gpu_setup.py
    python colab_gpu_setup.py --write-config
    python colab_gpu_setup.py --config config/eap_config.yaml --models-dir ./models
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import platform
import sys
from typing import Dict, Tuple

from config.config_loader import load_config


def _is_colab() -> bool:
    return "COLAB_RELEASE_TAG" in os.environ or "google.colab" in sys.modules


def _check_torch_gpu() -> Tuple[bool, str]:
    try:
        import torch
    except ImportError:
        return False, "torch not installed"

    if not torch.cuda.is_available():
        return False, "CUDA not available in torch"

    try:
        gpu_name = torch.cuda.get_device_name(0)
    except Exception:
        gpu_name = "unknown"
    return True, gpu_name


def _check_onnx_cuda_provider() -> Tuple[bool, str]:
    try:
        import onnxruntime as ort
    except ImportError:
        return False, "onnxruntime not installed"

    providers = ort.get_available_providers()
    if "CUDAExecutionProvider" in providers:
        return True, ", ".join(providers)
    return False, ", ".join(providers)


def _check_model_files(models_dir: str) -> Dict[str, bool]:
    required = {
        "SCRFD detector": os.path.join(models_dir, "scrfd_2.5g_bnkps.onnx"),
        "MobileFaceNet recognizer": os.path.join(models_dir, "w600k_mbf.onnx"),
        "inswapper": os.path.join(models_dir, "inswapper_128.onnx"),
        "MediaPipe landmarker": os.path.join(models_dir, "face_landmarker.task"),
        "buffalo_m pack": os.path.join(models_dir, "buffalo_m"),
    }
    return {name: os.path.exists(path) for name, path in required.items()}


def _check_cvlface_readiness(models_dir: str) -> Dict[str, bool]:
    cvlface_dir = os.path.join(models_dir, "cvlface_adaface_vit_base_kprpe_webface12m")
    return {
        "cvlface local folder": os.path.isdir(cvlface_dir),
        "torch installed": importlib.util.find_spec("torch") is not None,
        "transformers installed": importlib.util.find_spec("transformers") is not None,
        "PIL installed": importlib.util.find_spec("PIL") is not None,
    }


def _print_section(title: str) -> None:
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def _recommend_install_commands() -> None:
    _print_section("Recommended Colab Commands")
    print("Run these in a Colab notebook cell if dependencies/models are missing:")
    print("1. pip install -r requirements.txt")
    print("2. pip uninstall -y onnxruntime ; pip install onnxruntime-gpu==1.17.1")
    print("3. python download_models.py")
    print("4. pip install torch torchvision timm")


def _write_config_gpu(config_path: str, enable_gpu: bool) -> None:
    try:
        import yaml
    except ImportError:
        print("[WARN] pyyaml missing; cannot write config. Install PyYAML first.")
        return

    if not os.path.isfile(config_path):
        print(f"[WARN] Config file not found: {config_path}")
        return

    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    cfg.setdefault("pipeline", {})
    cfg["pipeline"]["use_gpu"] = bool(enable_gpu)

    with open(config_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, sort_keys=False)

    print(f"[OK] Updated {config_path}: pipeline.use_gpu={bool(enable_gpu)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="SmartClass EAP Colab GPU setup helper")
    parser.add_argument("--config", default="config/eap_config.yaml", help="Path to EAP config")
    parser.add_argument("--models-dir", default="models", help="Models directory")
    parser.add_argument(
        "--write-config",
        action="store_true",
        help="Write detected GPU decision into config.pipeline.use_gpu",
    )
    args = parser.parse_args()

    _print_section("Runtime")
    print(f"Platform: {platform.platform()}")
    print(f"Python  : {platform.python_version()}")
    print(f"Colab   : {_is_colab()}")
    print(f"CWD     : {os.getcwd()}")

    _print_section("GPU Checks")
    torch_ok, torch_msg = _check_torch_gpu()
    ort_ok, ort_msg = _check_onnx_cuda_provider()
    print(f"Torch CUDA          : {torch_ok} ({torch_msg})")
    print(f"ONNX CUDA Provider  : {ort_ok} ({ort_msg})")

    _print_section("Model File Checks")
    model_status = _check_model_files(args.models_dir)
    missing = []
    for name, ok in model_status.items():
        print(f"{name:24s}: {'OK' if ok else 'MISSING'}")
        if not ok:
            missing.append(name)

    _print_section("CVLFace Readiness (optional)")
    cvlface_status = _check_cvlface_readiness(args.models_dir)
    for name, ok in cvlface_status.items():
        print(f"{name:24s}: {'OK' if ok else 'MISSING'}")

    _print_section("Config Preview")
    try:
        cfg = load_config(args.config)
        print(f"Config loaded: {args.config}")
        print(f"pipeline.use_gpu: {cfg['pipeline'].get('use_gpu', False)}")
        print(f"models.detector : {cfg['models']['detector']}")
        print(f"models.recognizer: {cfg['models']['recognizer']}")
    except Exception as e:
        print(f"[WARN] Could not load config: {e}")

    if args.write_config:
        enable_gpu = torch_ok and ort_ok
        _write_config_gpu(args.config, enable_gpu)

    if missing or not ort_ok:
        _recommend_install_commands()

    if missing:
        print("\n[RESULT] Setup incomplete: missing model files detected.")
        raise SystemExit(1)

    print("\n[RESULT] Colab runtime check complete.")


if __name__ == "__main__":
    main()
