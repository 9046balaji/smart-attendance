"""
SmartClass EAP — DPDP-Compliant Audit Logger

Writes append-only JSON-lines audit log with hashed student IDs.
No PII (names, images, raw biometrics) ever appears in the audit trail.
"""

import hashlib
import hmac
import json
import logging
import os
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class AuditLogger:
    """Append-only audit logger for DPDP Act 2023 compliance.

    Each log entry contains only:
    - student_id_hash (SHA-256 of student_id)
    - timestamp (UTC ISO 8601)
    - event type
    - numeric metadata (counts, scores — no images, no names)

    Attributes:
        log_path: Absolute path to the audit log file (.jsonl).
    """

    # Emit the unkeyed-pseudonymization warning at most once per process.
    _unkeyed_warning_emitted = False

    def __init__(self, log_path: str, pseudonym_key: str | None = None) -> None:
        """Initialize the audit logger.

        Args:
            log_path: Path to the .jsonl audit log file. Parent dirs created
                      automatically if they don't exist.
            pseudonym_key: Secret used to key HMAC pseudonymization of student
                      IDs. Defaults to the EAP_AUDIT_PSEUDONYM_KEY environment
                      variable. When absent, unkeyed SHA-256 is used and a
                      warning is emitted.

        Raises:
            OSError: If the log file cannot be created or opened.
        """
        self.log_path = log_path
        self._file_handle = None
        _key = pseudonym_key if pseudonym_key is not None else os.environ.get(
            "EAP_AUDIT_PSEUDONYM_KEY", ""
        )
        self._pseudonym_key = _key.encode("utf-8") if _key else None
        # M-6: os.path.dirname returns '' for bare filenames like 'audit.jsonl'
        log_dir = os.path.dirname(log_path)
        if log_dir:
            try:
                os.makedirs(log_dir, exist_ok=True)
            except OSError as e:
                raise OSError(f"Cannot create audit log directory: {e}") from e

        # MI-4: Keep file handle open for the lifetime of the logger
        # instead of re-opening on every write (significant for large batches).
        try:
            self._file_handle = open(self.log_path, "a", encoding="utf-8")
        except OSError as e:
            raise OSError(f"Cannot open audit log file: {e}") from e

    def _hash_id(self, student_id: str) -> str:
        """Pseudonymize a student ID for the audit trail.

        Uses HMAC-SHA256 keyed with ``EAP_AUDIT_PSEUDONYM_KEY`` when available.
        A plain SHA-256 digest is *not* adequate here: institutional roll
        numbers are short and highly structured (e.g. ``221FA18101``), so the
        entire ID space can be enumerated and matched against unkeyed hashes in
        seconds, which defeats the pseudonymization. The HMAC key is held
        outside the log, so possession of the log alone does not permit
        re-identification.

        Falls back to unkeyed SHA-256 when no key is configured, so existing
        deployments keep working — but warns once, because that mode provides
        no real protection.

        Args:
            student_id: Raw student identifier.

        Returns:
            Hex-encoded digest string.
        """
        if self._pseudonym_key:
            return hmac.new(
                self._pseudonym_key, student_id.encode("utf-8"), hashlib.sha256
            ).hexdigest()

        if not AuditLogger._unkeyed_warning_emitted:
            logger.warning(
                "Audit pseudonymization is UNKEYED (EAP_AUDIT_PSEUDONYM_KEY not set). "
                "Student IDs are a small structured space, so unkeyed SHA-256 digests "
                "are trivially reversible by enumeration. Set EAP_AUDIT_PSEUDONYM_KEY "
                "to a secret value for DPDP-grade pseudonymization."
            )
            AuditLogger._unkeyed_warning_emitted = True
        return hashlib.sha256(student_id.encode("utf-8")).hexdigest()

    @staticmethod
    def _hash_image(image_bytes: bytes) -> str:
        """Compute SHA-256 hash of image data for audit trail.

        Args:
            image_bytes: Raw bytes of the source image.

        Returns:
            Hex-encoded SHA-256 hash string.
        """
        return hashlib.sha256(image_bytes).hexdigest()

    def _write_entry(self, entry: dict) -> None:
        """Append a single JSON entry to the audit log.

        Args:
            entry: Dictionary to serialize as one JSON line.

        Raises:
            IOError: If the log file cannot be written.
        """
        try:
            if self._file_handle is not None and not self._file_handle.closed:
                self._file_handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
                self._file_handle.flush()
            else:
                # Fallback: reopen if handle was closed unexpectedly
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as e:
            logger.error("Failed to write audit log entry: %s", e)
            raise

    def close(self) -> None:
        """Close the audit log file handle.

        Should be called at pipeline shutdown (or use the logger as a
        context manager).
        """
        if self._file_handle is not None and not self._file_handle.closed:
            self._file_handle.close()

    def __enter__(self) -> "AuditLogger":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def __del__(self) -> None:
        self.close()

    def log_enrollment_start(
        self,
        student_id: str,
        source_image_hash: str,
    ) -> None:
        """Log the start of a student's enrollment processing.

        Args:
            student_id: Raw student ID (will be hashed before logging).
            source_image_hash: Pre-computed hash of the source image bytes.
        """
        self._write_entry(
            {
                "event": "enrollment_start",
                "student_id_hash": self._hash_id(student_id),
                "source_image_hash": source_image_hash,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def log_enrollment_complete(
        self,
        student_id: str,
        variant_count: int,
        accepted_count: int,
        rejected_count: int,
        mean_similarity: float,
    ) -> None:
        """Log successful completion of a student's enrollment.

        Args:
            student_id: Raw student ID (will be hashed).
            variant_count: Total augmented variants generated.
            accepted_count: Variants that passed identity check.
            rejected_count: Variants that failed identity check.
            mean_similarity: Average cosine similarity of accepted variants.
        """
        self._write_entry(
            {
                "event": "enrollment_complete",
                "student_id_hash": self._hash_id(student_id),
                "variant_count": variant_count,
                "accepted_count": accepted_count,
                "rejected_count": rejected_count,
                "mean_similarity": round(mean_similarity, 4),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def log_enrollment_failed(
        self,
        student_id: str,
        reason: str,
    ) -> None:
        """Log a failed enrollment attempt.

        Args:
            student_id: Raw student ID (will be hashed).
            reason: Machine-readable failure reason (no PII).
        """
        self._write_entry(
            {
                "event": "enrollment_failed",
                "student_id_hash": self._hash_id(student_id),
                "reason": reason,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def log_low_variant_alert(
        self,
        student_id: str,
        variant_count: int,
        min_required: int,
    ) -> None:
        """Log a low-variant-count alert for manual review.

        Args:
            student_id: Raw student ID (will be hashed).
            variant_count: Actual valid variants produced.
            min_required: Minimum required variants from config.
        """
        self._write_entry(
            {
                "event": "low_variant_alert",
                "student_id_hash": self._hash_id(student_id),
                "variant_count": variant_count,
                "min_required": min_required,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def log_batch_summary(  # noqa: PLR0917
        self,
        total_students: int,
        enrolled: int,
        failed: int,
        low_variant: int,
        total_variants_accepted: int,
        total_variants_rejected: int,
        duration_seconds: float,
        telemetry: dict | None = None,
    ) -> None:
        """Log aggregate batch statistics at pipeline completion.

        Args:
            total_students: Total students in input CSV.
            enrolled: Successfully enrolled count.
            failed: Failed enrollment count.
            low_variant: Students with < min variants.
            total_variants_accepted: Total accepted augmented variants.
            total_variants_rejected: Total rejected variants.
            duration_seconds: Wall-clock time for the batch.
            telemetry: Optional profiling telemetry metrics dictionary.
        """
        entry = {
            "event": "batch_summary",
            "total_students": total_students,
            "enrolled": enrolled,
            "failed": failed,
            "low_variant_alerts": low_variant,
            "total_variants_accepted": total_variants_accepted,
            "total_variants_rejected": total_variants_rejected,
            "duration_seconds": round(duration_seconds, 2),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if telemetry:
            entry["telemetry_throughput"] = telemetry.get("throughput_students_per_sec", 0.0)
            if "stages" in telemetry:
                entry["stage_latencies_mean_ms"] = {
                    k: v.get("mean_ms", 0.0) for k, v in telemetry["stages"].items()
                }
        self._write_entry(entry)

    def log_student_moved(
        self,
        student_id: str,
        from_path: str,
        to_path: str,
        source: str = "cli",
    ) -> None:
        """Log student section transfer event."""
        self._write_entry(
            {
                "event": "student_moved",
                "student_id_hash": self._hash_id(student_id),
                "from_section": from_path,
                "to_section": to_path,
                "source": source,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def log_student_deactivated(
        self,
        student_id: str,
        method: str,
        source: str = "cli",
        reason: str = "",
    ) -> None:
        """Log student deactivation event (soft/hard)."""
        self._write_entry(
            {
                "event": "student_deactivated",
                "student_id_hash": self._hash_id(student_id),
                "method": method,
                "source": source,
                "reason": reason,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def log_student_reactivated(
        self,
        student_id: str,
        source: str = "cli",
        embeddings_reactivated: int = 0,
    ) -> None:
        """Log student reactivation event."""
        self._write_entry(
            {
                "event": "student_reactivated",
                "student_id_hash": self._hash_id(student_id),
                "source": source,
                "embeddings_reactivated": int(embeddings_reactivated),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
