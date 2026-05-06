"""
SmartClass EAP — Face Preprocessor

Handles face detection (SCRFD), 5-point landmark extraction,
affine alignment to 112×112 ArcFace canonical crop, and source
image quality assessment.

Uses InsightFace for detection and alignment (internally ONNX-based),
consistent with the edge pipeline's SCRFD model.
"""

import logging
import os
from dataclasses import dataclass
from typing import Optional

# Workaround for OpenMP multiple runtime conflict caused by insightface on Windows
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import cv2
import numpy as np
import onnxruntime as ort

try:
    import insightface
    from insightface.app import FaceAnalysis
    from insightface.utils.face_align import norm_crop

    _INSIGHTFACE_AVAILABLE = True
except ImportError:
    _INSIGHTFACE_AVAILABLE = False

logger = logging.getLogger(__name__)


def _select_onnx_providers(use_gpu: bool) -> list[str]:
    """Return a provider chain that only includes CUDA when available."""
    providers = ["CPUExecutionProvider"]
    if not use_gpu:
        return providers

    available = set(ort.get_available_providers())
    if "CUDAExecutionProvider" in available:
        return ["CUDAExecutionProvider", "CPUExecutionProvider"]

    logger.warning(
        "GPU requested for FacePreprocessor but CUDAExecutionProvider is unavailable. "
        "Falling back to CPUExecutionProvider."
    )
    return providers


@dataclass
class QualityAssessment:
    """Result of source image quality assessment.

    Attributes:
        status: One of 'PASS', 'FLAG', 'REJECT'.
        confidence: Detection confidence score (0-1).
        face_ratio: Fraction of image area occupied by face.
        blur_score: Laplacian variance (higher = sharper).
        estimated_yaw: Rough yaw estimate from landmarks.
        reason: Machine-readable failure/flag reason, if any.
    """

    status: str
    confidence: float = 0.0
    face_ratio: float = 0.0
    blur_score: float = 0.0
    estimated_yaw: float = 0.0
    reason: str = ""


@dataclass
class PreprocessResult:
    """Output of face preprocessing.

    Attributes:
        aligned_face: 112×112 BGR aligned face crop.
        bbox: Detection bounding box [x1, y1, x2, y2, score].
        landmarks: 5-point landmarks [[x,y], ...].
        quality: Quality assessment of the source image.
        restoration_applied: Whether restoration was applied to source.
        restoration_model: Name of restoration model used, if any.
        restoration_score_delta: Quality score change from restoration.
    """

    aligned_face: np.ndarray
    bbox: np.ndarray
    landmarks: np.ndarray
    quality: QualityAssessment
    restoration_applied: bool = False
    restoration_model: str = ""
    restoration_score_delta: float = 0.0


