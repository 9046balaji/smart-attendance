# /opt/smartclass/src/tracker.py
"""
tracker.py — ByteTrack Multi-Object Tracker
SmartClass Attendance v2.0 — Edge Node

Ref: imp.md §2 — ByteTrack (Kalman + Hungarian algorithm) keeps face IDs
     across frames without re-recognizing on every frame.
     03_PERFORMANCE_UPGRADE_PLAN.md §Strategy 4 — Frame Skipping + Track Coasting

Original logic from: face_tracking/ in repo (kept ~95% as-is per analysis doc).
Key addition: track.is_recognized flag + identity fields so the pipeline can
skip recognition for already-confirmed tracks.
"""

import numpy as np
import logging
from dataclasses import dataclass, field
from scipy.optimize import linear_sum_assignment
from typing import Optional
from detector import DetectedFace

logger = logging.getLogger(__name__)


@dataclass
class Track:
    """Single multi-frame face track."""
    track_id: int
    bbox: np.ndarray           # [x1, y1, x2, y2]
    kps: np.ndarray            # (5, 2) — from latest detection
    score: float
    age: int = 0               # frames since last matched detection
    hits: int = 1              # consecutive matched frames
    state: str = "tentative"   # tentative | confirmed | lost

    # Identity (set by recognizer once matched)
    student_id: Optional[str] = None
    student_name: Optional[str] = None
    recognition_confidence: float = 0.0
    is_recognized: bool = False
    recognition_frames: int = 0  # how many frames this identity was seen
    last_attempt_ts: float = 0.0
    failed_attempts: int = 0

    # Pending identity from fallback-threshold recognition path.
    pending_fallback_id: Optional[str] = None
    pending_fallback_name: Optional[str] = None
    pending_fallback_frames: int = 0

    # Temporal identity evidence window (for multi-frame aggregation)
    candidate_votes: dict = field(default_factory=dict)       # {student_id: [sim_scores]}
    candidate_margins: dict = field(default_factory=dict)     # {student_id: [margins]}
    candidate_names: dict = field(default_factory=dict)       # {student_id: name}
    quality_samples: list = field(default_factory=list)        # quality scores per frame
    bbox_history: list = field(default_factory=list)           # history of tight bounding boxes across frames
    temporal_confirmed: bool = False
    temporal_student_id: Optional[str] = None
    temporal_student_name: Optional[str] = None
    temporal_confidence: float = 0.0

    # Alignment cache (to avoid re-aligning same face)
    last_aligned_face: Optional[np.ndarray] = None
    last_aligned_ts: float = 0.0

    # Kalman state: [cx, cy, s, r, dcx, dcy, ds]
    # cx, cy = centre; s = area; r = aspect ratio; d* = velocities
    _kf_state: np.ndarray = field(default_factory=lambda: np.zeros(7))
    _kf_cov:   np.ndarray = field(default_factory=lambda: np.eye(7) * 10)

    _MAX_EVIDENCE_WINDOW: int = 15  # Cap rolling window size

    def add_candidate_vote(self,
                           student_id: str,
                           student_name: str,
                           similarity: float,
                           margin: float,
                           quality: float = 1.0) -> None:
        """Add a single-frame candidate vote to the rolling evidence window."""
        if student_id not in self.candidate_votes:
            self.candidate_votes[student_id] = []
            self.candidate_margins[student_id] = []
            self.candidate_names[student_id] = student_name

        self.candidate_votes[student_id].append(similarity)
        self.candidate_margins[student_id].append(margin)
        self.quality_samples.append(quality)

        # Cap window size
        if len(self.candidate_votes[student_id]) > self._MAX_EVIDENCE_WINDOW:
            self.candidate_votes[student_id] = self.candidate_votes[student_id][-self._MAX_EVIDENCE_WINDOW:]
            self.candidate_margins[student_id] = self.candidate_margins[student_id][-self._MAX_EVIDENCE_WINDOW:]
        if len(self.quality_samples) > self._MAX_EVIDENCE_WINDOW:
            self.quality_samples = self.quality_samples[-self._MAX_EVIDENCE_WINDOW:]

    def evaluate_identity(self,
                          min_confirm_frames: int = 3,
                          final_similarity_threshold: float = 0.55,
                          final_margin_threshold: float = 0.05,
                          id_stability_ratio: float = 0.70) -> tuple[bool, str, str, float, float]:
        """
        Evaluate temporal identity using accumulated candidate votes.

        Returns:
            (confirmed, student_id, student_name, avg_similarity, avg_margin)
        """
        if not self.candidate_votes:
            return False, "", "", 0.0, 0.0

        # Find the candidate with the most votes
        total_votes = sum(len(v) for v in self.candidate_votes.values())
        if total_votes < min_confirm_frames:
            return False, "", "", 0.0, 0.0

        best_id = max(self.candidate_votes, key=lambda sid: len(self.candidate_votes[sid]))
        best_count = len(self.candidate_votes[best_id])
        best_sims = self.candidate_votes[best_id]
        best_margins = self.candidate_margins[best_id]

        # Check stability: dominant candidate must have enough share of votes
        stability = best_count / max(total_votes, 1)
        if stability < id_stability_ratio:
            return False, "", "", 0.0, 0.0

        # Check minimum frames
        if best_count < min_confirm_frames:
            return False, "", "", 0.0, 0.0

        # Check similarity and margin thresholds
        avg_sim = float(np.mean(best_sims))
        avg_margin = float(np.mean(best_margins))

        if avg_sim < final_similarity_threshold:
            return False, "", "", avg_sim, avg_margin
        if avg_margin < final_margin_threshold:
            return False, "", "", avg_sim, avg_margin

        student_name = self.candidate_names.get(best_id, best_id)
        return True, best_id, student_name, avg_sim, avg_margin

    @property
    def total_candidate_votes(self) -> int:
        """Total number of candidate votes across all IDs."""
        return sum(len(v) for v in self.candidate_votes.values())

    def predict(self) -> None:
        """Kalman predict step — advance state without new detection."""
        F = np.eye(7)
        F[0, 4] = 1
        F[1, 5] = 1
        F[2, 6] = 1
        Q = np.eye(7) * 0.01

        self._kf_state = F @ self._kf_state
        self._kf_cov   = F @ self._kf_cov @ F.T + Q
        self.age += 1

        # Update bbox estimate from Kalman state
        cx, cy, s, r = self._kf_state[:4]
        if s > 0 and r > 0:
            w = np.sqrt(s * r)
            h = s / w
            self.bbox = np.array([cx - w/2, cy - h/2, cx + w/2, cy + h/2], dtype=np.float32)

    def update(self, face: DetectedFace) -> None:
        """Kalman update step with a new matched detection."""
        x1, y1, x2, y2 = face.bbox
        cx = (x1 + x2) / 2
        cy = (y1 + y2) / 2
        w  = x2 - x1
        h  = y2 - y1
        s  = w * h
        r  = w / max(h, 1e-6)
        # Issue #10: Use the observation vector that matches H
        z  = np.array([cx, cy, s, r])

        H = np.eye(4, 7)
        R = np.eye(4) * 1.0
        y_res = z - (H @ self._kf_state)
        S     = H @ self._kf_cov @ H.T + R
        K     = self._kf_cov @ H.T @ np.linalg.inv(S)
        self._kf_state = self._kf_state + K @ y_res
        self._kf_cov   = (np.eye(7) - K @ H) @ self._kf_cov

        # Issue #10: Use Kalman filtered state for bbox, not raw observation
        fcx, fcy, fs, fr = self._kf_state[:4]
        fw = np.sqrt(fs * fr)
        fh = fs / max(fw, 1e-6)
        
        self.bbox = np.array([
            fcx - fw / 2,
            fcy - fh / 2,
            fcx + fw / 2,
            fcy + fh / 2
        ], dtype=np.float32)
        self.kps   = face.kps.copy()
        self.score = face.score
        self.age   = 0
        self.hits += 1

        self.bbox_history.append({"bbox": self.bbox.copy()})
        if len(self.bbox_history) > self._MAX_EVIDENCE_WINDOW:
            self.bbox_history.pop(0)

        if self.hits >= 3:
            self.state = "confirmed"


    def initialize_kf(self) -> None:
        """Seed Kalman state from initial detection bbox."""
        x1, y1, x2, y2 = self.bbox
        cx = (x1 + x2) / 2
        cy = (y1 + y2) / 2
        w  = x2 - x1
        h  = y2 - y1
        s  = w * h
        r  = w / max(h, 1e-6)
        self._kf_state = np.array([cx, cy, s, r, 0, 0, 0], dtype=np.float64)
        
        self.bbox_history.append({"bbox": self.bbox.copy()})


