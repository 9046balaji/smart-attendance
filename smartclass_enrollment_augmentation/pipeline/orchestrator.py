"""
SmartClass EAP — Pipeline Orchestrator

Coordinates all pipeline stages for student enrollment:
1. Load and validate source image
2. Detect face, align to 112x112, assess quality
3. Run Tier-1 classical augmentation (10 variants)
4. Run Tier-2 pose/geometry synthesis (~15 variants)
5. Run Tier-3 generative augmentation (optional, ~20 variants)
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
import stat
import tempfile as _tempfile
import time
from datetime import datetime, timezone

import cv2
import numpy as np
from tqdm import tqdm

from hub.cvlface_validator import CVLFaceValidator
from pipeline.checkpoint_manager import CheckpointManager
from pipeline.embedding_aggregator import EmbeddingAggregator
from pipeline.identity_validator import IdentityValidator
from pipeline.preprocessor import FacePreprocessor, SpoofReviewRequired
from pipeline.restoration import FaceRestorer, RestoreFormerPlusPlusRestorer
from pipeline.tier1_classical import Tier1Augmentor, Tier1Config
from pipeline.tier2_pose import Tier2Config, Tier2PoseSynthesizer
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

        self._path = os.path.join(output_dir, "manual_review_queue.csv")
        self._file = open(self._path, "w", newline="", encoding="utf-8")
        self._writer = csv.writer(self._file)
        self._writer.writerow(
            ["student_id", "name", "roll_number", "photo_path", "reason", "timestamp"]
        )
        self._count = 0

    def add(self, student: dict, reason: str) -> None:
        from datetime import datetime, timezone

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
            db_url
            or config.get("database", {}).get("url")
            or os.environ.get("DATABASE_URL")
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

        # Seed global numpy RNG for reproducibility (hard constraint)
        self._seed = pipeline_cfg["random_seed"]
        np.random.seed(self._seed)

        use_gpu = pipeline_cfg.get("use_gpu", False)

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
            logger.info(
                "CVLFace secondary validator enabled (required=%s)", cvlface_required
            )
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
            logger.warning(
                "BackgroundCompositor unavailable or failed to initialize: %s", e
            )
            self.compositor = None

        # Initialize Tier-3 augmentor (optional, GPU required)
        # P1-4: Supports both cloud FLUX and local InstantID based on tier3.mode
        self.tier3 = None
        if pipeline_cfg.get("enable_tier3", False):
            tier3_raw = config.get("tier3", {})
            tier3_mode = tier3_raw.get("mode", "img2img")

            if tier3_mode == "local_instantid":
                # P1-4: Local GPU-based InstantID (~5s/student, $0 cost)
                try:
                    from pipeline.tier3_local_instantid import (
                        LocalInstantIDConfig,
                        Tier3LocalInstantID,
                    )

                    local_cfg_dict = tier3_raw.get("local_instantid", {})
                    local_cfg = LocalInstantIDConfig(
                        **{
                            k: v
                            for k, v in local_cfg_dict.items()
                            if k in LocalInstantIDConfig.__dataclass_fields__
                        }
                    )
                    # Forward shared settings
                    if "num_variants" in tier3_raw:
                        local_cfg.num_variants = tier3_raw["num_variants"]
                    if "seed" in tier3_raw:
                        local_cfg.seed = tier3_raw["seed"]
                    self.tier3 = Tier3LocalInstantID(config=local_cfg)
                    logger.info("Tier-3 mode: local_instantid (GPU)")
                except (ImportError, Exception) as e:
                    logger.warning("Tier-3 local InstantID unavailable: %s", e)
                    self.tier3 = None
            else:
                # Cloud FLUX API (original mode: 'img2img' or 't2i')
                try:
                    from pipeline.tier3_generative import (
                        Tier3Config,
                        Tier3GenerativeAugmentor,
                    )

                    tier3_cfg = Tier3Config(
                        **{
                            k: v
                            for k, v in tier3_raw.items()
                            if k in Tier3Config.__dataclass_fields__
                        }
                    )
                    self.tier3 = Tier3GenerativeAugmentor(config=tier3_cfg)
                    logger.info("Tier-3 mode: cloud FLUX (%s)", tier3_mode)
                except (ImportError, NotImplementedError) as e:
                    logger.warning("Tier-3 cloud FLUX unavailable: %s", e)
                    self.tier3 = None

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
        self._restoration_max_sim_drop = restoration_cfg.get(
            "max_similarity_drop", 0.03
        )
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
                logger.info(
                    "Face restoration enabled (apply_on=%s)", self._restoration_apply_on
                )
            else:
                logger.warning(
                    "Face restoration enabled in config but model unavailable"
                )
                self.restorer = None
            logger.warning(
                "Face restoration enabled in config but model unavailable"
            )
            self.restorer = None
            self._restoration_enabled = False

        # Initialize audit logger
        from pipeline.exceptions import SpoofReviewRequired
        self.audit = AuditLogger(config["logging"]["audit_log_path"])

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

        logger.info("EnrollmentOrchestrator initialized successfully")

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

        # Load all students into memory for indexing and checkpoint support
        students = list(load_student_csv(csv_path))

        # M-5: Deduplicate student_ids — keep first occurrence only
        seen_ids: set[str] = set()
        unique_students: list[dict] = []
        for student in students:
            sid = student["student_id"]
            if sid in seen_ids:
                logger.warning(
                    "Duplicate student_id '%s' in CSV — skipping second occurrence", sid
                )
                continue
            seen_ids.add(sid)
            unique_students.append(student)
        students = unique_students

        total = len(students)
        logger.info("Starting enrollment: %d students from %s", total, csv_path)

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
                logger.info(
                    "Resumed from checkpoint: skipping first %d students", start_idx
                )

        # Process students with progress bar
        min_variants = self.cfg["pipeline"]["min_valid_variants"]

        # rec.md §10 — Manual review queue for ambiguous spoof detections
        review_queue = _ManualReviewQueue(output_dir)

        for idx in tqdm(
            range(start_idx, total),
            desc="Enrolling students",
            initial=start_idx,
            total=total,
        ):
            student = students[idx]
            self.stats["total"] += 1

            try:
                self._enroll_single_student(
                    student,
                    min_variants,
                    save_variants_dir=save_variants_dir,
                )
            except QualityRejectionError as e:
                # M-3: Track quality rejections separately
                self.stats["failed_detection"] += 1
                self.stats["source_quality_reject"] += 1
                self.audit.log_enrollment_failed(student["student_id"], str(e))
                logger.warning(
                    "Student %s quality-rejected: %s", student["student_id"], e
                )
            except SpoofReviewRequired as e:
                # rec.md §10 — ambiguous spoof (screen/glare): queue for manual review
                self.stats["spoof_review_queued"] += 1
                review_queue.add(student, str(e))
                self.audit.log_enrollment_failed(student["student_id"], f"manual_review: {e}")
                logger.warning(
                    "Student %s → manual review queue: %s", student["student_id"], e
                )
            except ValueError as e:
                self.stats["failed_detection"] += 1
                self.audit.log_enrollment_failed(student["student_id"], str(e))
                logger.warning("Student %s failed: %s", student["student_id"], e)
            except Exception as e:
                self.stats["failed_other"] += 1
                self.audit.log_enrollment_failed(
                    student["student_id"], f"unexpected: {type(e).__name__}"
                )
                logger.error(
                    "Unexpected error for student %s: %s",
                    student["student_id"],
                    e,
                    exc_info=True,
                )

            # Checkpoint if needed
            if checkpoint_mgr.should_checkpoint(self.stats["total"]):
                checkpoint_mgr.save_checkpoint(
                    last_student_index=idx,
                    faiss_index=self.aggregator.index,
                    student_map=self.aggregator.student_map,
                    stats=self.stats,
                )

        # Finalize
        duration = time.time() - start_time
        self.stats["duration_seconds"] = duration

        # Close and report manual review queue
        review_queue.close()
        if review_queue.count > 0:
            logger.info(
                "Manual review queue: %d student(s) written to %s",
                review_queue.count,
                review_queue.path,
            )
            print(f"[EAP] Manual review required : {review_queue.path}  ({review_queue.count} students)")

        # Save FAISS bundle
        bundle_path = self.aggregator.save_bundle(output_dir)

        # Generate enrollment report
        report_path = os.path.join(output_dir, "enrollment_report.html")
        generate_enrollment_report(
            student_stats=self.aggregator.get_student_stats(),
            pipeline_stats=self.stats,
            output_path=report_path,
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
        )

        # Clear checkpoint on success
        checkpoint_mgr.clear_checkpoint()

        # Clean up Tier-2 resources
        if self.tier2 is not None:
            self.tier2.close()

        self._print_summary()

        if save_variants_dir:
            print(
                f"[EAP] Variant images saved to: {os.path.abspath(save_variants_dir)}"
            )

        return bundle_path

    # =========================================================================
    # PRIVATE — SINGLE STUDENT
    # =========================================================================

    def _enroll_single_student(
        self,
        student: dict,
        min_variants: int,
        save_variants_dir: str | None = None,
    ) -> None:
        """Process a single student through the full augmentation pipeline.

        All intermediate images live only in memory (numpy arrays).
        If *save_variants_dir* is provided, accepted and rejected images
        are written to disk after identity validation.

        Args:
            student: Dict with student_id, name, roll_number, photo_path.
            min_variants: Minimum valid variants required (alert if below).
            save_variants_dir: Root directory for per-student variant folders.
                               None means no images are written to disk.

        Raises:
            ValueError: If the source image fails preprocessing.
        """
        student_id = student["student_id"]
        photo_path = student["photo_path"]
        name = student.get("name", "")
        roll_number = student.get("roll_number", "")
        branch = student.get("branch", "")
        year = student.get("year", 0)
        section = student.get("section", "")
        dob = student.get("dob", "")

        # Log enrollment start (image hash only — no PII in audit trail)
        image_hash = compute_image_hash(photo_path)
        self.audit.log_enrollment_start(student_id, image_hash)

        # --- Stage 1: Preprocess ---
        img = safe_imread(photo_path)
        result = self.preprocessor.preprocess(img)
        aligned_face = result.aligned_face  # 112x112 BGR, RAM only
        quality_flagged = result.quality.status == "FLAG"
        if quality_flagged:
            logger.debug(
                "Source for %s flagged (%s) — using conservative Tier-2 settings",
                student_id,
                result.quality.reason,
            )

        # Get source embedding for identity checks
        source_embedding = self.validator.get_embedding(aligned_face)

        # Track source quality status
        if result.quality.status == "PASS":
            self.stats["source_quality_pass"] += 1
        elif result.quality.status == "FLAG":
            self.stats["source_quality_flag"] += 1

        # --- Stage 1b: Conditional restoration (feature-flagged) ---
        restoration_applied = False
        if (
            self._restoration_enabled
            and self.restorer is not None
            and result.quality.status == self._restoration_apply_on
        ):
            self.stats["restoration_attempted"] += 1
            rest_result = self.restorer.restore(aligned_face)
            if rest_result.applied and rest_result.restored_face is not None:
                # Identity guardrail: check if restoration preserves identity
                restored_embedding = self.validator.get_embedding(
                    rest_result.restored_face
                )
                # C-5: Renamed from 'sim_drop' to 'cosine_sim' to prevent
                # semantic confusion — this is the raw similarity, not the drop.
                cosine_sim = float(np.dot(source_embedding, restored_embedding))
                identity_drop = 1.0 - cosine_sim
                if identity_drop <= self._restoration_max_sim_drop:
                    # Restoration accepted — use restored face as source
                    aligned_face = rest_result.restored_face
                    source_embedding = restored_embedding
                    restoration_applied = True
                    self.stats["restoration_applied"] += 1
                    logger.debug(
                        "Restoration applied for %s (cosine_sim=%.3f, drop=%.4f)",
                        student_id,
                        cosine_sim,
                        identity_drop,
                    )
                else:
                    # Rollback: identity degradation too high
                    self.stats["restoration_rollback"] += 1
                    logger.debug(
                        "Restoration rolled back for %s (cosine_sim=%.3f, drop=%.4f > max %.4f)",
                        student_id,
                        cosine_sim,
                        identity_drop,
                        self._restoration_max_sim_drop,
                    )

        # --- Stage 2: Augment ---
        # Track source provenance
        source_tag = "source_restored" if restoration_applied else "source_raw"
        all_candidates: list[tuple[str, np.ndarray]] = []
        all_candidates.append((source_tag, aligned_face))

        # Tier-1: 10 classical variants
        all_candidates.extend(self.tier1.augment(aligned_face))

        # Tier-2: ~15 pose/geometry variants (if enabled)
        if self.tier2 is not None:
            try:
                all_candidates.extend(
                    self.tier2.augment(
                        aligned_face,
                        quality_flagged=quality_flagged,
                    )
                )
            except Exception as e:
                logger.warning(
                    "Tier-2 failed for %s: %s — continuing with Tier-1 only",
                    student_id,
                    e,
                )

        # Background Compositor — student face composited onto classroom reference photos
        # MI-3: Removed redundant hasattr — self.compositor is always set in __init__
        if self.compositor is not None and self.compositor.is_available():
            try:
                bg_variants = self.compositor.augment(aligned_face)
                all_candidates.extend(bg_variants)
                logger.debug(
                    "BackgroundCompositor: %d variants for student %s",
                    len(bg_variants),
                    student_id,
                )
            except Exception as e:
                logger.warning(
                    "BackgroundCompositor failed for %s: %s — continuing without background variants",
                    student_id,
                    e,
                )

        # Tier-3: ~20 generative variants (if enabled and available)
        if self.tier3 is not None:
            try:
                all_candidates.extend(self.tier3.augment(aligned_face))
            except NotImplementedError:
                pass
            except Exception as e:
                logger.warning(
                    "Tier-3 failed for %s: %s — continuing without generative variants",
                    student_id,
                    e,
                )

        # --- Stage 3: Validate identity (primary MobileFaceNet) ---
        accepted, rejected = self.validator.batch_validate(
            source_embedding, all_candidates
        )

        # --- Stage 3b: Secondary validation (CVLFace) if available ---
        if self.cvlface_validator.is_available():
            # Get CVLFace embedding of source for secondary validation
            # Need to use the original aligned face, not the MobileFaceNet embedding
            source_embedding_cvl = self.cvlface_validator.get_embedding(aligned_face)
            if source_embedding_cvl is not None:
                # Apply secondary validation only on primary-accepted candidates
                # Format: list of (name, image, primary_similarity)
                accepted_with_sim = list(accepted)
                still_accepted, additionally_rejected = (
                    self.cvlface_validator.batch_validate_secondary(
                        source_embedding_cvl, accepted_with_sim
                    )
                )
                # Move additionally rejected to rejected list
                rejected.extend(additionally_rejected)
                # Keep (name, image, similarity) tuple shape intact for downstream logic
                accepted = still_accepted
                logger.debug(
                    "CVLFace secondary validation: %d additionally rejected",
                    len(additionally_rejected),
                )

        num_accepted = len(accepted)
        num_rejected = len(rejected)

        self.stats["total_variants_accepted"] += num_accepted
        self.stats["total_variants_rejected"] += num_rejected

        # Check minimum variant threshold
        if num_accepted < min_variants:
            self.stats["low_variant_count"] += 1
            self.audit.log_low_variant_alert(student_id, num_accepted, min_variants)
            logger.warning(
                "Student %s: only %d valid variants (< %d minimum)",
                student_id,
                num_accepted,
                min_variants,
            )

        if num_accepted == 0:
            raise ValueError(f"No valid variants produced for student {student_id}")

        # --- Stage 4 (optional): Save variant images to disk ---
        if save_variants_dir:
            self._save_student_variants(
                student_id=student_id,
                name=name,
                roll_number=roll_number,
                all_candidates=all_candidates,
                accepted=accepted,
                rejected=rejected,
                root_dir=save_variants_dir,
            )

        # --- Stage 5: Extract embeddings ---
        embeddings: list[np.ndarray] = [source_embedding]
        external_weights: list[float] = [10.0]  # Heavy anchor on true source
        augmentation_used = False
        for variant_name, img_variant, sim_score in accepted:
            if not variant_name.startswith("source"):
                embeddings.append(self.validator.get_embedding(img_variant))
                external_weights.append(float(sim_score))
                augmentation_used = True  # C-3: moved inside if block

        # --- Stage 6: Add to FAISS (flat bundle) ---
        quality_score = result.quality.confidence
        self.aggregator.add_student(
            student_id=student_id,
            name=name,
            roll_number=roll_number,
            branch=branch,
            year=year,
            section=section,
            dob=dob,
            augmentation_used=augmentation_used,
            embeddings=embeddings,
            source_quality_score=quality_score,
            external_weights=external_weights,
        )

        # --- Stage 7 (optional): Dual-write to Hub database ---
        # This persists ALL individual variant embeddings to PostgreSQL+pgvector
        # so the EdgeCompiler can produce section-specific FAISS bundles later.
        # The EmbeddingAggregator centroid-merges them into one vector; the Hub
        # keeps every variant separately for temporal versioning.
        if self._db is not None:
            try:
                # Upsert student hierarchy and record (if year/section info present)
                if year and branch and section:
                    self._db.upsert_student_hierarchy(
                        year=int(year),
                        branch=branch,
                        section=section,
                        student_data={
                            "student_id": student_id,
                            "name": name,
                            "roll_number": roll_number,
                            "dob": dob,
                        },
                    )

                # C-4: Pass the actual recognizer model name, not the DB default
                count = self._db.add_face_embeddings(
                    student_id=student_id,
                    embeddings=embeddings,
                    session_timestamp=datetime.now(timezone.utc),
                    quality_score=float(quality_score),
                    variant_count=len(all_candidates),
                    source_img_hash=image_hash,
                    model_version=os.path.basename(self.cfg["models"]["recognizer"]),
                    session_version=self._session_version,
                )
                logger.debug(
                    "Hub dual-write: stored %d embeddings for %s (session_v%d)",
                    count,
                    student_id,
                    self._session_version,
                )
            except Exception as e:
                # Hub write failure is non-fatal — FAISS bundle is still valid
                logger.warning(
                    "Hub dual-write failed for %s: %s — FAISS bundle unaffected",
                    student_id,
                    e,
                )

        # Compute mean similarity for audit log
        similarities = [sim for _, _, sim in accepted]
        mean_sim = float(np.mean(similarities)) if similarities else 0.0

        self.audit.log_enrollment_complete(
            student_id=student_id,
            variant_count=len(all_candidates),
            accepted_count=num_accepted,
            rejected_count=num_rejected,
            mean_similarity=mean_sim,
        )

        self.stats["enrolled"] += 1

    # =========================================================================
    # PUBLIC — INCREMENTAL ENROLLMENT
    # =========================================================================

    def enroll_batch_incremental(
        self,
        csv_path: str,
        output_dir: str,
        save_variants_dir: str | None = None,
        session_version: int = 1,
        resume: bool = False,
    ) -> str:
        """Process only students NOT already in the Hub database.

        Reads the CSV manifest and skips students whose student_id already
        exists in the Hub database (regardless of session). Only newly added
        students (no Hub record) are enrolled.

        Use this for adding mid-year transfers or newly admitted students to
        an existing section without re-processing everyone.

        Requires Hub database (DATABASE_URL or db_url in config). If the Hub
        is not connected, this method falls back to full `enroll_batch()` with
        a warning.

        Args:
            csv_path:          Path to students.csv manifest.
            output_dir:        Directory to write the FAISS bundle.
            save_variants_dir: Optional directory for per-student variant images.
            session_version:   Temporal session number for this enrollment run.
            resume:            If True, resume from checkpoint (M-2 fix).

        Returns:
            Absolute path to output_dir.
        """
        self._session_version = session_version

        if self._db is None:
            logger.warning(
                "Hub database not connected — incremental mode unavailable. "
                "Falling back to full batch enrollment."
            )
            # M-2: Forward resume flag to prevent silent data loss
            return self.enroll_batch(
                csv_path,
                output_dir,
                resume=resume,
                save_variants_dir=save_variants_dir,
            )

        students = list(load_student_csv(csv_path))
        total = len(students)

        # Q-3: Single batch query instead of N individual get_student() calls
        enrolled_ids = self._db.get_enrolled_student_ids()
        new_students = [s for s in students if s["student_id"] not in enrolled_ids]
        skipped = total - len(new_students)
        logger.info(
            "Incremental enrollment: %d total, %d already enrolled (skipping), "
            "%d new students to process",
            total,
            skipped,
            len(new_students),
        )

        if not new_students:
            logger.info("All students already enrolled — nothing to do")
            return os.path.abspath(output_dir)

        # Write a temporary CSV for just the new students so enroll_batch()
        # can be reused (it reads from a CSV path, not a list)
        import csv as _csv

        # M-4: Write temp CSV to output_dir (controlled location) with
        # restrictive permissions to protect PII (student names, DOBs).
        os.makedirs(output_dir, exist_ok=True)
        fd, tmp_path = _tempfile.mkstemp(suffix=".csv", dir=output_dir)
        try:
            os.chmod(tmp_path, stat.S_IRUSR | stat.S_IWUSR)  # 0o600
        except OSError:
            pass  # Best-effort on Windows
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as tmp:
                writer = _csv.DictWriter(tmp, fieldnames=new_students[0].keys())
                writer.writeheader()
                writer.writerows(new_students)

            result = self.enroll_batch(
                csv_path=tmp_path,
                output_dir=output_dir,
                resume=resume,
                save_variants_dir=save_variants_dir,
            )
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

        return result

    # =========================================================================
    # PRIVATE — VARIANT SAVING
    # =========================================================================

    def update_student(
        self,
        student_data: dict,
        output_dir: str,
        session_version: int = 2,
        save_variants_dir: str | None = None,
    ) -> None:
        """Re-enroll a single student with a new photo (temporal face update).

        Processes one student through the full pipeline and stores the new
        embeddings in the Hub with the given session_version. Old session
        embeddings remain active (supporting identity drift across both
        the old and new appearance).

        Args:
            student_data:    Dict with student_id, photo_path, name, etc.
            output_dir:      Directory to write updated FAISS bundle.
            session_version: Session number for the new enrollment (default 2).
            save_variants_dir: Optional directory for variant images.
        """
        self._session_version = session_version
        min_variants = self.cfg["pipeline"]["min_valid_variants"]
        try:
            self._enroll_single_student(
                student_data,
                min_variants,
                save_variants_dir=save_variants_dir,
            )
            logger.info(
                "Student %s updated (session_v%d)",
                student_data["student_id"],
                session_version,
            )
        except Exception as e:
            logger.error(
                "Failed to update student %s: %s",
                student_data["student_id"],
                e,
                exc_info=True,
            )
            raise
        finally:
            # M-7: Ensure Tier-2 resources are released after single-student updates
            if self.tier2 is not None:
                self.tier2.close()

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
            manifest_lines.append(
                f"{idx:02d}_accepted  {variant_name:<28}  sim={similarity:.4f}"
            )
        for idx, (variant_name, _, similarity) in enumerate(rejected):
            manifest_lines.append(
                f"{idx:02d}_rejected  {variant_name:<28}  sim={similarity:.4f}  "
                f"(below threshold)"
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

        print(f"\n{'='*60}")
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
        print(f"{'='*60}\n")
