"""
SmartClass EAP — Pipeline Orchestrator

Coordinates all pipeline stages for student enrollment:
1. Load and validate source image
2. Detect face, align to 112x112, assess quality
3. Run Tier-1 classical augmentation (10 variants)
4. Run Tier-2 pose/geometry synthesis (~15 variants)

6. Validate identity preservation on all variants
7. Extract embeddings and compute quality-weighted mean
8. Add to FAISS index
9. Checkpoint every N students
10. Generate enrollment report and audit log

Optional: --save-variants writes all augmented images to disk,
organised one folder per student named {roll_number}_{name}/
with accepted/ and rejected/ sub-folders so you can visually
inspect every augmentation tier's output.
"""

import logging
import os
import re
import time
from datetime import datetime, timezone

import cv2
import numpy as np
from hub.cvlface_validator import CVLFaceValidator
from pipeline.checkpoint_manager import CheckpointManager
from pipeline.embedding_aggregator import EmbeddingAggregator
from pipeline.identity_validator import IdentityValidator
from pipeline.pipeline_profiler import PipelineProfiler
from pipeline.preprocessor import FacePreprocessor, SpoofReviewRequiredError
from pipeline.restoration import FaceRestorer, RestoreFormerPlusPlusRestorer
from pipeline.tier1_classical import Tier1Augmentor, Tier1Config
from pipeline.tier2_pose import Tier2Config, Tier2PoseSynthesizer
from tqdm import tqdm
from utils.audit_logger import AuditLogger
from utils.io_helpers import compute_image_hash, load_student_csv, safe_imread
from utils.report_generator import generate_enrollment_report

# Optional Hub DB — imported lazily to avoid hard dependency
try:
    from hub.database_manager import DatabaseManager as _DatabaseManager

    _DB_AVAILABLE = True
except ImportError:
    _DatabaseManager = None  # type: ignore[assignment,misc]
    _DB_AVAILABLE = False


logger = logging.getLogger(__name__)

# Maximum length of the sanitised name segment in folder names
_MAX_NAME_LEN = 30

# ---------------------------------------------------------------------------
# Partial-bundle safety invariant
# ---------------------------------------------------------------------------
# Incremental enrollment only ever processes the students that are NOT yet in
# the Hub DB, so the in-memory aggregator of a fresh process holds ONLY those
# students. Anything it writes is therefore a *fragment*, not a cohort bundle.
# Deploying such a fragment to an edge node silently wipes recognition for
# every previously-enrolled student. To make that mistake impossible rather
# than merely documented, incremental output is quarantined in a clearly-named
# sub-directory and stamped with a marker file plus a manifest flag.
# The Hub DB is the single source of truth; only compile_edge (which reads the
# hub, and therefore sees ALL students) may produce a deployable bundle.
PARTIAL_BUNDLE_SUBDIR = "partial_bundle"
PARTIAL_BUNDLE_MARKER = "INCOMPLETE_DO_NOT_DEPLOY.txt"
PARTIAL_BUNDLE_REASON = (
    "Contains ONLY students added by this incremental run. Previously-enrolled "
    "students are absent from this index. Deploying it to an edge node would "
    "erase recognition for the existing cohort. Build the deployable bundle "
    "from the Hub DB with: python compile_edge.py --target <YEAR/BRANCH/SECTION> "
    "--output <dir>   (or re-run enroll.py with --compile-edge)."
)


class QualityRejectionError(ValueError):
    """Raised when a source image fails quality assessment.

    Distinct from generic ValueError so the orchestrator can track
    quality rejections separately from face-detection failures (M-3).
    """

    pass


class _ManualReviewQueue:
    """Writes students flagged for manual review to a CSV file.

    rec.md §10 — Instead of hard-rejecting ambiguous spoof detections
    (e.g. class 2 / screen-glare), route them to a CSV so an operator
    can approve or reject each student manually.
    """

    def __init__(self, output_dir: str) -> None:
        import csv

        os.makedirs(output_dir, exist_ok=True)
        self._path = os.path.join(output_dir, "manual_review_queue.csv")
        self._file = open(self._path, "w", newline="", encoding="utf-8")
        self._writer = csv.writer(self._file)
        self._writer.writerow(
            ["student_id", "name", "roll_number", "photo_path", "reason", "timestamp"]
        )
        self._count = 0

    def add(self, student: dict, reason: str) -> None:

        self._writer.writerow(
            [
                student.get("student_id", ""),
                student.get("name", ""),
                student.get("roll_number", ""),
                student.get("photo_path", ""),
                reason,
                datetime.now(timezone.utc).isoformat(),
            ]
        )
        self._file.flush()
        self._count += 1

    def close(self) -> None:
        self._file.close()

    @property
    def path(self) -> str:
        return self._path

    @property
    def count(self) -> int:
        return self._count


def _safe_folder_name(roll: str, name: str, student_id: str) -> str:
    """Build a filesystem-safe folder name for a student.

    Priority: roll_number if present, otherwise student_id.
    Name is appended after an underscore, spaces replaced by hyphens,
    non-alphanumeric characters removed.

    Examples
    --------
    roll="R042", name="Arun Kumar"  → "R042_Arun-Kumar"
    roll="",     name="Arun Kumar"  → "S007_Arun-Kumar"
    roll="R042", name=""            → "R042"
    """
    prefix = roll.strip() if roll.strip() else student_id.strip()
    # Keep only safe characters in the prefix
    prefix = re.sub(r"[^\w\-]", "_", prefix)

    if name.strip():
        safe_name = re.sub(r"\s+", "-", name.strip())  # spaces → hyphens
        safe_name = re.sub(r"[^\w\-]", "", safe_name)  # strip special chars
        safe_name = safe_name[:_MAX_NAME_LEN]
        return f"{prefix}_{safe_name}"

    return prefix


