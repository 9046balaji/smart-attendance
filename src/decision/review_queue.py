# /opt/smartclass/src/review_queue.py
"""
review_queue.py — Borderline Recognition Review Queue
SmartClass Attendance v2.0 — Edge Node

Persists borderline recognition candidates to a JSONL log and saves
face crops for manual review by operators.

Used when a face's top-1 similarity falls in the borderline band
(e.g., 0.40-0.55) — too low for auto-attendance but too high to ignore.
"""

import json
import logging
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

try:
    from src.decision.vlm_reviewer import VLMReviewer  # noqa: F401

    _VLM_AVAILABLE = True
except ImportError:
    _VLM_AVAILABLE = False

logger = logging.getLogger(__name__)


@dataclass
class ReviewCandidate:
    """Single candidate match for review."""

    student_id: str
    student_name: str
    similarity: float
    rank: int


@dataclass
class ReviewEntry:
    """One borderline detection queued for manual review."""

    timestamp: float
    track_id: int
    camera_id: str
    quality_score: float
    top_candidates: list[ReviewCandidate]
    crop_path: str
    session_id: str


class ReviewQueue:
    """
    Appends borderline face detections to a JSONL file
    and saves the corresponding face crop for manual review.

    Usage:
        queue = ReviewQueue(log_dir="logs")
        queue.add(track_id=42, camera_id="cam1", quality=0.48,
                  candidates=[...], crop=aligned_face, session_id="...")
    """

    def __init__(
        self,
        log_dir: str = "logs",
        similarity_low: float = 0.40,
        similarity_high: float = 0.55,
    ):
        self._log_dir = Path(log_dir)
        self._crops_dir = self._log_dir / "review_crops"
        self._jsonl_path = self._log_dir / "review_queue.jsonl"
        self._similarity_low = similarity_low
        self._similarity_high = similarity_high

        # Create directories on init
        self._crops_dir.mkdir(parents=True, exist_ok=True)
        self._log_dir.mkdir(parents=True, exist_ok=True)

        # Phase 2: optional VLM reviewer for async borderline verification
        self._vlm_reviewer = None
        self._enrolled_variants_root: Path | None = None

    def should_review(self, top1_similarity: float) -> bool:
        """Check if a detection falls in the borderline review band."""
        return self._similarity_low <= top1_similarity < self._similarity_high

    def set_vlm_reviewer(self, reviewer, enrolled_variants_root: str) -> None:
        """Register a VLMReviewer for async face-pair verification on borderline crops.

        Args:
            reviewer: VLMReviewer instance (already started)
            enrolled_variants_root: root dir of per-student accepted photo variants,
                e.g. ``data/variants/{student_id}/accepted/*.jpg``
        """
        self._vlm_reviewer = reviewer
        self._enrolled_variants_root = Path(enrolled_variants_root)

    def _find_enrolled_photo(self, student_id: str) -> str | None:
        """Return any accepted enrolled photo path for the given student ID."""
        if self._enrolled_variants_root is None or not student_id:
            return None
        for sdir in self._enrolled_variants_root.iterdir():
            if sdir.is_dir() and sdir.name.startswith(student_id):
                acc = sdir / "accepted"
                if acc.exists():
                    imgs = sorted(
                        p
                        for p in acc.iterdir()
                        if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
                    )
                    if imgs:
                        return str(imgs[0])
        return None

    def _on_vlm_result(self, track_id: int, result) -> None:
        """Callback invoked by VLMReviewer worker thread with verification outcome."""
        outcome = getattr(result, "outcome", "unavailable").upper()
        confidence = getattr(result, "confidence", 0.0)
        reasoning = getattr(result, "reasoning", "")
        if outcome == "SAME":
            logger.info(
                "VLM review track=%d: SAME (conf=%.2f) → candidate confirmed. %s",
                track_id,
                confidence,
                reasoning,
            )
        elif outcome == "DIFFERENT":
            logger.info(
                "VLM review track=%d: DIFFERENT (conf=%.2f) → candidate likely wrong. %s",
                track_id,
                confidence,
                reasoning,
            )
        else:
            logger.debug(
                "VLM review track=%d: %s (conf=%.2f) %s",
                track_id,
                outcome,
                confidence,
                reasoning,
            )

    def add(
        self,
        track_id: int,
        camera_id: str,
        quality_score: float,
        candidates: list[dict],
        crop: np.ndarray | None,
        session_id: str = "",
    ) -> str | None:
        """
        Add a borderline detection to the review queue.

        Args:
            track_id: Tracker track ID
            camera_id: Camera identifier
            quality_score: Face quality composite score
            candidates: List of dicts with student_id, student_name, similarity
            crop: Aligned face crop (float32 or uint8 BGR)
            session_id: Current timetable session ID

        Returns:
            Path to saved crop image, or None on error
        """
        try:
            ts = time.time()
            ts_str = time.strftime("%Y%m%d_%H%M%S", time.localtime(ts))

            # Save crop
            crop_filename = f"{ts_str}_track{track_id}.jpg"
            crop_path = str(self._crops_dir / crop_filename)

            if crop is not None:
                if crop.dtype == np.float32:
                    crop_save = np.clip(crop, 0, 255).astype(np.uint8)
                else:
                    crop_save = crop
                cv2.imwrite(crop_path, crop_save)
            else:
                crop_path = ""

            # Build review candidates
            review_candidates = []
            for i, c in enumerate(candidates[:5]):
                review_candidates.append(
                    ReviewCandidate(
                        student_id=c.get("student_id", c.get("id", "")),
                        student_name=c.get("student_name", c.get("name", "")),
                        similarity=float(
                            c.get("similarity", c.get("cosine_similarity", 0.0))
                        ),
                        rank=i + 1,
                    )
                )

            entry = ReviewEntry(
                timestamp=ts,
                track_id=track_id,
                camera_id=camera_id,
                quality_score=quality_score,
                top_candidates=review_candidates,
                crop_path=crop_path,
                session_id=session_id,
            )

            # Append to JSONL
            with open(self._jsonl_path, "a", encoding="utf-8") as f:
                row = asdict(entry)
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

            logger.debug(
                "Review queue: track=%d top1=%s sim=%.3f crop=%s",
                track_id,
                review_candidates[0].student_id if review_candidates else "N/A",
                review_candidates[0].similarity if review_candidates else 0.0,
                crop_filename,
            )

            # Phase 2: async VLM verification for borderline candidates
            if (
                self._vlm_reviewer is not None
                and _VLM_AVAILABLE
                and review_candidates
                and crop is not None
                and crop_path
            ):
                top = review_candidates[0]
                enrolled_photo = self._find_enrolled_photo(top.student_id)
                if enrolled_photo:
                    crop_for_vlm = crop_save if crop is not None else None
                    self._vlm_reviewer.submit(
                        track_id=track_id,
                        crop=crop_for_vlm,
                        enrolled_path=enrolled_photo,
                        top_student_id=top.student_id,
                        callback=self._on_vlm_result,
                    )

            return crop_path

        except Exception as exc:
            logger.error("Failed to add review queue entry: %s", exc)
            return None
