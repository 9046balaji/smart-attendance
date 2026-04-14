# /opt/smartclass/src/review_queue.py
"""
review_queue.py — Borderline Recognition Review Queue
SmartClass Attendance v2.0 — Edge Node

Persists borderline recognition candidates to a JSONL log and saves
face crops for manual review by operators.

Used when a face's top-1 similarity falls in the borderline band
(e.g., 0.40–0.55) — too low for auto-attendance but too high to ignore.
"""

import json
import logging
import os
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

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

    def __init__(self,
                 log_dir: str = "logs",
                 similarity_low: float = 0.40,
                 similarity_high: float = 0.55):
        self._log_dir = Path(log_dir)
        self._crops_dir = self._log_dir / "review_crops"
        self._jsonl_path = self._log_dir / "review_queue.jsonl"
        self._similarity_low = similarity_low
        self._similarity_high = similarity_high

        # Create directories on init
        self._crops_dir.mkdir(parents=True, exist_ok=True)
        self._log_dir.mkdir(parents=True, exist_ok=True)

    def should_review(self, top1_similarity: float) -> bool:
        """Check if a detection falls in the borderline review band."""
        return self._similarity_low <= top1_similarity < self._similarity_high

    def add(self,
            track_id: int,
            camera_id: str,
            quality_score: float,
            candidates: list[dict],
            crop: Optional[np.ndarray],
            session_id: str = "") -> Optional[str]:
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
                review_candidates.append(ReviewCandidate(
                    student_id=c.get("student_id", c.get("id", "")),
                    student_name=c.get("student_name", c.get("name", "")),
                    similarity=float(c.get("similarity", c.get("cosine_similarity", 0.0))),
                    rank=i + 1,
                ))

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
            return crop_path

        except Exception as exc:
            logger.error("Failed to add review queue entry: %s", exc)
            return None
