"""
SmartClass EAP — Drift Healer (P1-3)

DBSCAN-based self-healing worker that detects and removes drifted face
embeddings from the Hub database. Identity templates can drift over time due to:

  1. Poor-quality augmented variants that passed quality gates marginally
  2. Model inference noise across different enrollment sessions
  3. Lighting/camera changes between enrollment and re-enrollment

HOW IT WORKS:
  - For each active student, load all active face embeddings from the Hub.
  - Cluster embeddings using DBSCAN (eps, min_samples from config).
  - Identify outlier points (label == -1) as drifted embeddings.
  - If drift_ratio > max_drift_ratio: flag the student for re-enrollment.
  - If auto_heal is True: deactivate drifted embeddings in the database.
  - Generate a healingreport as JSON/JSONL for audit compliance.

USAGE:
    # Run as standalone CLI worker:
    python -m hub.drift_healer --target 2026/CSE/A --dry-run

    # Scheduled via cron (nightly):
    python -m hub.drift_healer --target ALL --auto-heal

    # Python API:
    from hub.drift_healer import DriftHealer
    healer = DriftHealer(db_manager=db, config=config)
    report = healer.heal_section("2026/CSE/A", dry_run=False)

DEPENDENCIES:
    scikit-learn (DBSCAN), numpy, hub.database_manager
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────────────────────────────────────


@dataclass
class DriftHealerConfig:
    """Configuration for the DBSCAN drift healer.

    Attributes:
        eps: DBSCAN neighbourhood radius in cosine distance space.
             Default 0.30 means two embeddings are neighbours if
             cosine_distance < 0.30  (i.e. cosine_similarity > 0.70).
        min_samples: Minimum cluster size for DBSCAN core points.
                     Must be >= 2 (single-point clusters are trivially dense).
        max_drift_ratio: If more than this fraction of a student's embeddings
                         are outliers, flag for re-enrollment instead of healing.
        auto_heal: If True, automatically deactivate drifted embeddings.
                   If False, only generate a report (dry run).
        min_embeddings: Skip students with fewer embeddings than this
                        (DBSCAN needs enough points to cluster meaningfully).
        report_dir: Directory for healing reports (JSONL).
    """

    eps: float = 0.30
    min_samples: int = 3
    max_drift_ratio: float = 0.40
    auto_heal: bool = False
    min_embeddings: int = 5
    report_dir: str = "./faiss_bundle/healing_reports/"


# ──────────────────────────────────────────────────────────────────────────────
# DRIFT HEALER
# ──────────────────────────────────────────────────────────────────────────────


class DriftHealer:
    """DBSCAN-based self-healing worker for identity template drift.

    Analyses per-student embedding clusters and identifies outlier vectors
    that have drifted from the identity manifold. Can either report drift
    (dry-run) or automatically deactivate drifted embeddings (auto-heal).
    """

    def __init__(
        self,
        db_manager,
        config: DriftHealerConfig | None = None,
    ) -> None:
        """Initialize the drift healer.

        Args:
            db_manager: An instance of hub.database_manager.DatabaseManager.
            config: Optional configuration. If None, uses defaults.
        """
        self._db = db_manager
        self._config = config or DriftHealerConfig()
        self._ensure_report_dir()
        logger.info(
            "DriftHealer initialized (eps=%.2f, min_samples=%d, auto_heal=%s)",
            self._config.eps,
            self._config.min_samples,
            self._config.auto_heal,
        )

    def _ensure_report_dir(self) -> None:
        """Create the healing report directory if it doesn't exist."""
        os.makedirs(self._config.report_dir, exist_ok=True)

    def heal_section(
        self,
        section_path: str,
        dry_run: bool | None = None,
    ) -> dict:
        """Run drift healing for all students under a section path.

        Args:
            section_path: Hierarchy path (e.g. "2026/CSE/A") or "ALL".
            dry_run: Override auto_heal setting. If True, never deactivates.

        Returns:
            Summary dict with healing statistics and per-student results.
        """
        from sklearn.cluster import DBSCAN

        effective_dry_run = dry_run if dry_run is not None else (not self._config.auto_heal)
        logger.info(
            "Starting drift healing for '%s' (dry_run=%s)",
            section_path,
            effective_dry_run,
        )

        # Fetch all active embeddings for target
        embeddings_by_student = self._db.get_active_embedding_rows_for_target(section_path)

        results = []
        total_drifted = 0
        total_deactivated = 0
        total_flagged = 0

        for student_id, emb_rows in embeddings_by_student.items():
            n_embeddings = len(emb_rows)

            # Skip students with too few embeddings for meaningful DBSCAN
            if n_embeddings < self._config.min_embeddings:
                logger.debug(
                    "Skipping %s: only %d embeddings (min=%d)",
                    student_id,
                    n_embeddings,
                    self._config.min_embeddings,
                )
                results.append(
                    {
                        "student_id": student_id,
                        "status": "skipped",
                        "reason": "too_few_embeddings",
                        "n_embeddings": n_embeddings,
                    }
                )
                continue

            # Extract vectors and run DBSCAN
            vectors = np.array([row["vector"] for row in emb_rows], dtype=np.float32)

            # DBSCAN with cosine metric — eps in cosine distance space
            # cosine_distance = 1 - cosine_similarity
            clusterer = DBSCAN(
                eps=self._config.eps,
                min_samples=self._config.min_samples,
                metric="cosine",
            )
            labels = clusterer.fit_predict(vectors)

            # Outliers have label == -1
            outlier_mask = labels == -1
            n_outliers = int(outlier_mask.sum())
            n_clusters = len(set(labels) - {-1})
            drift_ratio = n_outliers / n_embeddings

            student_result = {
                "student_id": student_id,
                "n_embeddings": n_embeddings,
                "n_clusters": n_clusters,
                "n_outliers": n_outliers,
                "drift_ratio": round(drift_ratio, 4),
            }

            if n_outliers == 0:
                student_result["status"] = "healthy"
                student_result["action"] = "none"

            elif drift_ratio > self._config.max_drift_ratio:
                # Too many outliers — this student likely needs re-enrollment
                student_result["status"] = "flagged_for_reenrollment"
                student_result["action"] = "flag"
                student_result["reason"] = (
                    f"drift_ratio {drift_ratio:.2%} > max {self._config.max_drift_ratio:.2%}"
                )
                total_flagged += 1
                logger.warning(
                    "Student %s flagged for re-enrollment: %d/%d (%.1f%%) drifted",
                    student_id,
                    n_outliers,
                    n_embeddings,
                    drift_ratio * 100,
                )

            else:
                # Healable: deactivate outlier embeddings
                total_drifted += n_outliers
                outlier_indices = np.where(outlier_mask)[0].tolist()

                if effective_dry_run:
                    student_result["status"] = "drifted"
                    student_result["action"] = "would_deactivate"
                    student_result["outlier_indices"] = outlier_indices
                else:
                    # Deactivate drifted embeddings in DB
                    deactivated = self._deactivate_outlier_embeddings(
                        student_id,
                        emb_rows,
                        outlier_indices,
                    )
                    total_deactivated += deactivated
                    student_result["status"] = "healed"
                    student_result["action"] = "deactivated"
                    student_result["deactivated_count"] = deactivated
                    logger.info(
                        "Healed %s: deactivated %d drifted embeddings",
                        student_id,
                        deactivated,
                    )

            results.append(student_result)

        # Build summary
        summary = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "target": section_path,
            "dry_run": effective_dry_run,
            "config": {
                "eps": self._config.eps,
                "min_samples": self._config.min_samples,
                "max_drift_ratio": self._config.max_drift_ratio,
            },
            "stats": {
                "total_students": len(embeddings_by_student),
                "total_drifted_embeddings": total_drifted,
                "total_deactivated": total_deactivated,
                "total_flagged_for_reenrollment": total_flagged,
                "healthy": sum(1 for r in results if r.get("status") == "healthy"),
                "skipped": sum(1 for r in results if r.get("status") == "skipped"),
            },
            "students": results,
        }

        # Write report
        self._write_report(summary)
        logger.info(
            "Drift healing complete: %d students, %d drifted, %d deactivated, %d flagged",
            summary["stats"]["total_students"],
            total_drifted,
            total_deactivated,
            total_flagged,
        )
        return summary

    def _deactivate_outlier_embeddings(
        self,
        student_id: str,
        emb_rows: list[dict],
        outlier_indices: list[int],
    ) -> int:
        """Deactivate the embedding rows DBSCAN identified as outliers.

        Outlier indices are positions in the vector matrix built from
        ``emb_rows``, so deactivation must resolve them through the primary key
        carried on those same rows.

        A previous implementation re-queried the table with a different ORDER BY
        and indexed positionally into that second result set. The two orderings
        only coincide by luck, so it could deactivate healthy embeddings while
        leaving the drifted ones active — silently corrupting a student's
        template. Targeting by ``id`` removes the ordering dependency entirely.
        """
        # Ids stay in their native type (UUID under Postgres); never coerced.
        embedding_ids: list = []
        for idx in outlier_indices:
            if not (0 <= idx < len(emb_rows)):
                logger.warning(
                    "Outlier index %d out of range for %s (%d rows) — skipping",
                    idx,
                    student_id,
                    len(emb_rows),
                )
                continue
            row_id = emb_rows[idx].get("id")
            if row_id is None:
                logger.error(
                    "Embedding row for %s carries no id; refusing to deactivate "
                    "positionally. Upgrade hub.database_manager to a version that "
                    "returns row ids.",
                    student_id,
                )
                return 0
            embedding_ids.append(row_id)

        if not embedding_ids:
            return 0

        try:
            return self._db.deactivate_embeddings_by_id(embedding_ids)
        except Exception as e:
            logger.error(
                "Failed to deactivate embeddings for %s: %s",
                student_id,
                e,
            )
            return 0

    def _write_report(self, summary: dict) -> None:
        """Write healing report as a JSONL file for audit compliance."""
        timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        target_safe = summary["target"].replace("/", "_").replace("\\", "_")
        filename = f"healing_{target_safe}_{timestamp_str}.jsonl"
        filepath = os.path.join(self._config.report_dir, filename)

        try:
            with open(filepath, "w", encoding="utf-8") as f:
                # Write summary line
                f.write(
                    json.dumps(
                        {
                            "type": "summary",
                            **{k: v for k, v in summary.items() if k != "students"},
                        }
                    )
                    + "\n"
                )

                # Write per-student lines
                for student in summary.get("students", []):
                    f.write(json.dumps({"type": "student", **student}) + "\n")

            logger.info("Healing report written: %s", filepath)

        except OSError as e:
            logger.error("Failed to write healing report: %s", e)


