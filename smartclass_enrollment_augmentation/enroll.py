"""
SmartClass Enrollment Augmentation Pipeline — CLI Entry Point

Usage:
    # Full batch enrollment (default mode)
    python enroll.py --input students.csv --output ./faiss_bundle/

    # Incremental: only enroll students not yet in the Hub database
    python enroll.py --input students.csv --output ./faiss_bundle/ --mode incremental

    # Update a single student's photo (temporal face versioning)
    python enroll.py --input students.csv --output ./faiss_bundle/ \\
                     --mode update_student --student-id CS2026001 --session-version 2

    # Save every augmented variant image to disk for visual inspection
    python enroll.py --input students.csv --output ./faiss_bundle/ \\
                     --save-variants ./variants_output/

    # After enrollment, compile an edge bundle for a specific section
    python enroll.py --input students.csv --output ./faiss_bundle/ \\
                     --compile-edge --target 2026/CSE/CSE/A \\
                     --edge-output ./bundles/room_101/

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


def main() -> None:
    """CLI entry point for the Enrollment Augmentation Pipeline."""
    script_dir = os.path.dirname(os.path.abspath(__file__))

    output_default = os.getenv("EAP_OUTPUT_DIR", "./faiss_bundle/")
    save_variants_default = os.getenv("EAP_SAVE_VARIANTS_DIR")
    if save_variants_default is not None and not save_variants_default.strip():
        save_variants_default = None

    parser = argparse.ArgumentParser(
        description="SmartClass Enrollment Augmentation Pipeline (EAP)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Standard full batch
  python enroll.py --input students.csv --output ./faiss_bundle/

  # Incremental: only new students not yet in Hub DB
  python enroll.py --input students.csv --output ./faiss_bundle/ --mode incremental

  # Update a single student's appearance image
  python enroll.py --input all_students.csv --output ./faiss_bundle/ \\
                   --mode update_student --student-id CS2026001 --session-version 2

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

    # ── Core flags ───────────────────────────────────────────────────────────
    parser.add_argument(
        "--config",
        default=os.path.join(script_dir, "config", "eap_config.yaml"),
        help="Path to eap_config.yaml (default: config/eap_config.yaml)",
    )
    parser.add_argument(
        "--input",
        required=False,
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

    # ── Hub-and-Spoke mode flags ──────────────────────────────────────────────
    parser.add_argument(
        "--mode",
        choices=[
            "full",
            "incremental",
            "update_student",
            "move_student",
            "delete_student",
            "reactivate_student",
        ],
        default="full",
        help=(
            "Enrollment mode (default: full). "
            "'incremental': skip already-enrolled students in Hub DB. "
            "'update_student': re-enroll one student with a new photo "
            "(requires --student-id). "
            "'move_student': move student to --move-to section path. "
            "'delete_student': deactivate or hard-delete student. "
            "'reactivate_student': reactivate student record."
        ),
    )
    parser.add_argument(
        "--target",
        default=None,
        metavar="PATH",
        help=(
            "Hierarchy path for edge bundle compilation, e.g. '2026/CSE/CSE/A'. "
            "Accepts comma-separated targets for one-run multi-compile. "
            "Also used to filter logging output to a specific section. "
            "Required with --compile-edge for enrollment modes; lifecycle modes "
            "can auto-compile impacted targets when omitted."
        ),
    )
    parser.add_argument(
        "--student-id",
        default=None,
        dest="student_id",
        metavar="ID",
        help="Institution student ID — required for --mode update_student",
    )
    parser.add_argument(
        "--move-to",
        default=None,
        metavar="PATH",
        help="Target section path for --mode move_student (e.g. 2026/CSE/CSE/B)",
    )
    parser.add_argument(
        "--hard-delete",
        action="store_true",
        help="For --mode delete_student: permanently delete student + embeddings",
    )
    parser.add_argument(
        "--keep-embeddings-active",
        action="store_true",
        help="For soft delete: keep embeddings active (not recommended)",
    )
    parser.add_argument(
        "--reactivate-embeddings",
        action="store_true",
        help="For --mode reactivate_student: reactivate all embeddings too",
    )
    parser.add_argument(
        "--session-version",
        type=int,
        default=1,
        dest="session_version",
        metavar="N",
        help=(
            "Temporal session number for Hub dual-write (default: 1). "
            "Use 2 for a 6-month face update, 3 for following-year update, etc. "
            "Old sessions remain active (multi-session identity tracking)."
        ),
    )

    # ── Edge compilation flags ────────────────────────────────────────────────
    edge_group = parser.add_mutually_exclusive_group()
    edge_group.add_argument(
        "--compile-edge",
        action="store_true",
        default=False,
        dest="compile_edge",
        help=(
            "Compile a FAISS edge bundle from the Hub DB after enrollment. "
            "Supports comma-separated --target for one-run multi-compile."
        ),
    )
    edge_group.add_argument(
        "--no-compile-edge",
        action="store_false",
        dest="compile_edge",
        help="Skip edge bundle compilation after enrollment (default)",
    )
    parser.add_argument(
        "--edge-output",
        default=None,
        metavar="DIR",
        dest="edge_output",
        help="Output directory for compiled edge bundle (default: <output>/edge_bundle/)",
    )

    args = parser.parse_args()

    # Validate mode-specific requirements
    if args.mode in ("full", "incremental", "update_student") and not args.input:
        parser.error(f"--mode {args.mode} requires --input")
    if args.mode == "update_student" and not args.student_id:
        parser.error("--mode update_student requires --student-id")
    if args.mode == "move_student" and (not args.student_id or not args.move_to):
        parser.error("--mode move_student requires --student-id and --move-to")
    if args.mode in ("delete_student", "reactivate_student") and not args.student_id:
        parser.error(f"--mode {args.mode} requires --student-id")
    if args.compile_edge and not args.target and args.mode not in (
        "move_student",
        "delete_student",
        "reactivate_student",
    ):
        parser.error("--compile-edge requires --target (e.g. '2026/CSE/CSE/A')")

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
    if args.input and not os.path.isfile(args.input):
        print(f"[ERROR] Input CSV not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    # Print run summary
    print("[EAP] SmartClass Enrollment Augmentation Pipeline")
    print(f"[EAP] Config  : {args.config}")
    print(f"[EAP] Mode    : {args.mode}")
    print(f"[EAP] Input   : {args.input or '<not required for this mode>'}")
    print(f"[EAP] Output  : {args.output}")
    print(f"[EAP] Tier-2  : {'enabled' if config['pipeline'].get('enable_tier2', True) else 'disabled'}")
    print(f"[EAP] Tier-3  : {'enabled' if config['pipeline'].get('enable_tier3', False) else 'disabled'}")
    print(f"[EAP] GPU     : {'enabled' if config['pipeline'].get('use_gpu', False) else 'disabled'}")
    print(f"[EAP] Seed    : {config['pipeline']['random_seed']}")
    print(f"[EAP] Session : v{args.session_version}")
    if args.mode == "incremental":
        print("[EAP] Incremental: skipping already-enrolled students")
    if args.mode == "update_student":
        print(f"[EAP] Updating student: {args.student_id}")
    if args.mode == "move_student":
        print(f"[EAP] Moving student: {args.student_id} -> {args.move_to}")
    if args.mode == "delete_student":
        print(f"[EAP] Deleting student: {args.student_id} (hard={args.hard_delete})")
    if args.mode == "reactivate_student":
        print(f"[EAP] Reactivating student: {args.student_id}")
    if args.save_variants:
        print(f"[EAP] Variants: saving to {args.save_variants}")
        print(f"[EAP]           folder per student → {{roll}}_{{name}}/accepted/")
    if args.compile_edge:
        print(f"[EAP] Edge compile: {args.target} → {args.edge_output or '<output>/edge_bundle/'}")
    print()

    # ── Warn on Hub-dependent modes without DB ────────────────────────────────
    if args.mode in (
        "incremental",
        "update_student",
        "move_student",
        "delete_student",
        "reactivate_student",
    ) and not os.environ.get("DATABASE_URL"):
        db_config_url = config.get("database", {}).get("url", "")
        if not db_config_url:
            print(
                f"[WARNING] --mode {args.mode} requires a Hub database, but DATABASE_URL "
                "is not set and config[database][url] is empty.\n"
                "          Running in flat FAISS-only mode (Hub dual-write disabled).",
                file=sys.stderr,
            )

    # ── Run pipeline ──────────────────────────────────────────────────────────
    try:
        if args.mode in ("move_student", "delete_student", "reactivate_student"):
            from hub.database_manager import DatabaseManager

            db_url = (
                config.get("database", {}).get("url")
                or os.environ.get("DATABASE_URL")
            )
            if not db_url:
                print(
                    f"[ERROR] --mode {args.mode} requires DATABASE_URL or config[database][url]",
                    file=sys.stderr,
                )
                sys.exit(1)

            db = DatabaseManager(db_url)
            impacted_targets: list[str] = []

            if args.mode == "move_student":
                old_path, new_path = db.move_student_to_section(
                    args.student_id,
                    args.move_to,
                )
                impacted_targets = [new_path]
                if old_path and old_path != new_path:
                    impacted_targets.append(old_path)
                print(
                    f"[EAP] Student {args.student_id} moved: "
                    f"{old_path or '<none>'} -> {new_path}"
                )

            elif args.mode == "delete_student":
                old_path = db.get_student_section_path(args.student_id)
                if args.hard_delete:
                    deleted = db.hard_delete_student(args.student_id)
                    if not deleted:
                        print(f"[ERROR] Student not found: {args.student_id}", file=sys.stderr)
                        sys.exit(1)
                    print(f"[EAP] Student {args.student_id} hard-deleted")
                else:
                    result = db.deactivate_student(
                        args.student_id,
                        deactivate_embeddings=(not args.keep_embeddings_active),
                    )
                    print(
                        f"[EAP] Student {args.student_id} deactivated; "
                        f"embeddings_deactivated={result['embeddings_deactivated']}"
                    )
                if old_path:
                    impacted_targets = [old_path]

            elif args.mode == "reactivate_student":
                result = db.reactivate_student(
                    args.student_id,
                    reactivate_embeddings=args.reactivate_embeddings,
                )
                section_path = db.get_student_section_path(args.student_id)
                print(
                    f"[EAP] Student {args.student_id} reactivated; "
                    f"embeddings_reactivated={result['embeddings_reactivated']}"
                )
                if section_path:
                    impacted_targets = [section_path]

            if args.compile_edge:
                from edge.edge_compiler import compile_edge_bundle, compile_edge_bundles

                edge_out = args.edge_output or os.path.join(args.output, "edge_bundle")
                if args.target:
                    explicit_targets = [t.strip() for t in args.target.split(",") if t.strip()]
                    if len(explicit_targets) == 1:
                        out = compile_edge_bundle(explicit_targets[0], edge_out, db)
                        print(f"[EAP] Edge bundle compiled -> {out}")
                    else:
                        out_map = compile_edge_bundles(explicit_targets, edge_out, db)
                        for target, out in out_map.items():
                            print(f"[EAP] Edge bundle compiled [{target}] -> {out}")
                elif impacted_targets:
                    out_map = compile_edge_bundles(impacted_targets, edge_out, db)
                    for target, out in out_map.items():
                        print(f"[EAP] Edge bundle compiled [{target}] -> {out}")
                else:
                    print("[WARNING] No impacted target found for edge compile")
            return

        orchestrator = EnrollmentOrchestrator(config)

        if args.mode == "full":
            bundle_path = orchestrator.enroll_batch(
                csv_path=args.input,
                output_dir=args.output,
                resume=args.resume,
                save_variants_dir=args.save_variants,
            )

        elif args.mode == "incremental":
            bundle_path = orchestrator.enroll_batch_incremental(
                csv_path=args.input,
                output_dir=args.output,
                save_variants_dir=args.save_variants,
                session_version=args.session_version,
            )

        elif args.mode == "update_student":
            # Load the full CSV and find the matching student row
            from utils.io_helpers import load_student_csv
            students = list(load_student_csv(args.input))
            matched = [s for s in students if s["student_id"] == args.student_id]
            if not matched:
                print(
                    f"[ERROR] student_id '{args.student_id}' not found in {args.input}",
                    file=sys.stderr,
                )
                sys.exit(1)
            student_data = matched[0]
            orchestrator.update_student(
                student_data=student_data,
                output_dir=args.output,
                session_version=args.session_version,
                save_variants_dir=args.save_variants,
            )
            bundle_path = args.output
            print(f"[EAP] Student {args.student_id} updated (session_v{args.session_version})")

        else:
            print(f"[ERROR] Unknown mode: {args.mode}", file=sys.stderr)
            sys.exit(1)

        print(f"[EAP] FAISS bundle ready at : {bundle_path}")
        if args.save_variants:
            print(f"[EAP] Variant images saved  : {os.path.abspath(args.save_variants)}")

        # ── Post-enrollment edge compilation ──────────────────────────────────
        if args.compile_edge:
            edge_out = args.edge_output or os.path.join(args.output, "edge_bundle")
            print(f"[EAP] Compiling edge bundle for '{args.target}' → {edge_out}")
            try:
                from hub.database_manager import DatabaseManager
                from edge.edge_compiler import compile_edge_bundle, compile_edge_bundles
                db_url = (
                    config.get("database", {}).get("url")
                    or os.environ.get("DATABASE_URL")
                )
                if not db_url:
                    print(
                        "[ERROR] --compile-edge requires DATABASE_URL or config[database][url]",
                        file=sys.stderr,
                    )
                    sys.exit(1)
                db = DatabaseManager(db_url)
                targets = [t.strip() for t in args.target.split(",") if t.strip()]
                if len(targets) == 1:
                    out = compile_edge_bundle(targets[0], edge_out, db)
                    print(f"[EAP] Edge bundle compiled → {out}")
                else:
                    out_map = compile_edge_bundles(targets, edge_out, db)
                    for target, out in out_map.items():
                        print(f"[EAP] Edge bundle compiled [{target}] → {out}")
            except ImportError as e:
                print(
                    f"[ERROR] Edge compilation requires Hub dependencies: {e}\n"
                    "Install: pip install sqlalchemy pgvector 'psycopg[binary]'",
                    file=sys.stderr,
                )
                sys.exit(1)
            except Exception as e:
                logging.error("Edge compilation failed: %s", e, exc_info=True)
                print(f"[ERROR] Edge compilation failed: {e}", file=sys.stderr)
                sys.exit(1)

    except KeyboardInterrupt:
        print("\n[EAP] Interrupted by user. Checkpoint may have been saved.")
        sys.exit(130)
    except Exception as e:
        logging.error("Pipeline failed: %s", e, exc_info=True)
        print(f"[ERROR] Pipeline failed: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