class FacePreprocessor:
    """Detects, aligns, and quality-gates face images for the EAP pipeline.

    Uses SCRFD detection via InsightFace (same model as edge nodes)
    to ensure preprocessing consistency between enrollment and runtime.
    """

    # Quality thresholds from doc 05 §2.2
    CONFIDENCE_REJECT = 0.75
    CONFIDENCE_FLAG = 0.85
    FACE_RATIO_REJECT = 0.10
    FACE_RATIO_FLAG = 0.15
    BLUR_SCORE_FLAG = 50.0
    BLUR_SCORE_PASS = 100.0
    YAW_FLAG = 1.5  # Normalized yaw estimate threshold

    def __init__(
        self,
        detector_model_path: str,
        use_gpu: bool = False,
        detector_mode: str = "scrfd",
    ) -> None:
        """Initialize the face preprocessor.

        Args:
            detector_model_path: Path to SCRFD ONNX model file.
            use_gpu: Whether to use GPU for detection.
            detector_mode: Detection backend strategy. Currently only "scrfd"
                is implemented. "retinaface_enrollment" is a reserved hook
                for future enrollment-only detector upgrades.

        Raises:
            ImportError: If insightface is not installed.
            FileNotFoundError: If the detector model is not found.
        """
        if not _INSIGHTFACE_AVAILABLE:
            raise ImportError(
                "insightface is required for face preprocessing. "
                "Install with: pip install insightface==0.7.3"
            )

        self._use_gpu = use_gpu
        self._detector_path = detector_model_path
        self._detector_mode = detector_mode

        # Hook: future detector backends can be initialized here
        if detector_mode != "scrfd":
            # TODO: needs verification — RetinaFace integration not yet implemented
            logger.warning(
                "Detector mode '%s' is not yet implemented. "
                "Falling back to SCRFD.",
                detector_mode,
            )
            self._detector_mode = "scrfd"

        # Initialize InsightFace model
        try:
            provider_chain = _select_onnx_providers(use_gpu)
            self._detector = insightface.model_zoo.get_model(
                detector_model_path,
                providers=provider_chain,
            )
            ctx_id = 0 if "CUDAExecutionProvider" in provider_chain else -1
            # input_size=(640, 640) is required for SCRFD models —
            # without it, detect() asserts on input_size being None.
            self._detector.prepare(ctx_id=ctx_id, input_size=(640, 640))
        except Exception as e:
            raise RuntimeError(
                f"Failed to load face detector from {detector_model_path}: {e}"
            ) from e

        logger.info(
            "FacePreprocessor initialized with %s (GPU=%s, mode=%s)",
            detector_model_path,
            use_gpu,
            self._detector_mode,
        )

    def preprocess(self, img: np.ndarray) -> PreprocessResult:
        """Detect, align, and quality-assess a face image.

        Args:
            img: BGR numpy array of the source photograph.

        Returns:
            PreprocessResult with aligned 112×112 crop and quality assessment.

        Raises:
            ValueError: If no face is detected in the image.
        """
        if img is None or img.size == 0:
            raise ValueError("Input image is None or empty")

        if len(img.shape) != 3 or img.shape[2] != 3:
            raise ValueError(
                f"Expected 3-channel BGR image, got shape {img.shape}"
            )

        # Detect face — select the largest/most-centered face (FR-01)
        bboxes, kpss = self._detector.detect(img, max_num=1)

        if bboxes is None or len(bboxes) == 0:
            # Fallback: Apply traditional CV enhancements (CLAHE) to improve detection
            # Convert to LAB, apply CLAHE to L channel, convert back to BGR
            lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
            l, a, b = cv2.split(lab)
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            cl = clahe.apply(l)
            enhanced_img = cv2.merge((cl, a, b))
            enhanced_img = cv2.cvtColor(enhanced_img, cv2.COLOR_LAB2BGR)
            
            # Retry detection on enhanced image
            bboxes, kpss = self._detector.detect(enhanced_img, max_num=1)
            
            # Use the enhanced image if detection succeeds
            if bboxes is not None and len(bboxes) > 0:
                img = enhanced_img

        if bboxes is None or len(bboxes) == 0:
            raise ValueError("No face detected in the source image (even after CLAHE enhancement)")

        bbox = bboxes[0]  # [x1, y1, x2, y2, confidence]
        kps = kpss[0]  # 5-point: [left_eye, right_eye, nose, left_mouth, right_mouth]

        # Run quality assessment
        quality = self._assess_quality(img, bbox, kps)

        if quality.status == "REJECT":
            raise ValueError(
                f"Source image rejected: {quality.reason} "
                f"(confidence={quality.confidence:.2f}, "
                f"face_ratio={quality.face_ratio:.3f})"
            )

        # Affine align to 112×112 ArcFace canonical crop
        # norm_crop uses the 5-point landmarks to compute an affine transform
        # that maps the face to the standard ArcFace template
        aligned_face = norm_crop(img, kps)  # shape: (112, 112, 3), dtype: uint8

        return PreprocessResult(
            aligned_face=aligned_face,
            bbox=bbox,
            landmarks=kps,
            quality=quality,
        )

    def _assess_quality(
        self,
        img: np.ndarray,
        bbox: np.ndarray,
        kps: np.ndarray,
    ) -> QualityAssessment:
        """Assess source image quality using detection and image metrics.

        Implements all quality gates from doc 05 §2:
        - Detection confidence
        - Face area ratio
        - Blur detection (Laplacian variance)
        - Extreme pose estimation from landmarks

        Args:
            img: Source BGR image.
            bbox: Detection bounding box [x1, y1, x2, y2, score].
            kps: 5-point facial landmarks.

        Returns:
            QualityAssessment dataclass with status and metrics.
        """
        h, w = img.shape[:2]

        # Metric 1: Detection confidence
        confidence = float(bbox[4])

        # Metric 2: Face area ratio
        face_area = float((bbox[2] - bbox[0]) * (bbox[3] - bbox[1]))
        img_area = float(h * w)
        face_ratio = face_area / max(img_area, 1.0)

        # Metric 3: Blur detection via Laplacian variance
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())

        # Metric 4: Rough yaw estimate from eye-nose offset
        # kps: [left_eye, right_eye, nose, left_mouth, right_mouth]
        eye_center_x = (kps[0][0] + kps[1][0]) / 2.0
        nose_x = kps[2][0]
        face_width = float(bbox[2] - bbox[0])
        # Normalized deviation: 0 = frontal, >1.5 = extreme profile
        estimated_yaw = abs(eye_center_x - nose_x) / max(face_width * 0.3, 1.0)

        # Determine status based on thresholds
        if confidence < self.CONFIDENCE_REJECT:
            return QualityAssessment(
                status="REJECT",
                confidence=confidence,
                face_ratio=face_ratio,
                blur_score=blur_score,
                estimated_yaw=estimated_yaw,
                reason="low_detection_confidence",
            )

        if face_ratio < self.FACE_RATIO_REJECT:
            return QualityAssessment(
                status="REJECT",
                confidence=confidence,
                face_ratio=face_ratio,
                blur_score=blur_score,
                estimated_yaw=estimated_yaw,
                reason="face_too_small",
            )

        # Check for FLAG conditions (degrade augmentation tiers)
        reason_parts = []
        if confidence < self.CONFIDENCE_FLAG:
            reason_parts.append("low_confidence")
        if face_ratio < self.FACE_RATIO_FLAG:
            reason_parts.append("small_face")
        if blur_score < self.BLUR_SCORE_FLAG:
            reason_parts.append("blurry")
        if estimated_yaw > self.YAW_FLAG:
            reason_parts.append("extreme_pose")

        if reason_parts:
            return QualityAssessment(
                status="FLAG",
                confidence=confidence,
                face_ratio=face_ratio,
                blur_score=blur_score,
                estimated_yaw=estimated_yaw,
                reason=",".join(reason_parts),
            )

        return QualityAssessment(
            status="PASS",
            confidence=confidence,
            face_ratio=face_ratio,
            blur_score=blur_score,
            estimated_yaw=estimated_yaw,
        )
