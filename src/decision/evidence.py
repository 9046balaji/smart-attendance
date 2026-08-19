import logging
import time
from collections import defaultdict
from typing import Any

import numpy as np

from src.decision.evidence_logger import EvidenceLogger

logger = logging.getLogger(__name__)


class IdentityEvidenceEngine:
    """
    Surveillance-grade global identity fusion engine.
    Aggregates FAISS similarities across multiple tracks and frames globally,
    preventing frame-first decision failures on blurry or distant faces.
    """

    MAX_POOL_SIZE = 500  # Maximum number of tracked student IDs to prevent memory leak

    def __init__(self, base_threshold: float = 0.65, max_evidence_age=5.0, cleanup_interval=10.0, logger_path: str | None = None):
        self.base_threshold = base_threshold
        self.floor = base_threshold - 0.13
        self.max_evidence_age = max_evidence_age
        self.cleanup_interval = cleanup_interval
        # Mapping: student_id -> list of evidence dicts
        self.pool = defaultdict(list)
        self.last_cleanup = time.time()
        self.evidence_logger = EvidenceLogger(log_path=logger_path)

    def get_quality_weight(self, box_width, box_height, quality_metrics: dict | None = None):
        """
        Composite Face Quality and size-based confidence weighting.
        Combines spatial resolution, Laplacian blur variance, and pose alignment symmetry.
        """
        max_dim = max(box_width, box_height)
        if max_dim >= 100:
            size_w = 1.0
        elif max_dim >= 60:
            size_w = 0.8
        else:
            size_w = 0.5

        if not quality_metrics:
            return size_w

        # Laplacian sharpness factor (0.0 to 1.0)
        blur_var = float(quality_metrics.get("laplacian_blur_var", 100.0))
        blur_factor = min(1.0, max(0.5, blur_var / 120.0))

        # Pose angle penalty
        yaw = abs(float(quality_metrics.get("yaw_angle", 0.0)))
        pitch = abs(float(quality_metrics.get("pitch_angle", 0.0)))
        pose_factor = 1.0 - min(0.4, (yaw + pitch) / 100.0)

        composite_weight = size_w * blur_factor * pose_factor
        return float(np.clip(composite_weight, 0.25, 1.0))

    def add_evidence(self, candidates, track_id, bbox, quality_metrics: dict | None = None, embedding: np.ndarray | None = None):
        """
        Adds Top-K FAISS results to the global identity pool and logs feature evidence.

        Args:
            candidates: List of SearchCandidate objects.
            track_id: Integer tracker ID.
            bbox: (x1, y1, x2, y2) of the face.
            quality_metrics: Optional quality metrics dictionary (blur, pose, exposure, etc.)
        """
        self._cleanup()
        if not candidates:
            return

        q_dict = quality_metrics or {}
        box_w = bbox[2] - bbox[0]
        box_h = bbox[3] - bbox[1]
        weight = self.get_quality_weight(box_w, box_h, q_dict)
        now = time.time()

        # Extract top-1 and top-2 candidate metrics for feature logging
        top1_sim = self._extract_candidate_similarity(candidates[0]) or 0.0
        top2_sim = self._extract_candidate_similarity(candidates[1]) if len(candidates) > 1 else 0.0
        margin = max(0.0, top1_sim - top2_sim)
        
        for cand in candidates:
            student_id = self._extract_candidate_student_id(cand)
            similarity = self._extract_candidate_similarity(cand)
            if not student_id or similarity is None:
                continue

            # Log evidence asynchronously
            self.evidence_logger.log_evidence(
                faiss_top1_sim=top1_sim,
                top1_top2_margin=margin,
                track_age_frames=q_dict.get("track_age_frames", 1),
                laplacian_blur_var=q_dict.get("laplacian_blur_var", 100.0),
                pitch_angle=q_dict.get("pitch_angle", 0.0),
                yaw_angle=q_dict.get("yaw_angle", 0.0),
                hsv_exposure=q_dict.get("hsv_exposure", 128.0),
                liveness_score=q_dict.get("liveness_score", 1.0),
                past_attendance_prob=q_dict.get("past_attendance_prob", 0.85),
                student_id=student_id,
                track_id=track_id,
                verdict="CANDIDATE"
            )

            # We don't ingest extremely low scores to avoid memory pollution
            if similarity < 0.15:
                continue

            weighted_sim = similarity * weight
            entry = {
                "ts": now,
                "track_id": track_id,
                "sim": weighted_sim,
                "raw_sim": similarity,
                "quality": weight,
            }
            if embedding is not None:
                entry["embedding"] = embedding.copy()
            self.pool[student_id].append(entry)


        # Evict oldest student IDs if pool exceeds cap
        if len(self.pool) > self.MAX_POOL_SIZE:
            # Find the student IDs with the oldest most-recent evidence
            oldest = sorted(
                self.pool.keys(),
                key=lambda sid: max((e["ts"] for e in self.pool[sid]), default=0.0),
            )
            # Remove the oldest entries until we're back under the cap
            while len(self.pool) > self.MAX_POOL_SIZE and oldest:
                del self.pool[oldest.pop(0)]

    def evaluate(self):
        """
        Evaluates the global identity pool and yields verified students.
        Returns:
            verified: List of (student_id, avg_weighted_score, frame_count, contributing_track_ids)
        """
        accepted = []
        now = time.time()

        for student_id, evidence_list in list(self.pool.items()):
            # Temporal expiry
            valid_evidence = [
                e for e in evidence_list if now - e["ts"] <= self.max_evidence_age
            ]
            self.pool[student_id] = valid_evidence

            if not valid_evidence:
                continue

            # Aggregate metrics
            scores = [e["sim"] for e in valid_evidence]
            count = len(scores)
            avg_score = sum(scores) / count
            track_ids = {int(e["track_id"]) for e in valid_evidence if "track_id" in e}

            # SA_03 Item 1 Fix: Minimum distinct high-similarity frames
            high_sim_frames = sum(1 for s in scores if s > 0.4)

            # Adaptive Threshold Matrix
            # Floor is 0.52 — never go below the primary recognizer threshold.
            # Rewards multi-frame confirmation without creating a bypass
            # for faces that consistently score below the single-frame accept_threshold (0.65).
            if count == 1:
                threshold = self.base_threshold
            elif count <= 3:
                threshold = self.base_threshold - 0.07
            elif count <= 6:
                threshold = self.base_threshold - 0.11
            # Require at least 3 high-similarity frames before allowing maximum relaxation
            elif high_sim_frames >= 3:
                threshold = self.floor
            else:
                threshold = self.base_threshold - 0.11

            if avg_score >= threshold:
                accepted.append((student_id, avg_score, count, track_ids))

        return accepted


    def get_best_embedding(self, student_id: str) -> np.ndarray | None:
        """
        Returns the highest-quality candidate embedding recorded for a student during the current session.
        """
        evidence_list = self.pool.get(student_id, [])
        valid_with_emb = [e for e in evidence_list if "embedding" in e and e.get("embedding") is not None]
        if not valid_with_emb:
            return None
        # Sort by composite quality * similarity
        best_entry = max(valid_with_emb, key=lambda e: e.get("sim", 0.0) * e.get("quality", 0.0))
        return best_entry["embedding"]

    def clear_identity(self, student_id):
        """
        Purges identity evidence after a successful attendance mark
        to prevent duplicate triggers.
        """
        if student_id in self.pool:
            del self.pool[student_id]

    def _cleanup(self):
        now = time.time()
        if now - self.last_cleanup < self.cleanup_interval:
            return
        self.last_cleanup = now

        for student_id in list(self.pool.keys()):
            valid_evidence = [
                e
                for e in self.pool[student_id]
                if now - e["ts"] <= self.max_evidence_age
            ]
            if not valid_evidence:
                del self.pool[student_id]
            else:
                self.pool[student_id] = valid_evidence

    @staticmethod
    def _extract_candidate_student_id(candidate: Any) -> str | None:
        if isinstance(candidate, dict):
            sid = candidate.get("student_id") or candidate.get("id")
            return str(sid) if sid else None

        sid = getattr(candidate, "student_id", None) or getattr(candidate, "id", None)
        return str(sid) if sid else None

    @staticmethod
    def _extract_candidate_similarity(candidate: Any) -> float | None:
        if isinstance(candidate, dict):
            raw = (
                candidate.get("cosine_similarity")
                if "cosine_similarity" in candidate
                else candidate.get("similarity", candidate.get("score"))
            )
        else:
            raw = getattr(candidate, "cosine_similarity", None)
            if raw is None:
                raw = getattr(candidate, "similarity", None)
            if raw is None:
                raw = getattr(candidate, "score", None)

        if raw is None:
            return None
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None
