"""
SmartClass Enrollment Augmentation Pipeline — CLI Entry Point

Usage:
    # Full batch enrollment (default mode)
    python enroll.py --input students.csv --output ./faiss_bundle/

    # Incremental: only enroll students not yet in the Hub database
    python enroll.py --input students.csv --output ./faiss_bundle/ --mode incremental \\
                     --compile-edge --target 2026/CSE/A

    # Update a single student's photo (temporal face versioning)
    python enroll.py --input students.csv --output ./faiss_bundle/ \\
                     --mode update_student --student-id CS2026001 --session-version 2

    # Save every augmented variant image to disk for visual inspection
    python enroll.py --input students.csv --output ./faiss_bundle/ \\
                     --save-variants ./variants_output/

    # After enrollment, compile an edge bundle for a specific section
    python enroll.py --input students.csv --output ./faiss_bundle/ \\
                     --compile-edge --target 2026/CSE/A \\
                     --edge-output ./bundles/room_101/

    # Resume from checkpoint after interruption
    python enroll.py --input students.csv --output ./faiss_bundle/ --resume

    # Disable Tier-2 pose synthesis (Tier-1 only, fastest)
    python enroll.py --input students.csv --output ./faiss_bundle/ --no-tier2
"""

import argparse
import csv
import logging
import os
import site
import sys
import tempfile

# ---------------------------------------------------------------------------
# [THREAD ISOLATION] P0-fix: restrict ONNX Runtime, OpenCV, and NumPy/BLAS to
# single-threaded mode BEFORE any heavy library is imported.  On multi-core
# edge hosts these runtimes each spawn their own OpenMP thread pools and
# compete for cores under concurrent chunk processing, causing erratic perf.
# Using setdefault so callers can still override from the shell environment.
# Must remain above ALL cv2 / onnxruntime / numpy-heavy imports.
# ---------------------------------------------------------------------------
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")

import cv2

cv2.setNumThreads(1)  # Restrict OpenCV to a single thread; chunk-level parallelism is handled above

# [WORKAROUND] Fix ONNX Runtime GPU on Windows by loading CUDA DLLs from PyTorch
if os.name == "nt":
    try:
        # PyTorch bundles CUDA 12 dlls (cublas, cudnn). Add them to Windows DLL search path.
        for pkg_dir in site.getsitepackages():
            torch_lib = os.path.join(pkg_dir, "torch", "lib")
            if os.path.exists(torch_lib):
                os.add_dll_directory(torch_lib)
    except Exception:
        pass

# Set EAP_PROJECT_ROOT so path traversal guards have an explicit reference root
os.environ["EAP_PROJECT_ROOT"] = os.path.dirname(os.path.abspath(__file__))
# Add parent directory to path so eap package is importable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _preload_dotenv(dotenv_path: str) -> None:
    """Load .env as early as possible (before heavy imports)."""
    if not os.path.isfile(dotenv_path):
        return
    try:
        with open(dotenv_path, encoding="utf-8") as f:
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
from utils.audit_logger import AuditLogger