# ──────────────────────────────────────────────────────────────────────────────
# CLI ENTRYPOINT
# ──────────────────────────────────────────────────────────────────────────────


def main():
    """CLI entrypoint for drift healing."""
    import argparse

    parser = argparse.ArgumentParser(
        description="SmartClass EAP — Drift Healer (P1-3)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m hub.drift_healer --target 2026/CSE/A --dry-run
  python -m hub.drift_healer --target ALL --auto-heal
  python -m hub.drift_healer --target 2026/CSE --eps 0.25 --min-samples 5
        """,
    )
    parser.add_argument(
        "--target",
        required=True,
        help="Section path (e.g. 2026/CSE/A) or ALL",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Report drift without deactivating (default)",
    )
    parser.add_argument(
        "--auto-heal",
        action="store_true",
        default=False,
        help="Automatically deactivate drifted embeddings",
    )
    parser.add_argument("--eps", type=float, default=0.30, help="DBSCAN eps (default: 0.30)")
    parser.add_argument(
        "--min-samples", type=int, default=3, help="DBSCAN min_samples (default: 3)"
    )
    parser.add_argument(
        "--max-drift-ratio",
        type=float,
        default=0.40,
        help="Max outlier ratio before flagging (default: 0.40)",
    )
    parser.add_argument(
        "--report-dir",
        default="./faiss_bundle/healing_reports/",
        help="Healing report output dir",
    )

    args = parser.parse_args()

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # Initialize database
    from hub.database_manager import DatabaseManager

    db = DatabaseManager()  # Uses DATABASE_URL env var

    config = DriftHealerConfig(
        eps=args.eps,
        min_samples=args.min_samples,
        max_drift_ratio=args.max_drift_ratio,
        auto_heal=args.auto_heal,
        report_dir=args.report_dir,
    )

    healer = DriftHealer(db_manager=db, config=config)
    effective_dry_run = args.dry_run or not args.auto_heal

    summary = healer.heal_section(args.target, dry_run=effective_dry_run)

    # Print summary
    stats = summary["stats"]
    print(f"\n{'=' * 60}")
    print(f"Drift Healing Report — {summary['target']}")
    print(f"{'=' * 60}")
    print(f"  Students analysed:    {stats['total_students']}")
    print(f"  Healthy:              {stats['healthy']}")
    print(f"  Drifted embeddings:   {stats['total_drifted_embeddings']}")
    print(f"  Deactivated:          {stats['total_deactivated']}")
    print(f"  Flagged for re-enroll:{stats['total_flagged_for_reenrollment']}")
    print(f"  Skipped (too few):    {stats['skipped']}")
    print(f"{'=' * 60}")

    db.close()


if __name__ == "__main__":
    main()
