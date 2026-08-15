# /opt/smartclass/src/face_quality.py
"""
face_quality.py — Face Quality Assessment Module
SmartClass Attendance v2.0 — Edge Node

Computes a composite quality score [0, 1] for each aligned face crop.
Used to reject low-quality crops before embedding and to weight
temporal identity aggregation.

Metrics:
  - blur_score:     Variance of Laplacian (higher = sharper)
  - size_score:     Face pixel area relative to minimum threshold
  - pose_score:     Eye alignment + nose symmetry
  - lighting_score: Brightness distribution penalty
"""

import logging
from dataclasses import dataclass

import cv2
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class FaceQualityResult:
    """Quality assessment for a single face crop."""

    quality_score: float  # Composite [0, 1], higher = better
    blur_score: float  # [0, 1], higher = sharper
    size_score: float  # [0, 1], higher = larger face
    pose_score: float  # [0, 1], higher = more frontal
    lighting_score: float  # [0, 1], higher = better exposure
    face_pixels: int  # Width of face bbox in pixels
    rejected: bool  # True if below hard-reject threshold
    reject_reason: str  # Reason for rejection, empty if not rejected


class FaceQualityScorer:
    """
    Scores face crop quality for attendance pipeline filtering.

    Usage:
        scorer = FaceQualityScorer(min_reject=0.25, min_preferred=0.50, min_face_px=24)
        result = scorer.score(aligned_crop, bbox, kps)
        if result.rejected:
            skip this crop
    """

    # Laplacian variance thresholds for blur scoring
    _BLUR_LOW = 15.0  # Below this = very blurry (score → 0)
    _BLUR_HIGH = 120.0  # Above this = sharp (score → 1)

    # Face size thresholds (in pixels, width of bbox)
    _SIZE_MIN = 16  # Absolute minimum
    _SIZE_GOOD = 80  # Above this = full score

    # Brightness thresholds for lighting
    _BRIGHT_LOW = 40  # Below = underexposed
    _BRIGHT_HIGH = 220  # Above = overexposed
    _BRIGHT_CLIP_MAX = 0.25  # Max fraction of clipped pixels allowed

    def __init__(
        self,
        min_reject: float = 0.25,
        min_preferred: float = 0.50,
        min_face_px: int = 24,
    ):
        self._min_reject = min_reject
        self._min_preferred = min_preferred
        self._min_face_px = min_face_px

    def score(
        self,
        aligned_crop: np.ndarray,
        bbox: np.ndarray | None = None,
        kps: np.ndarray | None = None,
    ) -> FaceQualityResult:
        """
        Compute composite quality score for an aligned face crop.

        Args:
            aligned_crop: float32 BGR crop (typically 112x112 from face_align)
            bbox: [x1, y1, x2, y2] original detection bbox (for size scoring)
            kps: (5, 2) keypoints (for pose scoring)

        Returns:
            FaceQualityResult with composite score and diagnostics
        """
        # Convert to uint8 for OpenCV operations
        if aligned_crop.dtype == np.float32:
            crop_u8 = np.clip(aligned_crop, 0, 255).astype(np.uint8)
        else:
            crop_u8 = aligned_crop

        blur = self._compute_blur_score(crop_u8)
        size, face_px = self._compute_size_score(bbox)
        pose = self._compute_pose_score(bbox, kps)
        lighting = self._compute_lighting_score(crop_u8)

        # Weighted composite — blur and size are most critical for recognition
        composite = 0.35 * blur + 0.30 * size + 0.20 * pose + 0.15 * lighting
        composite = float(np.clip(composite, 0.0, 1.0))

        # Determine rejection
        rejected = False
        reject_reason = ""

        if face_px < self._min_face_px:
            rejected = True
            reject_reason = f"face_too_small ({face_px}px < {self._min_face_px}px)"
        elif composite < self._min_reject:
            rejected = True
            reject_reason = (
                f"quality_below_threshold ({composite:.3f} < {self._min_reject})"
            )

        return FaceQualityResult(
            quality_score=composite,
            blur_score=blur,
            size_score=size,
            pose_score=pose,
            lighting_score=lighting,
            face_pixels=face_px,
            rejected=rejected,
            reject_reason=reject_reason,
        )

    def _compute_blur_score(self, crop_u8: np.ndarray) -> float:
        """Score sharpness using variance of Laplacian."""
        gray = cv2.cvtColor(crop_u8, cv2.COLOR_BGR2GRAY)
        laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        # Linear mapping in [_BLUR_LOW, _BLUR_HIGH]
        score = (laplacian_var - self._BLUR_LOW) / (self._BLUR_HIGH - self._BLUR_LOW)
        return float(np.clip(score, 0.0, 1.0))

    def _compute_size_score(self, bbox: np.ndarray | None) -> tuple[float, int]:
        """Score face size from bbox width."""
        if bbox is None:
            return 0.5, 64  # Unknown size, assume medium

        x1, y1, x2, y2 = [float(v) for v in bbox]
        width = max(x2 - x1, 1)
        height = max(y2 - y1, 1)
        face_px = int(min(width, height))

        if face_px < self._SIZE_MIN:
            return 0.0, face_px

        score = (face_px - self._SIZE_MIN) / (self._SIZE_GOOD - self._SIZE_MIN)
        return float(np.clip(score, 0.0, 1.0)), face_px

    def _compute_pose_score(
        self, bbox: np.ndarray | None, kps: np.ndarray | None
    ) -> float:
        """Score face pose using eye alignment and nose symmetry."""
        if kps is None or bbox is None:
            return 0.5  # Unknown pose, assume medium

        try:
            x1, y1, x2, y2 = [float(v) for v in bbox]
            width = max(x2 - x1, 1e-6)
            height = max(y2 - y1, 1e-6)

            left_eye = kps[0]
            right_eye = kps[1]
            nose = kps[2]

            # Eye horizontal distance ratio (higher = more frontal)
            eye_dx_ratio = abs(float(right_eye[0]) - float(left_eye[0])) / width
            # Eye vertical alignment (lower = better)
            eye_dy_ratio = abs(float(right_eye[1]) - float(left_eye[1])) / height
            # Nose Symmetry (lower deviation = more frontal)
            eyes_mid_x = (float(left_eye[0]) + float(right_eye[0])) / 2.0
            nose_offset_ratio = abs(float(nose[0]) - eyes_mid_x) / width

            # Score components
            eye_dx_score = np.clip((eye_dx_ratio - 0.10) / 0.30, 0.0, 1.0)
            eye_dy_score = 1.0 - np.clip(eye_dy_ratio / 0.15, 0.0, 1.0)
            nose_score = 1.0 - np.clip(nose_offset_ratio / 0.20, 0.0, 1.0)

            return float(0.4 * eye_dx_score + 0.3 * eye_dy_score + 0.3 * nose_score)
        except Exception:
            return 0.5

    def _compute_lighting_score(self, crop_u8: np.ndarray) -> float:
        """Score lighting based on brightness distribution."""
        gray = cv2.cvtColor(crop_u8, cv2.COLOR_BGR2GRAY)
        mean_brightness = float(gray.mean())
        total_pixels = gray.size

        # Count clipped pixels (too dark or too bright)
        dark_pixels = float(np.sum(gray < self._BRIGHT_LOW))
        bright_pixels = float(np.sum(gray > self._BRIGHT_HIGH))
        clip_fraction = (dark_pixels + bright_pixels) / max(total_pixels, 1)

        # Penalize extreme mean brightness
        brightness_score = 1.0
        if mean_brightness < 60:
            brightness_score = mean_brightness / 60.0
        elif mean_brightness > 200:
            brightness_score = (255 - mean_brightness) / 55.0

        # Penalize high clip fraction
        clip_score = 1.0 - np.clip(clip_fraction / self._BRIGHT_CLIP_MAX, 0.0, 1.0)

        return float(np.clip(0.5 * brightness_score + 0.5 * clip_score, 0.0, 1.0))

    def score_batch(
        self,
        crops: list[np.ndarray],
        bboxes: list[tuple[int, int, int, int] | None] | None = None,
        keypoints_list: list[np.ndarray | None] | None = None,
    ) -> list[FaceQualityResult]:
        """
        Evaluate facial quality scores across a batch of face crops.
        """
        results: list[FaceQualityResult] = []
        for i, crop in enumerate(crops):
            bbox = bboxes[i] if bboxes and i < len(bboxes) else None
            kps = keypoints_list[i] if keypoints_list and i < len(keypoints_list) else None
            results.append(self.score(crop, bbox=bbox, kps=kps))

        return results