class EnrollmentOrchestrator:
    """Main pipeline coordinator for the Enrollment Augmentation Pipeline.

    Processes students from a CSV manifest, runs augmentation tiers,
    validates identity, and builds the FAISS bundle. Supports checkpointing
    and graceful error handling per-student.
    """

    def __init__(self, config: dict, db_url: str | None = None) -> None:
        """Initialize all pipeline components from configuration.

        Args:
            config:  Validated configuration dictionary (from config_loader).
            db_url:  Optional PostgreSQL URL for Hub dual-write. If None,
                     falls back to config["database"]["url"] then DATABASE_URL
                     env var. Leave None (and keep DATABASE_URL unset) to
                     disable Hub dual-write and use flat FAISS-only mode.

        Raises:
            RuntimeError: If critical pipeline components fail to initialize.
        """
        self.cfg = config
        pipeline_cfg = config["pipeline"]
        self._project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        # Temporal session tracking for Hub dual-write
        self._session_version: int = 1

        # Initialize optional Hub database manager
        self._db: _DatabaseManager | None = None  # type: ignore[name-defined]
        _resolved_url = (
            db_url or config.get("database", {}).get("url") or os.environ.get("DATABASE_URL")
        )
        if _resolved_url and _DB_AVAILABLE:
            try:
                self._db = _DatabaseManager(_resolved_url)  # type: ignore[misc]
                logger.info("Hub database connected — dual-write enabled")
            except Exception as e:
                logger.warning(
                    "Hub database connection failed (%s) — running flat FAISS-only mode",
                    e,
                )
                self._db = None
        elif _resolved_url and not _DB_AVAILABLE:
            logger.warning(
                "DATABASE_URL is set but hub.database_manager is unavailable. "
                "Install: pip install sqlalchemy pgvector 'psycopg[binary]'"
            )

        # Retained so stage-activation reporting can compare what the config
        # requested against what actually initialized.
        self._config = config

        # Set only by enroll_batch_incremental. When True the bundle written by
        # enroll_batch is a fragment and must be stamped as undeployable.
        self._partial_bundle: bool = False

        # Seed global numpy RNG for reproducibility (hard constraint)
        self._seed = pipeline_cfg["random_seed"]
        np.random.seed(self._seed)

        use_gpu = pipeline_cfg.get("use_gpu", True)

        # Initialize face detector/preprocessor
        detector_mode = config.get("detector", {}).get("mode", "scrfd")
        self.preprocessor = FacePreprocessor(
            detector_model_path=config["models"]["detector"],
            use_gpu=use_gpu,
            detector_mode=detector_mode,
        )

        # Initialize identity validator (uses same ArcFace-family model as edge)
        embedding_backend = config.get("embedding", {}).get("backend", "mobilefacenet")
        self.validator = IdentityValidator(
            recognizer_model_path=config["models"]["recognizer"],
            threshold=pipeline_cfg["identity_check_threshold"],
            use_gpu=use_gpu,
            backend_name=embedding_backend,
        )

        # Initialize CVLFace secondary validator
        # P1-1: CVLFace promoted to REQUIRED — dual-model validation prevents
        # AdaFace IR-18 blind spots on multi-angle faces (report §5 Flaw 3)
        cvlface_config = config.get("cvlface", {})
        self.cvlface_validator = CVLFaceValidator(
            model_cache_dir=cvlface_config.get("model_cache_dir", "./models/cvlface/"),
            threshold=cvlface_config.get("threshold", 0.25),
            device="cuda" if use_gpu else "cpu",
        )
        cvlface_required = cvlface_config.get("required", True)
        if self.cvlface_validator.is_available():
            logger.info("CVLFace secondary validator enabled (required=%s)", cvlface_required)
        elif cvlface_required:
            raise RuntimeError(
                "CVLFace ViT-Base KP-RPE is REQUIRED for enrollment but not available. "
                "Install with: pip install torch transformers\n"
                "Or set cvlface.required: false in eap_config.yaml for local testing."
            )
        else:
            logger.warning(
                "CVLFace secondary validator disabled (not available). "
                "Production enrollment requires cvlface.required: true."
            )

        # Initialize Tier-1 augmentor
        tier1_cfg = Tier1Config(
            **{
                k: v
                for k, v in config.get("tier1", {}).items()
                if k in Tier1Config.__dataclass_fields__
            }
        )
        self.tier1 = Tier1Augmentor(config=tier1_cfg, random_seed=self._seed)

        # Initialize Tier-2 augmentor
        self.tier2: Tier2PoseSynthesizer | None = None
        if pipeline_cfg.get("enable_tier2", True):
            tier2_cfg = Tier2Config(
                **{
                    k: v
                    for k, v in config.get("tier2", {}).items()
                    if k in Tier2Config.__dataclass_fields__
                }
            )
            self.tier2 = Tier2PoseSynthesizer(config=tier2_cfg, random_seed=self._seed)

        # BUG-10 fix (audit §2.5): Wire 3DDFA_V2 for hard-yaw synthesis.
        # pipeline/tier2_3ddfa.py is fully written (521 lines) but was not called.
        # When use_3ddfa: true, it replaces 2D homography warps for hard-yaw (>=28°)
        # with a physically-correct 3D Morphable Model re-render.
        self._tier2_3ddfa: object | None = None
        use_3ddfa = config.get("tier2", {}).get("use_3ddfa", False)
        if use_3ddfa:
            try:
                from pipeline.tier2_3ddfa import Tier2ExtremePoseSynthesizer
                self._tier2_3ddfa = Tier2ExtremePoseSynthesizer()
                logger.info("BUG-10: 3DDFA_V2 hard-yaw synthesizer enabled")
            except Exception as e:
                logger.warning(
                    "3DDFA_V2 requested (use_3ddfa: true) but failed to load: %s. "
                    "Falling back to 2D homography warp.", e
                )
                self._tier2_3ddfa = None

        # Initialize Background Compositor
        try:
            from pipeline.background_compositor import BackgroundCompositor

            comp_cfg = config.get("compositor", {})
            if comp_cfg.get("enabled", True):
                refs_dir = comp_cfg.get("refs_dir", "assets/classroom_refs/")
                seat_config = comp_cfg.get("seat_config", None)
                if refs_dir and not os.path.isabs(refs_dir):
                    refs_dir = os.path.join(self._project_root, refs_dir)
                if seat_config and not os.path.isabs(seat_config):
                    seat_config = os.path.join(self._project_root, seat_config)
                self.compositor = BackgroundCompositor(
                    refs_dir=refs_dir,
                    seat_config=seat_config,
                    max_variants=comp_cfg.get("max_variants", 12),
                )
            else:
                self.compositor = None
        except (ImportError, Exception) as e:
            logger.warning("BackgroundCompositor unavailable or failed to initialize: %s", e)
            self.compositor = None

        # Initialize embedding aggregator
        # P0-2: Use SubCenterEmbeddingAggregator when sub_center.enabled is true
        # P0-3: Pass HNSW index configuration for O(log N) search
        sub_center_cfg = config.get("sub_center", {})
        hnsw_cfg = config.get("hnsw", {})
        _hnsw_kwargs = {
            "use_hnsw": hnsw_cfg.get("enabled", True),
            "hnsw_M": hnsw_cfg.get("M", 32),
            "hnsw_efConstruction": hnsw_cfg.get("efConstruction", 200),
            "hnsw_efSearch": hnsw_cfg.get("efSearch", 64),
        }
        if sub_center_cfg.get("enabled", True):
            try:
                from pipeline.embedding_aggregator_v2_subcenter import (
                    SubCenterEmbeddingAggregator,
                )

                self.aggregator = SubCenterEmbeddingAggregator(
                    model_name=os.path.basename(config["models"]["recognizer"]),
                    k_sub_centers=sub_center_cfg.get("k", 3),
                    kmeans_max_iter=sub_center_cfg.get("max_iterations", 20),
                    kmeans_random_state=sub_center_cfg.get("random_state", 42),
                    **_hnsw_kwargs,
                )
                logger.info(
                    "P0-2: SubCenterEmbeddingAggregator enabled (k=%d)",
                    sub_center_cfg.get("k", 3),
                )
            except ImportError as e:
                logger.warning(
                    "SubCenterEmbeddingAggregator unavailable (%s) — "
                    "falling back to single-centroid EmbeddingAggregator",
                    e,
                )
                self.aggregator = EmbeddingAggregator(
                    model_name=os.path.basename(config["models"]["recognizer"]),
                    **_hnsw_kwargs,
                )
        else:
            self.aggregator = EmbeddingAggregator(
                model_name=os.path.basename(config["models"]["recognizer"]),
                **_hnsw_kwargs,
            )

        # Initialize optional face restorer (feature-flagged)
        restoration_cfg = config.get("restoration", {})
        self._restoration_enabled = restoration_cfg.get("enabled", False)
        self._restoration_apply_on = restoration_cfg.get("apply_on_status", "FLAG")
        self._restoration_max_sim_drop = restoration_cfg.get("max_similarity_drop", 0.03)
        self.restorer: FaceRestorer | None = None
        if self._restoration_enabled:
            model_path = restoration_cfg.get("model_path", "")
            if model_path and not os.path.isabs(model_path):
                model_path = os.path.join(self._project_root, model_path)

            if "RestoreFormer" in model_path:
                self.restorer = RestoreFormerPlusPlusRestorer(
                    model_path=model_path,
                    fidelity_weight=restoration_cfg.get("fidelity_weight", 0.7),
                    device=restoration_cfg.get("device", "cpu"),
                )
            else:
                self.restorer = FaceRestorer(
                    model_path=model_path,
                    fidelity_weight=restoration_cfg.get("fidelity_weight", 0.7),
                    device=restoration_cfg.get("device", "cpu"),
                )

            if self.restorer.is_available():
                logger.info("Face restoration enabled (apply_on=%s)", self._restoration_apply_on)
            else:
                logger.warning("Face restoration enabled in config but model unavailable")
                self.restorer = None
                self._restoration_enabled = False

        # Initialize audit logger and profiler
        self.audit = AuditLogger(config["logging"]["audit_log_path"])
        self.profiler = PipelineProfiler(enabled=pipeline_cfg.get("enable_profiling", True))

        # Pipeline statistics
        self.stats: dict = {
            "total": 0,
            "enrolled": 0,
            "failed_detection": 0,
            "failed_other": 0,
            "spoof_review_queued": 0,
            "low_variant_count": 0,
            "total_variants_accepted": 0,
            "total_variants_rejected": 0,
            "skipped_checkpoint": 0,
            # Provenance counters (new — zero-impact when flags off)
            "restoration_attempted": 0,
            "restoration_applied": 0,
            "restoration_rollback": 0,
            "source_quality_pass": 0,
            "source_quality_flag": 0,
            "source_quality_reject": 0,
        }

        # Record which stages the config asked for versus which actually came
        # up. Several stages disable themselves on a caught exception and only
        # emit a startup warning, so without this the pipeline can silently
        # enrol from a fraction of its intended augmentation set.
        self.stage_activation = self._describe_stage_activation()

        logger.info("EnrollmentOrchestrator initialized successfully")

    # =========================================================================
    # STAGE ACTIVATION
    # =========================================================================

    def _describe_stage_activation(self) -> dict[str, dict]:
        """Report, per stage, whether it was requested and whether it is live.

        Returns a mapping of stage name to ``{"requested": bool, "active": bool}``.
        A stage that is requested but not active is a silent capability loss.
        """
        pipeline_cfg = self._config.get("pipeline", {})
        compositor_cfg = self._config.get("compositor", {})
        cvlface_cfg = self._config.get("cvlface", {})
        tier2_cfg = self._config.get("tier2", {})

        mp_active = bool(getattr(self.preprocessor, "_mp_detector", None))
        # Tier-2 prefers the tasks-API FaceLandmarker and falls back to the
        # legacy FaceMesh solution; either one means pose synthesis is live.
        tier2_active = self.tier2 is not None and bool(
            getattr(self.tier2, "_face_landmarker", None)
            or getattr(self.tier2, "_face_mesh", None)
        )

        return {
            "tier1_classical": {"requested": True, "active": self.tier1 is not None},
            "tier2_pose": {
                "requested": bool(pipeline_cfg.get("enable_tier2", True)),
                "active": tier2_active,
            },
            "tier2_3ddfa": {
                "requested": bool(tier2_cfg.get("use_3ddfa", False)),
                "active": self._tier2_3ddfa is not None,
            },
            "quality_guardrail": {"requested": True, "active": mp_active},
            "liveness_minifasnet": {
                "requested": True,
                "active": bool(getattr(self.preprocessor, "_liveness_session", None)),
            },
            "background_compositor": {
                "requested": bool(compositor_cfg.get("enabled", False)),
                "active": self.compositor is not None
                and bool(getattr(self.compositor, "is_available", lambda: False)()),
            },
            "cvlface_secondary": {
                "requested": bool(cvlface_cfg.get("required", True)),
                "active": bool(self.cvlface_validator.is_available()),
            },
            "restoration": {
                "requested": bool(self._config.get("restoration", {}).get("enabled", False)),
                "active": self.restorer is not None,
            },
        }

    def build_provenance(self) -> dict:
        """Return bundle provenance: stages that ran, models used, thresholds.

        Stamped into ``bundle_manifest.json`` so a bundle built while a stage
        was down can be identified later instead of looking identical to a
        full-pipeline build.
        """
        models_cfg = self._config.get("models", {})
        pipeline_cfg = self._config.get("pipeline", {})
        degraded = self.degraded_stages()

        provenance: dict = {
            "pipeline_provenance": {
                "stages": self.stage_activation,
                "degraded_stages": degraded,
                "fully_activated": not degraded,
                "models": {
                    "detector": models_cfg.get("detector"),
                    "recognizer": models_cfg.get("recognizer"),
                    "embedding_backend": self._config.get("embedding", {}).get("backend"),
                },
                "thresholds": {
                    "identity_check_threshold": pipeline_cfg.get("identity_check_threshold"),
                    "min_valid_variants": pipeline_cfg.get("min_valid_variants"),
                },
                "random_seed": self._seed,
                # Students enrolled below min_valid_variants. They are in the
                # index but backed by fewer variants than intended, so their
                # sub-centers are padded and recognition is weaker.
                "low_variant_enrollments": self.stats.get("low_variant_students", []),
                "low_variant_count": self.stats.get("low_variant_count", 0),
            }
        }

        if self._partial_bundle:
            # Top-level so any consumer reading bundle_manifest.json trips over
            # it without needing to know the provenance schema.
            provenance["partial"] = True
            provenance["reason"] = PARTIAL_BUNDLE_REASON
            provenance["deployable"] = False

        return provenance

    def degraded_stages(self) -> list[str]:
        """Return stages the config requested that did not come up."""
        return sorted(
            name
            for name, s in self.stage_activation.items()
            if s["requested"] and not s["active"]
        )

    def validate_stage_activation(self, allow_degraded: bool = False) -> None:
        """Abort the run when a requested stage failed to initialize.

        Silent degradation is the failure mode this guards against: MediaPipe,
        CVLFace and the compositor each disable themselves on error and let
        enrollment continue, producing bundles that look healthy but were built
        from a fraction of the intended augmentation set.

        Args:
            allow_degraded: Proceed despite degraded stages (logs an error).

        Raises:
            RuntimeError: If any requested stage is inactive and not allowed.
        """
        degraded = self.degraded_stages()
        if not degraded:
            logger.info(
                "Stage activation OK — all requested stages active: %s",
                ", ".join(n for n, s in self.stage_activation.items() if s["active"]),
            )
            return

        detail = ", ".join(degraded)
        if allow_degraded:
            logger.error(
                "PROCEEDING DEGRADED — requested stages are INACTIVE: %s. "
                "Enrollment quality is reduced; bundles built now are not "
                "comparable to full-pipeline bundles.",
                detail,
            )
            return

        raise RuntimeError(
            f"Requested pipeline stage(s) failed to initialize: {detail}. "
            f"Enrolling now would silently produce a reduced augmentation set. "
            f"Fix the stage(s), disable them in config, or re-run with "
            f"--allow-degraded to accept the reduced quality deliberately."
        )

    # =========================================================================
    # PUBLIC API
    # =========================================================================

    def enroll_batch(
        self,
        csv_path: str,
        output_dir: str,
        resume: bool = False,
        save_variants_dir: str | None = None,
    ) -> str:
        """Process all students from a CSV manifest and build the FAISS bundle.

        Args:
            csv_path: Path to students.csv manifest file.
            output_dir: Directory to write the FAISS bundle.
            resume: If True, attempt to resume from a checkpoint.
            save_variants_dir: Optional directory to save augmented variant
                images to disk.  When set, each student gets a sub-folder
                named ``{roll_number}_{name}/`` (or ``{student_id}_{name}/``
                when roll is blank) containing two sub-folders::

                    accepted/   ← variants that passed identity check
                    rejected/   ← variants that failed (for debugging)

                File names are zero-padded and prefixed with the variant name,
                e.g. ``01_brightness_up.jpg``.  The aligned source crop is
                always saved as ``00_source.jpg`` inside ``accepted/``.

                Set via CLI: ``--save-variants ./variants_output/``

        Returns:
            Absolute path to the output directory.

        Raises:
            FileNotFoundError: If csv_path does not exist.
        """
        start_time = time.time()
        self.profiler.start_batch()

        # Load all students into memory for indexing and checkpoint support
        students = list(load_student_csv(csv_path))

        # M-5: Deduplicate student_ids — keep first occurrence only
        seen_ids: set[str] = set()
        unique_students: list[dict] = []
        for student in students:
            sid = student["student_id"]
            if sid in seen_ids:
                logger.warning("Duplicate student_id '%s' in CSV — skipping second occurrence", sid)
                continue
            seen_ids.add(sid)
            unique_students.append(student)
        students = unique_students

        total = len(students)
        logger.info("Starting enrollment: %d students from %s", total, csv_path)

        os.makedirs(output_dir, exist_ok=True)
        if save_variants_dir:
            os.makedirs(save_variants_dir, exist_ok=True)
            logger.info("Variant images will be saved to: %s", save_variants_dir)

        # Initialize checkpoint manager
        checkpoint_mgr = CheckpointManager(
            output_dir=output_dir,
            checkpoint_every=self.cfg["pipeline"]["checkpoint_every"],
        )

        # Handle resume from checkpoint
        start_idx = 0
        if resume:
            checkpoint = checkpoint_mgr.load_checkpoint()
            if checkpoint is not None:
                start_idx = checkpoint[0] + 1
                self.aggregator.index = checkpoint[1]
                self.aggregator.student_map = checkpoint[2]
                self.aggregator._current_idx = checkpoint[1].ntotal
                self.stats.update(checkpoint[3])
                # MI-7: Ensure newly-added stat keys exist when resuming
                # from older checkpoints that may not contain them.
                _stats_defaults = {
                    "restoration_attempted": 0,
                    "restoration_applied": 0,
                    "restoration_rollback": 0,
                    "source_quality_pass": 0,
                    "source_quality_flag": 0,
                    "source_quality_reject": 0,
                }
                for key, default in _stats_defaults.items():
                    self.stats.setdefault(key, default)
                self.stats["skipped_checkpoint"] = start_idx
                logger.info("Resumed from checkpoint: skipping first %d students", start_idx)

        # Process students with progress bar
        min_variants = self.cfg["pipeline"]["min_valid_variants"]

        # rec.md §10 — Manual review queue for ambiguous spoof detections
        review_queue = _ManualReviewQueue(output_dir)

        chunk_size = self.cfg["pipeline"].get("batch_chunk_size", 4)
        for chunk_start in tqdm(
            range(start_idx, total, chunk_size),
            desc="Enrolling chunks",
            initial=start_idx // chunk_size,
            total=(total + chunk_size - 1) // chunk_size,
        ):
            chunk = students[chunk_start : chunk_start + chunk_size]

            self._enroll_chunk(
                chunk, min_variants, save_variants_dir=save_variants_dir, review_queue=review_queue
            )

            # Checkpoint if needed
            if checkpoint_mgr.should_checkpoint(self.stats["total"]):
                checkpoint_mgr.save_checkpoint(
                    last_student_index=chunk_start + len(chunk) - 1,
                    faiss_index=self.aggregator.index,
                    student_map=self.aggregator.student_map,
                    stats=self.stats,
                )

        # Finalize
        duration = time.time() - start_time
        self.stats["duration_seconds"] = duration

        self.profiler.end_batch(self.stats["total"])
        telemetry_path = os.path.join(output_dir, "telemetry_profile.json")
        self.profiler.export_json(telemetry_path)
        self.stats["telemetry"] = self.profiler.get_summary_report()

        # Close and report manual review queue
        review_queue.close()
        if review_queue.count > 0:
            logger.info(
                "Manual review queue: %d student(s) written to %s",
                review_queue.count,
                review_queue.path,
            )
            print(
                f"[EAP] Manual review required : {review_queue.path}  ({review_queue.count} students)"
            )

        # Save FAISS bundle, stamped with which stages actually ran and which
        # models produced the embeddings. Without this a degraded bundle is
        # indistinguishable from a full-pipeline one after the fact.
        bundle_path = self.aggregator.save_bundle(
            output_dir, extra_manifest=self.build_provenance()
        )

        # Generate enrollment report
        report_path = os.path.join(output_dir, "enrollment_report.html")
        generate_enrollment_report(
            student_stats=self.aggregator.get_student_stats(),
            pipeline_stats=self.stats,
            output_path=report_path,
            # Keep the report's "flagged" set identical to the threshold the
            # pipeline actually alerted on, instead of a second hardcoded 10.
            min_valid_variants=int(
                self._config.get("pipeline", {}).get("min_valid_variants", 10)
            ),
        )

        # Write batch summary to audit log
        self.audit.log_batch_summary(
            total_students=self.stats["total"],
            enrolled=self.stats["enrolled"],
            failed=self.stats["failed_detection"] + self.stats["failed_other"],
            low_variant=self.stats["low_variant_count"],
            total_variants_accepted=self.stats["total_variants_accepted"],
            total_variants_rejected=self.stats["total_variants_rejected"],
            duration_seconds=duration,
            telemetry=self.stats.get("telemetry"),
        )

        # Clear checkpoint on success
        checkpoint_mgr.clear_checkpoint()

        # Clean up Tier-2 resources
        if self.tier2 is not None:
            self.tier2.close()

        self._print_summary()

        if save_variants_dir:
            print(f"[EAP] Variant images saved to: {os.path.abspath(save_variants_dir)}")

        return bundle_path

    def _write_partial_marker(self, partial_dir: str, student_count: int) -> str:
        """Stamp a partial bundle directory with a human-readable warning file.

        The manifest flag is for tooling; this file is for the operator who
        lists the directory and is about to ``scp`` it to an edge node.

        Args:
            partial_dir: Directory holding the partial bundle.
            student_count: Number of newly-processed students in the fragment.

        Returns:
            Absolute path to the marker file.
        """
        marker_path = os.path.join(partial_dir, PARTIAL_BUNDLE_MARKER)
        with open(marker_path, "w", encoding="utf-8") as f:
            f.write(
                "INCOMPLETE BUNDLE - DO NOT DEPLOY\n"
                "=================================\n\n"
                f"Students in this index : {student_count} (newly enrolled only)\n\n"
                f"{PARTIAL_BUNDLE_REASON}\n"
            )
        return os.path.abspath(marker_path)

    def enroll_batch_incremental(
        self,
        csv_path: str,
        output_dir: str,
        save_variants_dir: str | None = None,
        session_version: int = 1,
    ) -> str:
        """Enroll only the students not already present in the Hub DB.

        The FAISS artefacts produced here cover ONLY the newly-added students,
        because a fresh process starts with an empty aggregator and nothing
        seeds it from the hub. They are therefore written to a
        ``partial_bundle/`` sub-directory of ``output_dir`` and stamped both
        with a marker file and a ``"partial": true`` manifest flag, so an
        operator cannot mistake the fragment for a deployable cohort bundle.
        The deployable bundle must come from ``compile_edge``, which reads the
        Hub DB and therefore sees every enrolled student.

        Args:
            csv_path: Path to the students.csv manifest.
            output_dir: Directory to write into; the partial bundle lands in
                ``<output_dir>/partial_bundle/``.
            save_variants_dir: Optional directory for augmented variant images.
            session_version: Temporal session number for Hub dual-write.

        Returns:
            Absolute path to the ``partial_bundle/`` directory. Never a
            deployable bundle path.
        """
        self._session_version = session_version

        enrolled_ids = set()
        if self._db is not None:
            try:
                enrolled_ids = set(self._db.get_enrolled_student_ids())
            except Exception as e:
                logger.warning("Failed to query enrolled student IDs from DB: %s", e)

        if not enrolled_ids and self.aggregator.student_map:
            enrolled_ids = set(self.aggregator.student_map.keys())

        students = list(load_student_csv(csv_path))

        seen_ids = set()
        filtered_students = []
        for s in students:
            sid = s["student_id"]
            if sid in seen_ids:
                continue
            seen_ids.add(sid)
            if sid in enrolled_ids:
                logger.info("Student '%s' already enrolled — skipping in incremental mode", sid)
                continue
            filtered_students.append(s)

        # Quarantine directory: never write incremental artefacts to the path
        # the operator passed as --output, because that is the path they will
        # deploy from.
        partial_dir = os.path.join(output_dir, PARTIAL_BUNDLE_SUBDIR)
        os.makedirs(partial_dir, exist_ok=True)
        self._partial_bundle = True

        if not filtered_students:
            logger.info("All students in manifest are already enrolled. Nothing to process.")
            # Flush the (empty) index so the directory is self-consistent, then
            # mark it — an empty fragment is the most dangerous one to deploy.
            bundle_path = self.aggregator.save_bundle(
                partial_dir, extra_manifest=self.build_provenance()
            )
            self._write_partial_marker(partial_dir, 0)
            return bundle_path

        # Dump filtered students to a temporary CSV file and run enroll_batch
        import csv
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="", encoding="utf-8") as tmp:
            tmp_path = tmp.name
            writer = csv.DictWriter(tmp, fieldnames=filtered_students[0].keys())
            writer.writeheader()
            writer.writerows(filtered_students)

        try:
            bundle_path = self.enroll_batch(
                csv_path=tmp_path,
                output_dir=partial_dir,
                resume=False,
                save_variants_dir=save_variants_dir
            )
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

        marker_path = self._write_partial_marker(partial_dir, len(filtered_students))
        logger.warning(
            "Incremental run produced a PARTIAL bundle (%d student(s)) at %s — "
            "not deployable. See %s. Build the edge bundle from the Hub DB with "
            "compile_edge.py.",
            len(filtered_students),
            os.path.abspath(partial_dir),
            marker_path,
        )
        return bundle_path

    def update_student(
        self,
        student_data: dict,
        output_dir: str,
        session_version: int = 2,
        save_variants_dir: str | None = None,
    ) -> None:
        """Update a student's facial profile to a new session version."""
        self._session_version = session_version
        min_variants = self.cfg["pipeline"]["min_valid_variants"]
        os.makedirs(output_dir, exist_ok=True)
        review_queue = _ManualReviewQueue(output_dir)
        try:
            self._enroll_chunk(
                [student_data],
                min_variants,
                save_variants_dir=save_variants_dir,
                review_queue=review_queue
            )
        finally:
            review_queue.close()

        self.aggregator.save_bundle(output_dir)
        # BUG-02 fix (audit §2.8): HNSW delete gap — after any update/move,
        # the stale vectors remain in edge FAISS bundles until recompiled.
        # Log a prominent warning so operators know they must recompile.
        logger.warning(
            "BUG-02 REMINDER: HNSW index does not support in-place deletion. "
            "Run 'python compile_edge.py' for section '%s' to push updated bundle to edge nodes.",
            student_data.get("section", "unknown"),
        )

    # =========================================================================
    # PRIVATE — SINGLE STUDENT
    # =========================================================================

    def _enroll_chunk(
        self,
        chunk: list[dict],
        min_variants: int,
        save_variants_dir: str | None,
        review_queue: _ManualReviewQueue,
    ) -> None:
        valid_students = []

        # --- Stage 1 & 2: Preprocess and Augment sequentially on CPU ---
        for student in chunk:
            self.stats["total"] += 1
            student_id = student["student_id"]
            photo_path = student["photo_path"]

            try:
                image_hash = compute_image_hash(photo_path)
                self.audit.log_enrollment_start(student_id, image_hash)

                img = safe_imread(photo_path)
                with self.profiler.time_stage("preprocess_quality"):
                    result = self.preprocessor.preprocess(img)
                    aligned_face = result.aligned_face
                    quality_flagged = result.quality.status == "FLAG"

                if result.quality.status == "PASS":
                    self.stats["source_quality_pass"] += 1
                elif result.quality.status == "FLAG":
                    self.stats["source_quality_flag"] += 1

                source_embedding = self.validator.get_embedding(aligned_face)

                restoration_applied = False
                if (
                    self._restoration_enabled
                    and self.restorer is not None
                    and result.quality.status == self._restoration_apply_on
                ):
                    self.stats["restoration_attempted"] += 1
                    rest_result = self.restorer.restore(aligned_face)
                    if rest_result.applied and rest_result.restored_face is not None:
                        restored_embedding = self.validator.get_embedding(rest_result.restored_face)
                        cosine_sim = float(np.dot(source_embedding, restored_embedding))
                        identity_drop = 1.0 - cosine_sim
                        if identity_drop <= self._restoration_max_sim_drop:
                            aligned_face = rest_result.restored_face
                            source_embedding = restored_embedding
                            restoration_applied = True
                            self.stats["restoration_applied"] += 1
                        else:
                            self.stats["restoration_rollback"] += 1

                source_tag = "source_restored" if restoration_applied else "source_raw"
                all_candidates = [(source_tag, aligned_face)]
                with self.profiler.time_stage("tier1_augment"):
                    all_candidates.extend(self.tier1.augment(aligned_face))

                if self.tier2 is not None:
                    try:
                        with self.profiler.time_stage("tier2_augment"):
                            all_candidates.extend(
                                self.tier2.augment(aligned_face, quality_flagged=quality_flagged)
                            )
                    except Exception as e:
                        logger.warning("Tier-2 failed for %s: %s", student_id, e)

                # BUG-10 fix: Run 3DDFA_V2 for hard-yaw variants if enabled
                if self._tier2_3ddfa is not None:
                    try:
                        with self.profiler.time_stage("3ddfa_v2_augment"):
                            ddfa_variants = self._tier2_3ddfa.augment(aligned_face)  # type: ignore[union-attr]
                            all_candidates.extend(ddfa_variants)
                        logger.debug(
                            "3DDFA_V2 added %d hard-yaw variants for %s",
                            len(ddfa_variants),
                            student_id,
                        )
                    except Exception as e:
                        logger.warning("3DDFA_V2 failed for %s: %s", student_id, e)

                if self.compositor is not None and self.compositor.is_available():
                    try:
                        with self.profiler.time_stage("compositor_augment"):
                            bg_variants = self.compositor.augment(aligned_face)
                            all_candidates.extend(bg_variants)
                    except Exception as e:
                        logger.warning("Compositor failed for %s: %s", student_id, e)

                source_cvl = None
                if self.cvlface_validator.is_available():
                    source_cvl = self.cvlface_validator.get_embedding(aligned_face)

                valid_students.append(
                    {
                        "student": student,
                        "source_embedding": source_embedding,
                        "source_cvl": source_cvl,
                        "all_candidates": all_candidates,
                    }
                )

            except QualityRejectionError as e:
                self.stats["failed_detection"] += 1
                self.stats["source_quality_reject"] += 1
                self.audit.log_enrollment_failed(student_id, str(e))
                # The audit log pseudonymises student ids for DPDP compliance,
                # so it cannot tell an operator *who* to re-photograph. Every
                # non-enrolled student therefore also goes to the review queue,
                # which is the operator-facing artifact.
                review_queue.add(student, f"source_quality: {e}")
            except SpoofReviewRequiredError as e:
                self.stats["spoof_review_queued"] += 1
                review_queue.add(student, str(e))
                self.audit.log_enrollment_failed(student_id, f"manual_review: {e}")
            except ValueError as e:
                self.stats["failed_detection"] += 1
                self.audit.log_enrollment_failed(student_id, str(e))
                review_queue.add(student, f"detection_failed: {e}")
            except Exception as e:
                self.stats["failed_other"] += 1
                self.audit.log_enrollment_failed(student_id, f"unexpected: {type(e).__name__}")
                logger.error("Unexpected error for %s: %s", student_id, e)
                review_queue.add(student, f"unexpected_error: {type(e).__name__}: {e}")

        if not valid_students:
            return

        # --- Stage 3: Batch validate across entire chunk on GPU ---
        flat_faces = []
        for sdata in valid_students:
            for _name, img in sdata["all_candidates"]:
                flat_faces.append(img)

        # 1 massive GPU forward pass
        with self.profiler.time_stage("gpu_batch_validate"):
            primary_embs = self.validator.get_embeddings_batch(flat_faces)
            secondary_embs = None
            if self.cvlface_validator.is_available():
                secondary_embs = self.cvlface_validator.get_embeddings_batch(flat_faces)

        offset = 0
        for sdata in valid_students:
            student = sdata["student"]
            student_id = student["student_id"]
            source_embedding = sdata["source_embedding"]
            source_cvl = sdata["source_cvl"]
            candidates = sdata["all_candidates"]
            num_cands = len(candidates)

            cand_embs = primary_embs[offset : offset + num_cands]
            cand_cvl_embs = (
                secondary_embs[offset : offset + num_cands] if secondary_embs is not None else None
            )
            offset += num_cands

            sims = np.dot(cand_embs, source_embedding)
            accepted = []
            rejected = []
            accepted_embs = [source_embedding]

            for i, (name, img) in enumerate(candidates):
                sim = float(sims[i])
                if sim >= self.validator.threshold:
                    if cand_cvl_embs is not None and source_cvl is not None:
                        cvl_sim = float(np.dot(cand_cvl_embs[i], source_cvl))
                        if cvl_sim >= self.cvlface_validator._threshold:
                            accepted.append((name, img, sim))
                            accepted_embs.append(cand_embs[i])
                        else:
                            rejected.append((name, img, sim))
                    else:
                        accepted.append((name, img, sim))
                        accepted_embs.append(cand_embs[i])
                else:
                    rejected.append((name, img, sim))

            num_accepted = len(accepted)
            num_rejected = len(rejected)
            self.stats["total_variants_accepted"] += num_accepted
            self.stats["total_variants_rejected"] += num_rejected

            if num_accepted < min_variants:
                self.stats["low_variant_count"] += 1
                # min_valid_variants is an alert, not a gate: a student with a
                # single accepted variant is still enrolled, and k sub-centers
                # are then padded from that one vector. Record who, so a thin
                # enrolment is visible in the bundle instead of only in a log
                # line that scrolls past.
                self.stats.setdefault("low_variant_students", []).append(
                    {"student_id": student_id, "accepted": num_accepted,
                     "required": min_variants}
                )
                self.audit.log_low_variant_alert(student_id, num_accepted, min_variants)

            if num_accepted == 0:
                self.stats["failed_detection"] += 1
                self.audit.log_enrollment_failed(student_id, "No valid variants produced")
                review_queue.add(
                    student,
                    "no_valid_variants: every augmented variant failed the "
                    "identity-similarity check",
                )
                continue

            # Stage 4: Save
            if save_variants_dir:
                self._save_student_variants(
                    student_id=student_id,
                    name=student.get("name", ""),
                    roll_number=student.get("roll_number", ""),
                    all_candidates=candidates,
                    accepted=accepted,
                    rejected=rejected,
                    root_dir=save_variants_dir,
                )

            # Stage 5 & 6: Aggregate & FAISS
            try:
                with self.profiler.time_stage("subcenter_aggregate"):
                    self.aggregator.add_student(
                        student_id=student_id,
                        name=student.get("name", ""),
                        roll_number=student.get("roll_number", ""),
                        branch=student.get("branch", ""),
                        year=int(student.get("year", 0) or 0),
                        section=student.get("section", ""),
                        dob=student.get("dob", ""),
                        augmentation_used=True,
                        embeddings=accepted_embs,
                        source_quality_score=1.0,
                    )

                # Stage 7: DB Write
                if self._db is not None:
                    db_metadata = {
                        "branch": student.get("branch", ""),
                        "year": int(student.get("year", 0)),
                        "section": student.get("section", ""),
                        "dob": student.get("dob", ""),
                    }
                    with self.profiler.time_stage("hub_db_write"):
                        self._db.enroll_student(
                            student_id=student_id,
                            name=student.get("name", ""),
                            roll_number=student.get("roll_number", ""),
                            metadata=db_metadata,
                            embedding=accepted_embs,
                            session_version=self._session_version,
                        )

                self.stats["enrolled"] += 1

                mean_similarity = sum(sim for _, _, sim in accepted) / max(num_accepted, 1)
                self.audit.log_enrollment_complete(
                    student_id=student_id,
                    variant_count=num_accepted + num_rejected,
                    accepted_count=num_accepted,
                    rejected_count=num_rejected,
                    mean_similarity=mean_similarity,
                )

            except Exception as e:
                self.stats["failed_other"] += 1
                self.audit.log_enrollment_failed(student_id, f"db_or_faiss: {e}")
                logger.error("DB/FAISS error for %s: %s", student_id, e)

    def _save_student_variants(
        self,
        student_id: str,
        name: str,
        roll_number: str,
        all_candidates: list[tuple[str, np.ndarray]],
        accepted: list[tuple[str, np.ndarray, float]],
        rejected: list[tuple[str, np.ndarray, float]],
        root_dir: str,
    ) -> None:
        """Save all variant images to a per-student folder on disk."""
        folder_name = _safe_folder_name(roll_number, name, student_id)
        student_dir = os.path.join(root_dir, folder_name)

        accepted_dir = os.path.join(student_dir, "accepted")
        os.makedirs(accepted_dir, exist_ok=True)

        # --- Write accepted variants ---
        encode_params = [cv2.IMWRITE_JPEG_QUALITY, 95]
        for idx, (variant_name, img, _similarity) in enumerate(accepted):
            # Filename: 00_source.jpg, 01_brightness_up.jpg, …
            filename = f"{idx:02d}_{variant_name}.jpg"
            filepath = os.path.join(accepted_dir, filename)
            try:
                cv2.imwrite(filepath, img, encode_params)
            except cv2.error as e:
                logger.warning(
                    "Could not save variant %s for %s: %s",
                    variant_name,
                    student_id,
                    e,
                )

        # --- Write rejected variants ---
        if rejected:
            rejected_dir = os.path.join(student_dir, "rejected")
            os.makedirs(rejected_dir, exist_ok=True)
            for idx, (variant_name, img, _similarity) in enumerate(rejected):
                if img is not None:
                    filename = f"{idx:02d}_{variant_name}.jpg"
                    filepath = os.path.join(rejected_dir, filename)
                    try:
                        cv2.imwrite(filepath, img, encode_params)
                    except cv2.error:
                        pass

        # --- Write a similarity score manifest ---
        # A plain text file so you can open it in any editor
        manifest_lines = [
            f"# Variant similarity scores for {name or student_id} ({roll_number})",
            f"# Identity threshold: {self.validator.threshold:.2f}",
            f"# Accepted: {len(accepted)}   Rejected: {len(rejected)}",
            "",
        ]
        for idx, (variant_name, _, similarity) in enumerate(accepted):
            manifest_lines.append(f"{idx:02d}_accepted  {variant_name:<28}  sim={similarity:.4f}")
        for idx, (variant_name, _, similarity) in enumerate(rejected):
            manifest_lines.append(
                f"{idx:02d}_rejected  {variant_name:<28}  sim={similarity:.4f}  (below threshold)"
            )

        manifest_path = os.path.join(student_dir, "variants_manifest.txt")
        try:
            with open(manifest_path, "w", encoding="utf-8") as f:
                f.write("\n".join(manifest_lines) + "\n")
        except OSError as e:
            logger.warning("Could not write manifest for %s: %s", student_id, e)

        logger.debug(
            "Saved %d accepted variant images for %s -> %s",
            len(accepted),
            student_id,
            student_dir,
        )

    # =========================================================================
    # PRIVATE — SUMMARY PRINT
    # =========================================================================

    def _print_summary(self) -> None:
        """Print enrollment summary to console."""
        s = self.stats
        total_variants = s["total_variants_accepted"] + s["total_variants_rejected"]
        accept_rate = s["total_variants_accepted"] / max(1, total_variants)
        avg_variants = s["total_variants_accepted"] / max(1, s["enrolled"])
        duration = s.get("duration_seconds", 0)

        mins = int(duration // 60)
        secs = int(duration % 60)

        print(f"\n{'=' * 60}")
        print("EAP ENROLLMENT COMPLETE")
        print(f"  Students processed   : {s['total']}")
        print(f"  Successfully enrolled: {s['enrolled']}")
        print(f"  Failed (detection)   : {s['failed_detection']}")
        print(f"  Failed (other)       : {s['failed_other']}")
        print(f"  Low variant alerts   : {s['low_variant_count']}")
        print(f"  Variant accept rate  : {accept_rate:.1%}")
        print(f"  Avg variants/student : {avg_variants:.1f}")
        print(f"  Duration             : {mins}m {secs}s")
        if s.get("skipped_checkpoint", 0) > 0:
            print(f"  Resumed from student : {s['skipped_checkpoint']}")
        print(f"{'=' * 60}\n")
