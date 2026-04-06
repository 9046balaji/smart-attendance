"""
SmartClass Enrollment Augmentation Pipeline — CLI Entry Point

Usage:
    # Full batch enrollment
    python enroll.py --input students.csv --output ./faiss_bundle/

    # Full batch + Tier-3 generative augmentation (optional)
    python enroll.py --input students.csv --output ./faiss_bundle/ --tier3

    # Save every augmented variant image to disk for visual inspection
    python enroll.py --input students.csv --output ./faiss_bundle/ \\
                     --save-variants ./variants_output/

    # Resume from checkpoint after interruption
    python enroll.py --input students.csv --output ./faiss_bundle/ --resume

    # Disable Tier-2 pose synthesis (Tier-1 only, fastest)
    python enroll.py --input students.csv --output ./faiss_bundle/ --no-tier2 --no-tier3
"""

import argparse
import logging
import os
import sys

# Add parent directory to path so eap package is importable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _preload_dotenv(dotenv_path: str) -> None:
    """Load .env as early as possible (before heavy imports)."""
    if not os.path.isfile(dotenv_path):
        return
    try:
        with open(dotenv_path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        pass


_preload_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

from config.config_loader import load_config
from pipeline.orchestrator import EnrollmentOrchestrator


def _load_dotenv(dotenv_path: str) -> None:
    """Load simple KEY=VALUE pairs from a .env file into os.environ.

    Existing environment variables are preserved.
    """
    if not os.path.isfile(dotenv_path):
        return

    try:
        with open(dotenv_path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        # Ignore .env loading failures and continue with normal env handling.
        pass


def main() -> None:
    """CLI entry point for the Enrollment Augmentation Pipeline."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    _load_dotenv(os.path.join(script_dir, ".env"))

    output_default = os.getenv("EAP_OUTPUT_DIR", "./faiss_bundle/")
    save_variants_default = os.getenv("EAP_SAVE_VARIANTS_DIR")
    if save_variants_default is not None and not save_variants_default.strip():
        save_variants_default = None

    parser = argparse.ArgumentParser(
        description="SmartClass Enrollment Augmentation Pipeline (EAP)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Standard run
  python enroll.py --input students.csv --output ./faiss_bundle/

  # Save all variant images organised by student folder
  python enroll.py --input students.csv --output ./faiss_bundle/ \\
                   --save-variants ./variants_output/

    # Fast smoke test: Tier-1 only, no GPU required
  python enroll.py --input students.csv --output ./faiss_bundle/ \\
                   --no-tier2 --no-tier3 --save-variants ./variants_output/

    # Enable Tier-3 only when needed
    python enroll.py --input students.csv --output ./faiss_bundle/ --tier3
        """,
    )

    parser.add_argument(
        "--config",
        default=os.path.join(script_dir, "config", "eap_config.yaml"),
        help="Path to eap_config.yaml (default: config/eap_config.yaml)",
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to students.csv manifest file",
    )
    parser.add_argument(
        "--output",
        default=output_default,
        help="Output directory for FAISS bundle (default: ./faiss_bundle/)",
    )
    parser.add_argument(
        "--save-variants",
        metavar="DIR",
        default=save_variants_default,
        dest="save_variants",
        help=(
            "Save augmented variant images to DIR, one sub-folder per student. "
            "Folder names use the student's roll number and name, e.g. "
            "R042_Arun-Kumar/. Each folder contains accepted/ and a "
            "variants_manifest.txt with similarity scores. "
            "Useful for visual QA and debugging augmentation tiers. "
            "Example: --save-variants ./variants_output/"
        ),
    )
    parser.add_argument(
        "--no-tier2",
        action="store_true",
        help="Disable Tier-2 pose/geometry augmentation",
    )
    tier3_group = parser.add_mutually_exclusive_group()
    tier3_group.add_argument(
        "--tier3",
        action="store_true",
        help="Enable Tier-3 generative augmentation (optional, API key required)",
    )
    tier3_group.add_argument(
        "--no-tier3",
        action="store_true",
        help="Force-disable Tier-3 generative augmentation",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume from last checkpoint if one exists",
    )
    parser.add_argument(
        "--gpu",
        action="store_true",
        help="Use GPU for ONNX inference (CUDA required)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Random seed override (default: from config, typically 42)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default=None,
        help="Logging level override",
    )

    args = parser.parse_args()

    # Load configuration
    try:
        config = load_config(args.config)
    except (FileNotFoundError, ValueError) as e:
        print(f"[ERROR] Configuration error: {e}", file=sys.stderr)
        sys.exit(1)

    # Apply CLI overrides
    if args.no_tier2:
        config["pipeline"]["enable_tier2"] = False
    if args.tier3:
        config["pipeline"]["enable_tier3"] = True
    if args.no_tier3:
        config["pipeline"]["enable_tier3"] = False
    if args.gpu:
        config["pipeline"]["use_gpu"] = True
    if args.seed is not None:
        config["pipeline"]["random_seed"] = args.seed

    # Configure logging
    log_level = args.log_level or config["logging"].get("log_level", "INFO")
    logging.basicConfig(
        level=getattr(logging, log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Validate input file exists
    if not os.path.isfile(args.input):
        print(f"[ERROR] Input CSV not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    # Print run summary
    print("[EAP] SmartClass Enrollment Augmentation Pipeline")
    print(f"[EAP] Config  : {args.config}")
    print(f"[EAP] Input   : {args.input}")
    print(f"[EAP] Output  : {args.output}")
    print(f"[EAP] Tier-2  : {'enabled' if config['pipeline'].get('enable_tier2', True) else 'disabled'}")
    print(f"[EAP] Tier-3  : {'enabled' if config['pipeline'].get('enable_tier3', False) else 'disabled'}")
    print(f"[EAP] GPU     : {'enabled' if config['pipeline'].get('use_gpu', False) else 'disabled'}")
    print(f"[EAP] Seed    : {config['pipeline']['random_seed']}")
    if args.save_variants:
        print(f"[EAP] Variants: saving to {args.save_variants}")
        print(f"[EAP]           folder per student -> {{roll}}_{{name}}/accepted/")
    print()

    # Run pipeline
    try:
        orchestrator = EnrollmentOrchestrator(config)
        bundle_path = orchestrator.enroll_batch(
            csv_path=args.input,
            output_dir=args.output,
            resume=args.resume,
            save_variants_dir=args.save_variants,
        )
        print(f"[EAP] FAISS bundle ready at : {bundle_path}")
        if args.save_variants:
            print(f"[EAP] Variant images saved  : {os.path.abspath(args.save_variants)}")

    except KeyboardInterrupt:
        print("\n[EAP] Interrupted by user. Checkpoint may have been saved.")
        sys.exit(130)
    except Exception as e:
        logging.error("Pipeline failed: %s", e, exc_info=True)
        print(f"[ERROR] Pipeline failed: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
