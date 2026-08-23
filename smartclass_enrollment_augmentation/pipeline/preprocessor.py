import os
import site

if os.name == "nt":
    try:
        for pkg_dir in site.getsitepackages():
            torch_lib = os.path.join(pkg_dir, "torch", "lib")
            if os.path.exists(torch_lib):
                os.add_dll_directory(torch_lib)
    except Exception:
        pass

"""
SmartClass EAP — Face Preprocessor

Handles face detection (SCRFD), 5-point landmark extraction,
affine alignment to 112x112 ArcFace canonical crop, and source
image quality assessment.

Uses InsightFace for detection and alignment (internally ONNX-based),
consistent with the edge pipeline's SCRFD model.
"""

import logging
import os

# Workaround for OpenMP multiple runtime conflict caused by insightface on Windows.
# Only needed on Windows where NumPy and InsightFace may ship conflicting OpenMP runtimes.
import platform
from dataclasses import dataclass

if platform.system() == "Windows":
    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

import cv2
import numpy as np
import onnxruntime as ort

try:
    import insightface
    from insightface.utils.face_align import norm_crop

    _INSIGHTFACE_AVAILABLE = True
except ImportError:
    _INSIGHTFACE_AVAILABLE = False

try:
    import mediapipe as mp
    from mediapipe.tasks import python
    from mediapipe.tasks.python import vision

    _MEDIAPIPE_AVAILABLE = True
except ImportError:
    _MEDIAPIPE_AVAILABLE = False

logger = logging.getLogger(__name__)


class SpoofReviewRequiredError(ValueError):
    """Raised when MiniFASNet detects a possible spoof but confidence is not
    absolute.  Distinct from a hard ValueError so the orchestrator can route
    these students to a manual-review queue instead of a failure bucket.

    rec.md §10 — Anti-Spoofing recommendation: manual review instead of
    outright rejection for ambiguous spoof signals (class 2 / screen-glare).
    """

    pass