# EnrollmentOrchestrator is imported inside main(), after arguments are parsed
# and validated -- not here. Importing it pulls in the entire pipeline chain
# (cvlface_validator -> torch/safetensors, restoration -> CodeFormer,
# tier2_pose -> MediaPipe), several seconds and hundreds of MB, before argparse
# has even looked at argv. `enroll.py --help`, a bad --input path or a typo'd
# flag should not pay that cost.
#
# Model weights themselves are loaded in EnrollmentOrchestrator.__init__, so
# nothing is read from disk until an actual run is about to start.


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
  python enroll.py --input students.csv --output ./faiss_bundle/ --mode incremental \\
                   --compile-edge --target 2026/CSE/A

  # Update a single student's appearance image
  python enroll.py --input all_students.csv --output ./faiss_bundle/ \\
                   --mode update_student --student-id CS2026001 --session-version 2

  # Save all variant images organised by student folder
  python enroll.py --input students.csv --output ./faiss_bundle/ \\
                   --save-variants ./variants_output/

  # Fast smoke test: Tier-1 only, no GPU required
  python enroll.py --input students.csv --output ./faiss_bundle/ \\
                   --no-tier2 --save-variants ./variants_output/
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
        "--profile",
        action="store_true",
        help="Print detailed latency and telemetry profiling summary table upon completion",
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
            "bulk_actions",
        ],
        default="full",
        help=(
            "Enrollment mode (default: full). "
            "'incremental': skip already-enrolled students in Hub DB. "
            "'update_student': re-enroll one student with a new photo "
            "(requires --student-id). "
            "'move_student': move student to --move-to section path. "
            "'delete_student': deactivate or hard-delete student. "
            "'reactivate_student': reactivate student record. "
            "'bulk_actions': apply many enroll/update/move/delete/reactivate operations from --changes-csv."
        ),
    )
    parser.add_argument(
        "--target",
        default=None,
        metavar="PATH",
        help=(
            "Hierarchy path for edge bundle compilation, e.g. '2026/CSE/A'. "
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
        help="Target section path for --mode move_student (e.g. 2026/CSE/B)",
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
        "--changes-csv",
        default=None,
        metavar="FILE",
        help=(
            "CSV file for --mode bulk_actions. Supported operation values: "
            "enroll, update, move, delete, reactivate. "
            "Columns are operation-specific; common key is student_id."
        ),
    )
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help="For --mode bulk_actions: continue processing remaining rows after an error",
    )
    parser.add_argument(
        "--allow-degraded",
        action="store_true",
        help="Proceed even when a pipeline stage requested in the config failed "
             "to initialize (e.g. MediaPipe pose synthesis, the CVLFace secondary "
             "validator, or the classroom compositor). Without this flag such a "
             "run aborts, because it would silently enrol students from a reduced "
             "augmentation set while still reporting success.",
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
        # Default is None, not False, so we can tell "operator did not decide"
        # apart from "operator explicitly opted out with --no-compile-edge".
        # --mode incremental requires an explicit decision (see validation below).
        default=None,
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
    if args.mode == "bulk_actions" and not args.changes_csv:
        parser.error("--mode bulk_actions requires --changes-csv")
    if (
        args.compile_edge
        and not args.target
        and args.mode
        not in (
            "move_student",
            "delete_student",
            "reactivate_student",
            "bulk_actions",
        )
    ):
        parser.error("--compile-edge requires --target (e.g. '2026/CSE/A')")

    # Safety invariant: incremental enrollment can only ever build a FAISS
    # fragment containing the students it just processed. Deploying that
    # fragment wipes recognition for the whole existing cohort. The deployable
    # bundle must be compiled from the Hub DB.
    #
    # Enforcement choice: a hard parser.error demanding an explicit decision,
    # rather than silently auto-enabling --compile-edge. Auto-enabling would
    # fail late and confusingly when DATABASE_URL or --target is missing, and
    # would quietly write to a directory the operator never asked for. Forcing
    # the choice up front means nobody can walk away holding a partial bundle
    # without having read the words "not deployable". --no-compile-edge remains
    # a valid answer (e.g. CI, or compiling later) and still yields only a
    # clearly-marked partial_bundle/.
    if args.mode == "incremental" and args.compile_edge is None:
        parser.error(
            "--mode incremental never produces a deployable edge bundle: its output "
            "contains ONLY the newly-added students, so deploying it would erase "
            "recognition for every already-enrolled student.\n"
            "  Choose one explicitly:\n"
            "    --compile-edge --target <YEAR/BRANCH/SECTION>   build the deployable "
            "bundle from the Hub DB after enrolling (recommended)\n"
            "    --no-compile-edge                               enrol only; you must "
            "later run: python compile_edge.py --target <YEAR/BRANCH/SECTION> --output <dir>"
        )

    # Normalise the tri-state back to a bool for the rest of the program.
    args.compile_edge = bool(args.compile_edge)

    # Deferred until here: arguments are parsed and validated by this point, so
    # `--help` or a bad flag never pays for the torch/MediaPipe import chain.
    # Kept outside the try below so an import failure surfaces as itself rather
    # than being reported as a configuration error.
    from pipeline.orchestrator import EnrollmentOrchestrator

    # Load configuration
    try:
        config = load_config(args.config)
    except (FileNotFoundError, ValueError) as e:
        print(f"[ERROR] Configuration error: {e}", file=sys.stderr)
        sys.exit(1)

    # Apply CLI overrides
    if args.no_tier2:
        config["pipeline"]["enable_tier2"] = False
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
    logger = logging.getLogger(__name__)

    audit_logger = None
    try:
        audit_logger = AuditLogger(config["logging"]["audit_log_path"])
    except Exception as e:
        logger.warning("Audit logger unavailable: %s", e)

    # Validate input file exists
    if args.input and not os.path.isfile(args.input):
        print(f"[ERROR] Input CSV not found: {args.input}", file=sys.stderr)
        sys.exit(1)
    if args.changes_csv and not os.path.isfile(args.changes_csv):
        print(f"[ERROR] Changes CSV not found: {args.changes_csv}", file=sys.stderr)
        sys.exit(1)

    # Print run summary
    print("[EAP] SmartClass Enrollment Augmentation Pipeline")
    print(f"[EAP] Config  : {args.config}")
    print(f"[EAP] Mode    : {args.mode}")
    print(f"[EAP] Input   : {args.input or '<not required for this mode>'}")
    print(f"[EAP] Output  : {args.output}")
    print(
        f"[EAP] Tier-2  : {'enabled' if config['pipeline'].get('enable_tier2', True) else 'disabled'}"
    )
    print(
        f"[EAP] GPU     : {'enabled' if config['pipeline'].get('use_gpu', False) else 'disabled'}"
    )
    print(f"[EAP] Seed    : {config['pipeline']['random_seed']}")
    print(f"[EAP] Session : v{args.session_version}")
    if args.mode == "incremental":
        print("[EAP] Incremental: skipping already-enrolled students")
        print(
            "[EAP]           output is a PARTIAL bundle (new students only) — "
            "not deployable"
        )
    if args.mode == "update_student":
        print(f"[EAP] Updating student: {args.student_id}")
    if args.mode == "move_student":
        print(f"[EAP] Moving student: {args.student_id} -> {args.move_to}")
    if args.mode == "delete_student":
        print(f"[EAP] Deleting student: {args.student_id} (hard={args.hard_delete})")
    if args.mode == "reactivate_student":
        print(f"[EAP] Reactivating student: {args.student_id}")
    if args.mode == "bulk_actions":
        print(f"[EAP] Bulk actions file: {args.changes_csv}")
        print(f"[EAP] Continue on error: {args.continue_on_error}")
    if args.save_variants:
        print(f"[EAP] Variants: saving to {args.save_variants}")
        print("[EAP]           folder per student -> {roll}_{name}/accepted/")
    if args.compile_edge:
        print(
            f"[EAP] Edge compile: {args.target} -> {args.edge_output or '<output>/edge_bundle/'}"
        )
    print()

    # ── Warn on Hub-dependent modes without DB ────────────────────────────────
    if args.mode in (
        "incremental",
        "update_student",
        "move_student",
        "delete_student",
        "reactivate_student",
        "bulk_actions",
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

        def _parse_bool(value: str | None, default: bool = False) -> bool:
            if value is None:
                return default
            text = str(value).strip().lower()
            if not text:
                return default
            if text in ("1", "true", "yes", "y", "on"):
                return True
            if text in ("0", "false", "no", "n", "off"):
                return False
            return default

        def _build_target_path(student_data: dict) -> str:
            explicit_path = str(student_data.get("target_path") or "").strip()
            if explicit_path:
                return explicit_path.strip("/")
            # MI-8: Use .get() to avoid KeyError on partial dicts
            year = str(student_data.get("year", "")).strip()
            branch = str(student_data.get("branch", "")).strip()
            section = str(student_data.get("section", "")).strip()
            if not all([year, branch, section]):
                missing = [
                    k
                    for k in ("year", "branch", "section")
                    if not str(student_data.get(k, "")).strip()
                ]
                raise ValueError(
                    f"Cannot build target path: missing {missing} "
                    f"for student {student_data.get('student_id', '?')}"
                )
            return f"{year}/{branch}/{section}"

        def _build_student_from_change_row(row: dict, row_number: int) -> dict:
            student_id = (row.get("student_id") or "").strip()
            name = (row.get("name") or "").strip()
            roll_number = (row.get("roll_number") or student_id).strip()
            branch = (row.get("branch") or row.get("department") or "").strip()
            year_raw = (row.get("year") or "").strip()
            section = (row.get("section") or "").strip()
            photo_path = (row.get("photo_path") or "").strip()
            dob = (row.get("dob") or "").strip()
            target_path = (row.get("target_path") or "").strip()

            missing = []
            if not student_id:
                missing.append("student_id")
            if not branch:
                missing.append("branch/department")
            if not year_raw:
                missing.append("year")
            if not section:
                missing.append("section")
            if not photo_path:
                missing.append("photo_path")
            if missing:
                raise ValueError(
                    f"row {row_number}: missing required fields for enroll/update: {', '.join(missing)}"
                )

            try:
                year = int(year_raw)
            except ValueError as e:
                raise ValueError(f"row {row_number}: invalid year '{year_raw}'") from e

            # Resolve relative photo paths relative to the changes CSV directory.
            if not os.path.isabs(photo_path):
                photo_path = os.path.abspath(
                    os.path.join(
                        os.path.dirname(os.path.abspath(args.changes_csv)), photo_path
                    )
                )

            return {
                "student_id": student_id,
                "name": name,
                "roll_number": roll_number,
                "branch": branch,
                "year": year,
                "section": section,
                "dob": dob,
                "photo_path": photo_path,
                "target_path": target_path,
            }

        if args.mode == "bulk_actions":
            from hub.database_manager import DatabaseManager

            db_url = config.get("database", {}).get("url") or os.environ.get(
                "DATABASE_URL"
            )
            if not db_url:
                print(
                    "[ERROR] --mode bulk_actions requires DATABASE_URL or config[database][url]",
                    file=sys.stderr,
                )
                sys.exit(1)

            db = DatabaseManager(db_url)
            orchestrator = EnrollmentOrchestrator(config)
            orchestrator.validate_stage_activation(
                allow_degraded=args.allow_degraded
            )

            impacted_targets: set[str] = set()
            enroll_rows: list[dict] = []
            update_rows: list[tuple[dict, int]] = []
            failures: list[str] = []
            processed = 0

            with open(args.changes_csv, newline="", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                if reader.fieldnames is None:
                    print(
                        f"[ERROR] Changes CSV is empty: {args.changes_csv}",
                        file=sys.stderr,
                    )
                    sys.exit(1)

                for row_number, row in enumerate(reader, start=2):
                    op = (row.get("operation") or "").strip().lower()
                    if not op:
                        msg = f"row {row_number}: missing operation"
                        failures.append(msg)
                        if not args.continue_on_error:
                            raise ValueError(msg)
                        continue

                    try:
                        if op == "enroll":
                            student_data = _build_student_from_change_row(
                                row, row_number
                            )
                            enroll_rows.append(student_data)
                            impacted_targets.add(_build_target_path(student_data))

                        elif op == "update":
                            student_data = _build_student_from_change_row(
                                row, row_number
                            )
                            session_version_raw = (
                                row.get("session_version") or ""
                            ).strip()
                            if session_version_raw:
                                session_version = int(session_version_raw)
                            else:
                                session_version = args.session_version
                            update_rows.append((student_data, session_version))
                            impacted_targets.add(_build_target_path(student_data))

                        elif op == "move":
                            student_id = (row.get("student_id") or "").strip()
                            target_path = (
                                row.get("target_path") or row.get("move_to") or ""
                            ).strip()
                            if not student_id or not target_path:
                                raise ValueError(
                                    f"row {row_number}: move requires student_id and target_path"
                                )
                            old_path, new_path = db.move_student_to_section(
                                student_id, target_path
                            )
                            impacted_targets.add(new_path)
                            if old_path and old_path != new_path:
                                impacted_targets.add(old_path)
                            if audit_logger is not None:
                                audit_logger.log_student_moved(
                                    student_id=student_id,
                                    from_path=old_path or "<none>",
                                    to_path=new_path,
                                    source="bulk_actions",
                                )
                            processed += 1

                        elif op == "delete":
                            student_id = (row.get("student_id") or "").strip()
                            if not student_id:
                                raise ValueError(
                                    f"row {row_number}: delete requires student_id"
                                )
                            hard_delete = _parse_bool(
                                row.get("hard_delete"), default=False
                            )
                            old_path = db.get_student_section_path(student_id)
                            if hard_delete:
                                deleted = db.hard_delete_student(student_id)
                                if not deleted:
                                    raise ValueError(
                                        f"row {row_number}: student not found: {student_id}"
                                    )
                                if audit_logger is not None:
                                    audit_logger.log_student_deactivated(
                                        student_id=student_id,
                                        method="hard",
                                        source="bulk_actions",
                                    )
                            else:
                                keep_active = _parse_bool(
                                    row.get("keep_embeddings_active"),
                                    default=args.keep_embeddings_active,
                                )
                                db.deactivate_student(
                                    student_id,
                                    deactivate_embeddings=(not keep_active),
                                )
                                if audit_logger is not None:
                                    audit_logger.log_student_deactivated(
                                        student_id=student_id,
                                        method="soft",
                                        source="bulk_actions",
                                        reason=(
                                            "embeddings_kept_active"
                                            if keep_active
                                            else "embeddings_deactivated"
                                        ),
                                    )
                            if old_path:
                                impacted_targets.add(old_path)
                            processed += 1

                        elif op == "reactivate":
                            student_id = (row.get("student_id") or "").strip()
                            if not student_id:
                                raise ValueError(
                                    f"row {row_number}: reactivate requires student_id"
                                )
                            reactivate_embeddings = _parse_bool(
                                row.get("reactivate_embeddings"),
                                default=args.reactivate_embeddings,
                            )
                            reactivate_result = db.reactivate_student(
                                student_id,
                                reactivate_embeddings=reactivate_embeddings,
                            )
                            if audit_logger is not None:
                                audit_logger.log_student_reactivated(
                                    student_id=student_id,
                                    source="bulk_actions",
                                    embeddings_reactivated=reactivate_result[
                                        "embeddings_reactivated"
                                    ],
                                )
                            section_path = db.get_student_section_path(student_id)
                            if section_path:
                                impacted_targets.add(section_path)
                            processed += 1

                        else:
                            raise ValueError(
                                f"row {row_number}: unsupported operation '{op}' "
                                "(expected enroll|update|move|delete|reactivate)"
                            )

                    except Exception as e:
                        msg = f"row {row_number}: {e}"
                        failures.append(msg)
                        if not args.continue_on_error:
                            raise

            # [DEADLOCK PREVENTION] Sort both lists by student_id before processing.
            # Enforces a consistent lock-acquisition order for all DB operations.
            # If the pipeline is ever parallelized (threads/processes), all workers
            # will request row locks in the same global order, eliminating the
            # circular-wait condition that causes deadlocks.
            # Cost: O(N log N) sort — negligible vs. I/O and model inference time.
            enroll_rows.sort(key=lambda r: r.get("student_id", ""))
            update_rows.sort(key=lambda t: t[0].get("student_id", ""))

            if enroll_rows:
                temp_fields = [
                    "student_id",
                    "name",
                    "roll_number",
                    "branch",
                    "year",
                    "section",
                    "dob",
                    "photo_path",
                    "target_path",
                ]
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    suffix=".csv",
                    delete=False,
                    newline="",
                    encoding="utf-8",
                ) as temp_file:
                    temp_path = temp_file.name
                    writer = csv.DictWriter(temp_file, fieldnames=temp_fields)
                    writer.writeheader()
                    writer.writerows(enroll_rows)

                try:
                    orchestrator.enroll_batch_incremental(
                        csv_path=temp_path,
                        output_dir=args.output,
                        save_variants_dir=args.save_variants,
                        session_version=args.session_version,
                    )
                    processed += len(enroll_rows)
                finally:
                    try:
                        os.unlink(temp_path)
                    except OSError:
                        pass

            for student_data, session_version in update_rows:
                try:
                    orchestrator.update_student(
                        student_data=student_data,
                        output_dir=args.output,
                        session_version=session_version,
                        save_variants_dir=args.save_variants,
                    )
                    processed += 1
                except Exception as e:
                    msg = f"student {student_data['student_id']}: update failed: {e}"
                    failures.append(msg)
                    if not args.continue_on_error:
                        raise

            print(f"[EAP] Bulk actions processed: {processed}")
            print(f"[EAP] Impacted targets      : {len(impacted_targets)}")
            if failures:
                print(f"[WARNING] Bulk action failures: {len(failures)}")
                for msg in failures[:20]:
                    print(f"[WARNING] {msg}")
                if len(failures) > 20:
                    print(f"[WARNING] ... plus {len(failures) - 20} more")

            if args.compile_edge:
                from edge.edge_compiler import compile_edge_bundle, compile_edge_bundles

                edge_out = args.edge_output or os.path.join(args.output, "edge_bundle")
                if args.target:
                    targets = [t.strip() for t in args.target.split(",") if t.strip()]
                else:
                    targets = sorted(impacted_targets)

                if not targets:
                    print("[WARNING] No targets available for edge compilation")
                elif len(targets) == 1:
                    out = compile_edge_bundle(targets[0], edge_out, db)
                    print(f"[EAP] Edge bundle compiled [{targets[0]}] -> {out}")
                else:
                    out_map = compile_edge_bundles(targets, edge_out, db)
                    for target, out in out_map.items():
                        print(f"[EAP] Edge bundle compiled [{target}] -> {out}")

            if failures and not args.continue_on_error:
                sys.exit(1)
            if failures:
                print("[EAP] Bulk actions completed with warnings")
            else:
                print("[EAP] Bulk actions completed successfully")
            return

        if args.mode in ("move_student", "delete_student", "reactivate_student"):
            from hub.database_manager import DatabaseManager

            db_url = config.get("database", {}).get("url") or os.environ.get(
                "DATABASE_URL"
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
                if audit_logger is not None:
                    audit_logger.log_student_moved(
                        student_id=args.student_id,
                        from_path=old_path or "<none>",
                        to_path=new_path,
                        source="lifecycle_mode",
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
                        print(
                            f"[ERROR] Student not found: {args.student_id}",
                            file=sys.stderr,
                        )
                        sys.exit(1)
                    if audit_logger is not None:
                        audit_logger.log_student_deactivated(
                            student_id=args.student_id,
                            method="hard",
                            source="lifecycle_mode",
                        )
                    print(f"[EAP] Student {args.student_id} hard-deleted")
                else:
                    result = db.deactivate_student(
                        args.student_id,
                        deactivate_embeddings=(not args.keep_embeddings_active),
                    )
                    if audit_logger is not None:
                        audit_logger.log_student_deactivated(
                            student_id=args.student_id,
                            method="soft",
                            source="lifecycle_mode",
                            reason=(
                                "embeddings_kept_active"
                                if args.keep_embeddings_active
                                else "embeddings_deactivated"
                            ),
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
                if audit_logger is not None:
                    audit_logger.log_student_reactivated(
                        student_id=args.student_id,
                        source="lifecycle_mode",
                        embeddings_reactivated=result["embeddings_reactivated"],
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
                    explicit_targets = [
                        t.strip() for t in args.target.split(",") if t.strip()
                    ]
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
        orchestrator.validate_stage_activation(allow_degraded=args.allow_degraded)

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
            print(
                f"[EAP] Student {args.student_id} updated (session_v{args.session_version})"
            )

        else:
            print(f"[ERROR] Unknown mode: {args.mode}", file=sys.stderr)
            sys.exit(1)

        if args.mode == "incremental":
            # Never call incremental output a "ready" bundle — that phrasing is
            # what invited operators to deploy a 2-student fragment over a
            # 339-student cohort.
            print(f"[EAP] PARTIAL bundle (new students only) : {bundle_path}")
            print(
                "[EAP] This output is NOT deployable — it omits every previously "
                "enrolled student."
            )
            print(
                "[EAP] The deployable bundle is built from the Hub DB by compile_edge."
            )
        else:
            print(f"[EAP] FAISS bundle ready at : {bundle_path}")
        if args.save_variants:
            print(
                f"[EAP] Variant images saved  : {os.path.abspath(args.save_variants)}"
            )

        if args.profile and hasattr(orchestrator, "profiler"):
            print("\n" + orchestrator.profiler.format_markdown_table())

        # ── Post-enrollment edge compilation ──────────────────────────────────
        if args.mode == "incremental" and not args.compile_edge:
            # The operator explicitly chose --no-compile-edge. Make sure the last
            # thing on screen is the command they still owe the system.
            target_hint = args.target or "<YEAR/BRANCH/SECTION>"
            print(
                "\n"
                "!!! ==================================================================\n"
                "!!! WARNING: NO DEPLOYABLE BUNDLE WAS PRODUCED\n"
                "!!! ==================================================================\n"
                f"!!! Only a partial bundle was written to: {bundle_path}\n"
                "!!! It contains ONLY the students added by this run. Deploying it to\n"
                "!!! an edge node will ERASE recognition for the existing cohort.\n"
                "!!!\n"
                "!!! Run this next to build the real bundle from the Hub DB:\n"
                f"!!!     python compile_edge.py --target {target_hint} --output <dir>\n"
                "!!! (or re-run enroll.py with --compile-edge --target ...)\n"
                "!!! ==================================================================",
                file=sys.stderr,
            )

        if args.compile_edge:
            edge_out = args.edge_output or os.path.join(args.output, "edge_bundle")
            print(f"[EAP] Compiling edge bundle for '{args.target}' -> {edge_out}")
            try:
                from edge.edge_compiler import compile_edge_bundle, compile_edge_bundles
                from hub.database_manager import DatabaseManager

                db_url = config.get("database", {}).get("url") or os.environ.get(
                    "DATABASE_URL"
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
                    print(f"[EAP] Edge bundle compiled -> {out}")
                else:
                    out_map = compile_edge_bundles(targets, edge_out, db)
                    for target, out in out_map.items():
                        print(f"[EAP] Edge bundle compiled [{target}] -> {out}")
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