class ByteTracker:
    """
    Simplified ByteTrack: Kalman filter + Hungarian algorithm.
    Maintains confirmed, tentative, and lost tracks.

    Ref: imp.md §2 — "Kalman filter + Hungarian algorithm to maintain face IDs
         across frames without re-recognizing."
    """

    def __init__(self,
                 max_age: int = 30,
                 min_hits: int = 3,
                 iou_threshold: float = 0.3):
        self.max_age = max_age         # frames before a lost track is deleted
        self.min_hits = min_hits       # frames before track is confirmed
        self.iou_threshold = iou_threshold
        self._tracks: list[Track] = []
        self._next_id = 1

    # ── Public API ────────────────────────────────────────────────────────────

    def update(self, detections: list[DetectedFace]) -> list[Track]:
        """
        Match new detections to existing tracks.
        Returns list of currently active (confirmed + tentative) tracks.
        """
        # Predict all existing tracks
        for t in self._tracks:
            t.predict()

        # Hungarian matching
        matched, unmatched_det, unmatched_trk = self._match(detections)

        # Update matched tracks
        for d_idx, t_idx in matched:
            self._tracks[t_idx].update(detections[d_idx])

        # All unmatched tracks are marked lost, but they are retained in self._tracks
        # to allow coasting and potential matching in future frames until max_age pruning.
        for t_idx in unmatched_trk:
            self._tracks[t_idx].state = "lost"

        # Create new tracks for unmatched detections
        for d_idx in unmatched_det:
            new_track = Track(
                track_id=self._next_id,
                bbox=detections[d_idx].bbox.copy(),
                kps=detections[d_idx].kps.copy(),
                score=detections[d_idx].score,
            )
            new_track.initialize_kf()
            self._next_id += 1
            self._tracks.append(new_track)

        # Prune dead tracks
        self._tracks = [t for t in self._tracks if t.age <= self.max_age]

        return self.active_tracks

    def predict(self) -> list[Track]:
        """
        Called on frames where detection is skipped (frame-skip strategy).
        Advances Kalman state without new observations.
        """
        for t in self._tracks:
            t.predict()
        return self.active_tracks

    @property
    def active_tracks(self) -> list[Track]:
        return [t for t in self._tracks
                if t.state in ("confirmed", "tentative")]

    @property
    def freshly_matched_tracks(self) -> list[Track]:
        """Tracks that were matched to a detection THIS frame (age == 0)."""
        return [t for t in self._tracks
                if t.state in ("confirmed", "tentative") and t.age == 0]

    @property
    def coasting_tracks(self) -> list[Track]:
        """Confirmed tracks being predicted without new detections."""
        return [t for t in self._tracks
                if t.state == "confirmed" and t.age > 0]

    def get_unrecognized(self) -> list[Track]:
        """
        Returns confirmed tracks that do not yet have a confirmed identity.
        Used by the recognition stage (Performance Upgrade Plan §Strategy 4).
        """
        return [t for t in self._tracks
                if t.state == "confirmed" and not t.is_recognized]

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _match(self,
               detections: list[DetectedFace]) -> tuple[list, list, list]:
        if not self._tracks or not detections:
            return [], list(range(len(detections))), list(range(len(self._tracks)))

        iou_matrix = np.zeros((len(detections), len(self._tracks)), dtype=np.float32)
        for d_i, det in enumerate(detections):
            for t_i, trk in enumerate(self._tracks):
                iou_matrix[d_i, t_i] = _iou(det.bbox, trk.bbox)

        det_indices, trk_indices = linear_sum_assignment(-iou_matrix)

        matched, unmatched_det, unmatched_trk = [], [], []
        matched_det_set, matched_trk_set = set(), set()

        for d_i, t_i in zip(det_indices, trk_indices):
            if iou_matrix[d_i, t_i] >= self.iou_threshold:
                matched.append((d_i, t_i))
                matched_det_set.add(d_i)
                matched_trk_set.add(t_i)

        unmatched_det = [i for i in range(len(detections)) if i not in matched_det_set]
        unmatched_trk = [i for i in range(len(self._tracks)) if i not in matched_trk_set]

        return matched, unmatched_det, unmatched_trk


def _iou(box_a: np.ndarray, box_b: np.ndarray) -> float:
    """Compute IoU between two [x1, y1, x2, y2] boxes."""
    xa1 = max(box_a[0], box_b[0])
    ya1 = max(box_a[1], box_b[1])
    xa2 = min(box_a[2], box_b[2])
    ya2 = min(box_a[3], box_b[3])

    inter = max(0.0, xa2 - xa1) * max(0.0, ya2 - ya1)
    area_a = max(0.0, box_a[2] - box_a[0]) * max(0.0, box_a[3] - box_a[1])
    area_b = max(0.0, box_b[2] - box_b[0]) * max(0.0, box_b[3] - box_b[1])

    return inter / (area_a + area_b - inter + 1e-6)
