"""
SmartClass EAP — Model Path Verifier
Checks that all configured models and required files exist on disk.
"""

import argparse
import os
import sys

from config.config_loader import load_config


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify configured model paths exist.")
    parser.add_argument(
        "--config",
        default="config/eap_config.yaml",
        help="Path to configuration file",
    )
    args = parser.parse_args()

    print(f"Loading config from {args.config}...")
    try:
        config = load_config(args.config)
    except Exception as e:
        print(f"Failed to load/validate config: {e}")
        sys.exit(1)

    errors = []

    # 1. Detector
    det_path = config.get("models", {}).get("detector")
    if not det_path:
        errors.append("models.detector not specified in config")
    elif not os.path.isfile(det_path):
        errors.append(f"Detector model file not found: {det_path}")
    else:
        print(f"[OK] Detector found: {det_path}")

    # 2. Recognizer
    rec_path = config.get("models", {}).get("recognizer")
    if not rec_path:
        errors.append("models.recognizer not specified in config")
    elif not os.path.isfile(rec_path):
        errors.append(f"Recognizer model file not found: {rec_path}")
    else:
        print(f"[OK] Recognizer found: {rec_path}")

    # 3. Glasses library directory
    glasses_dir = config.get("tier2", {}).get("glasses_library")
    if glasses_dir and not os.path.isdir(glasses_dir):
        errors.append(f"Glasses library directory not found: {glasses_dir}")
    else:
        print(f"[OK] Glasses library found: {glasses_dir}")

    # 4. Restoration model (if enabled)
    restoration = config.get("restoration", {})
    if restoration.get("enabled"):
        rest_path = restoration.get("model_path")
        if not rest_path:
            errors.append("restoration.model_path not specified although enabled")
        elif not os.path.isfile(rest_path):
            errors.append(f"Restoration model file not found: {rest_path}")
        else:
            print(f"[OK] Restoration model found: {rest_path}")

    # 5. CVLFace model (if enabled or required)
    cvlface = config.get("cvlface", {})
    if cvlface.get("enabled") or cvlface.get("required"):
        cvl_dir = cvlface.get("model_cache_dir")
        if not cvl_dir:
            errors.append("cvlface.model_cache_dir not specified")
        elif not os.path.isdir(cvl_dir):
            errors.append(f"CVLFace model cache directory not found: {cvl_dir}")
        else:
            print(f"[OK] CVLFace model cache directory found: {cvl_dir}")

    if errors:
        print("\nModel verification failed with the following errors:")
        for err in errors:
            print(f" - {err}")
        sys.exit(1)

    print("\n[SUCCESS] All configured model paths verified and present.")
    sys.exit(0)


if __name__ == "__main__":
    main()