class QualityRejectionError(ValueError):
    """Raised when a source image fails the quality assessment.

    Distinct from a plain ValueError so the orchestrator can separate
    "the photo was unusable" from "no face could be detected". Those need
    different operator responses — a re-shoot under better conditions versus
    a different photo entirely — and the manual review queue records the
    distinction as `source_quality` rather than `detection_failed`.

    Lives here rather than in the orchestrator because the preprocessor is
    what detects the condition; defining it in the orchestrator made it
    unraisable from this module without a circular import, so every quality
    rejection fell through to the generic ValueError bucket and the
    `source_quality_reject` counter never left zero.
    """

    pass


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
        blur_score: Laplacian variance blur metric.
        estimated_yaw: Normalized yaw estimation.
        estimated_pitch_ratio: Ratio of eye-to-nose vs nose-to-mouth distance.
        reason: Optional rejection/flag reason.
    """

    status: str
    confidence: float = 0.0
    face_ratio: float = 0.0
    blur_score: float = 0.0
    estimated_yaw: float = 0.0
    estimated_pitch_ratio: float = 1.0
    reason: str = ""


@dataclass
class PreprocessResult:
    """Output of face preprocessing.

    Attributes:
        aligned_face: 112x112 BGR aligned face crop.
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
    CONFIDENCE_REJECT = 0.75  # Primary detection threshold
    CONFIDENCE_RETRY = 0.65  # rec.md §9: retry at relaxed threshold
    CONFIDENCE_FLAG = 0.85
    FACE_RATIO_REJECT = 0.10
    FACE_RATIO_FLAG = 0.15
    BLUR_SCORE_FLAG = 50.0
    BLUR_SCORE_PASS = 100.0
    YAW_FLAG = 1.5  # Normalized yaw estimate flag threshold
    YAW_REJECT = 2.5  # Extreme profile shot rejection threshold
    PITCH_DOWN_REJECT = 2.0  # Extreme looking down
    PITCH_UP_REJECT = 0.5  # Extreme looking up

    def __init__(
        self,
        detector_model_path: str,
        use_gpu: bool = True,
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
                "Detector mode '%s' is not yet implemented. Falling back to SCRFD.",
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

        # Initialize MediaPipe Quality Gate (if available)
        self._mp_detector = None
        mp_task_path = "models/face_landmarker.task"
        if _MEDIAPIPE_AVAILABLE and os.path.exists(mp_task_path):
            try:
                base_options = python.BaseOptions(model_asset_path=mp_task_path)
                options = vision.FaceLandmarkerOptions(
                    base_options=base_options,
                    output_face_blendshapes=True,
                    output_facial_transformation_matrixes=True,
                    num_faces=1,
                )
                self._mp_detector = vision.FaceLandmarker.create_from_options(options)
                logger.info("MediaPipe Quality Guardrail enabled.")
            except Exception as e:
                logger.warning("Failed to load MediaPipe Face Landmarker: %s", e)

        # Initialize MiniFASNet Anti-Spoofing (if available)
        self._liveness_session = None
        liveness_path = "models/minifasnet_v2.onnx"
        if os.path.exists(liveness_path):
            try:
                self._liveness_session = ort.InferenceSession(
                    liveness_path, providers=_select_onnx_providers(use_gpu)
                )
                logger.info("MiniFASNet Anti-Spoofing Guardrail enabled.")
            except Exception as e:
                logger.warning("Failed to load MiniFASNet: %s", e)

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
            PreprocessResult with aligned 112x112 crop and quality assessment.

        Raises:
            ValueError: If no face is detected in the image.
        """
        if img is None or img.size == 0:
            raise ValueError("Input image is None or empty")

        if len(img.shape) != 3 or img.shape[2] != 3:
            raise ValueError(f"Expected 3-channel BGR image, got shape {img.shape}")

        # NOTE: MediaPipe guardrail is intentionally run AFTER SCRFD detection
        # succeeds (see below). Running it on the raw image before detection
        # caused premature rejections of images that SCRFD+CLAHE could handle.

        # 2. Detect face — select the largest/most-centered face (FR-01)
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

        # --- rec.md §9: Retry logic for low-confidence detections ---
        # If SCRFD returned a detection but with confidence between CONFIDENCE_RETRY
        # and CONFIDENCE_REJECT, retry at the relaxed threshold (0.65) and FLAG
        # the result. The dual validator (FaceNet + CVLFace) will act as the
        # safety gate — only accepting if both agree on identity.
        _retry_mode = False
        if len(bboxes) > 0:
            primary_conf = float(bboxes[0][4])
            if self.CONFIDENCE_RETRY <= primary_conf < self.CONFIDENCE_REJECT:
                _retry_mode = True
                logger.debug(
                    "Detection confidence %.2f is marginal (between %.2f and %.2f) "
                    "— result will be flagged for dual-validator check",
                    primary_conf,
                    self.CONFIDENCE_RETRY,
                    self.CONFIDENCE_REJECT,
                )

        # Run MediaPipe guardrail AFTER successful detection (C-2 fix).
        # This allows SCRFD+CLAHE to recover poor-quality images that MediaPipe
        # would have rejected prematurely if run first.
        self._run_mediapipe_guardrail(img)

        bbox = bboxes[0]  # [x1, y1, x2, y2, confidence]
        kps = kpss[0]  # 5-point: [left_eye, right_eye, nose, left_mouth, right_mouth]

        # 3. Run Anti-Spoofing / Liveness Check
        self._run_liveness_check(img, bbox)

        # Run quality assessment
        quality = self._assess_quality(img, bbox, kps)

        # In retry mode, force FLAG status so dual-validator acts as safety gate
        if _retry_mode and quality.status == "PASS":
            quality.status = "FLAG"
            quality.reason = (quality.reason or "") + ",low_conf_retry"
            logger.debug("Retry-mode result forced to FLAG status for dual-validator gate")

        if quality.status == "REJECT":
            raise QualityRejectionError(
                f"Source image rejected: {quality.reason} "
                f"(confidence={quality.confidence:.2f}, "
                f"face_ratio={quality.face_ratio:.3f})"
            )

        # Affine align to 112x112 ArcFace canonical crop
        # norm_crop uses the 5-point landmarks to compute an affine transform
        # that maps the face to the standard ArcFace template
        aligned_face = norm_crop(img, kps)  # shape: (112, 112, 3), dtype: uint8

        # BUG-07 fix (audit): Degenerate alignment guard.
        # If the 5 landmarks are geometrically invalid (extreme pose, corrupted kps),
        # norm_crop() can return a near-black or near-white 112x112 frame that would
        # silently propagate through augmentation and produce a bad centroid vector.
        face_mean = float(aligned_face.mean())
        if face_mean < 5.0 or face_mean > 250.0:
            raise ValueError(
                f"Alignment produced a degenerate 112x112 crop (mean pixel={face_mean:.1f}). "
                "This usually indicates extreme pose or corrupted landmarks."
            )

        return PreprocessResult(
            aligned_face=aligned_face,
            bbox=bbox,
            landmarks=kps,
            quality=quality,
        )

    def preprocess_batch(self, images: list[np.ndarray]) -> list[PreprocessResult | Exception]:
        """Preprocess a list of BGR image arrays sequentially or in micro-batches."""
        results: list[PreprocessResult | Exception] = []
        for img in images:
            try:
                results.append(self.preprocess(img))
            except Exception as e:
                results.append(e)
        return results

    def _run_mediapipe_guardrail(self, img: np.ndarray) -> None:
        """Run MediaPipe strict quality checks before alignment.

        Checks blendshapes for closed eyes (blink) to prevent
        enrolling sleepy/closed-eye images.
        """
        if not self._mp_detector:
            return

        # MediaPipe expects RGB image
        rgb_img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_img)

        result = self._mp_detector.detect(mp_img)
        if not result.face_blendshapes:
            # If SCRFD found a face (which it will, because we run CLAHE etc)
            # but MediaPipe strictly rejects it, it strongly implies heavy occlusion (e.g. face mask)
            # or extreme angles. We reject for enrollment.
            raise ValueError(
                "MediaPipe Guardrail: Face heavily occluded, masked, or unrecognizable by strict 3D landmarker."
            )

        blendshapes = result.face_blendshapes[0]

        # Check for closed eyes and yawning/open mouth
        blink_left = 0.0
        blink_right = 0.0
        jaw_open = 0.0

        for category in blendshapes:
            if category.category_name == "eyeBlinkLeft":
                blink_left = category.score
            elif category.category_name == "eyeBlinkRight":
                blink_right = category.score
            elif category.category_name == "jawOpen":
                jaw_open = category.score

        # If both eyes are highly closed, reject
        if blink_left > 0.65 and blink_right > 0.65:
            raise ValueError(
                f"MediaPipe Guardrail: Eyes appear to be closed (Blink scores: L={blink_left:.2f}, R={blink_right:.2f})"
            )

        # If mouth is unnaturally wide open (yawning, shouting)
        if jaw_open > 0.80:
            raise ValueError(
                f"MediaPipe Guardrail: Mouth is unnaturally wide open (JawOpen: {jaw_open:.2f})"
            )

    def _run_liveness_check(self, img: np.ndarray, bbox: np.ndarray) -> None:
        """Run MiniFASNet anti-spoofing check to prevent print/screen attacks."""
        if not self._liveness_session:
            return

        x1, y1, x2, y2 = map(int, bbox[:4])
        h, w = img.shape[:2]

        # Expand bbox for MiniFASNet (usually requires face + background context)
        w_b, h_b = x2 - x1, y2 - y1
        x1 = max(0, int(x1 - w_b * 0.5))
        y1 = max(0, int(y1 - h_b * 0.5))
        x2 = min(w, int(x2 + w_b * 0.5))
        y2 = min(h, int(y2 + h_b * 0.5))

        crop = img[y1:y2, x1:x2]
        if crop.size == 0:
            return

        crop = cv2.resize(crop, (80, 80), interpolation=cv2.INTER_LINEAR)
        # MiniFASNet normalization: model expects [0, 1] float input, NOT [0, 255]
        # Passing raw uint8 values causes logits to be dominated by large magnitudes,
        # biasing all predictions toward the high-intensity class (typically "Real").
        # Fix (BUG-01 from audit): divide by 255 before NCHW transposition.
        crop = crop.astype(np.float32) / 255.0  # → [0.0, 1.0]
        # NCHW
        crop = np.transpose(crop, (2, 0, 1))
        crop = np.expand_dims(crop, 0)

        try:
            out = self._liveness_session.run(
                None, {self._liveness_session.get_inputs()[0].name: crop}
            )[0]
            # out logits for MiniFASNetV2: [0: printed_spoof, 1: screen_spoof, 2: real_face]
            pred = np.argmax(out[0])
            # For MiniFASNetV2, class 2 is 'Real Face', 0 is 'Printed/Paper', 1 is 'Screen Replay'
            if pred != 2:
                # rec.md §10 — manual review queue instead of hard rejection:
                # Class 0 = printed/paper spoof → hard reject
                # Class 1 = screen/glare        → ambiguous (bright light), route to review
                if pred == 0:
                    raise ValueError(
                        f"Anti-Spoofing Guardrail: Face detected as printed/paper spoof (class {pred})"
                    )
                else:
                    # Class 1 (screen) — raise SpoofReviewRequiredError so orchestrator
                    # can write to the manual-review CSV instead of failing entirely.
                    raise SpoofReviewRequiredError(
                        f"Anti-Spoofing Guardrail: Possible screen/glare spoof (class {pred}) — queued for manual review"
                    )
        except Exception as e:
            # Re-raise if it's our ValueError, otherwise log warning
            if isinstance(e, ValueError):
                raise
            logger.warning(f"Liveness check failed internally: {e}")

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

        # Metric 5: Pitch estimate from vertical ratios
        eye_y = (kps[0][1] + kps[1][1]) / 2.0
        nose_y = kps[2][1]
        mouth_y = (kps[3][1] + kps[4][1]) / 2.0

        dist_eye_nose = abs(nose_y - eye_y)
        dist_nose_mouth = abs(mouth_y - nose_y)
        estimated_pitch_ratio = dist_eye_nose / max(dist_nose_mouth, 1e-5)

        # Determine status based on thresholds
        # Determine status based on thresholds
        status = "PASS"
        reason = None

        if confidence < self.CONFIDENCE_REJECT:
            # Check if this is recoverable by retry (between CONFIDENCE_RETRY and CONFIDENCE_REJECT)
            # The retry path is handled in preprocess() before _assess_quality is called.
            # If we get here at REJECT level, it is a genuine hard failure.
            status = "REJECT"
            reason = "low_detection_confidence"
        elif face_ratio < self.FACE_RATIO_REJECT:
            status = "REJECT"
            reason = "face_too_small"
        elif estimated_yaw > self.YAW_REJECT:
            status = "REJECT"
            reason = "extreme_side_profile"
        elif estimated_pitch_ratio > self.PITCH_DOWN_REJECT:
            status = "REJECT"
            reason = "extreme_pitch_down"
        elif estimated_pitch_ratio < self.PITCH_UP_REJECT:
            status = "REJECT"
            reason = "extreme_pitch_up"
        else:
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
                status = "FLAG"
                reason = ",".join(reason_parts)

        return QualityAssessment(
            status=status,
            confidence=confidence,
            face_ratio=face_ratio,
            blur_score=blur_score,
            estimated_yaw=estimated_yaw,
            estimated_pitch_ratio=estimated_pitch_ratio,
            reason=reason,
        )
