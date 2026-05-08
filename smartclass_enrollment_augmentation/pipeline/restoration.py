"""
SmartClass EAP — Face Restoration Module

Provides an optional face restoration stage for poor-quality enrollment photos.
Conditional application: only when preprocessor quality.status == "FLAG"
and restoration is enabled via config.

Architecture:
    - FaceRestorer wraps optional restoration backends (GFPGAN/CodeFormer).
    - Gracefully degrades when dependencies are missing (import-safe).
    - Includes identity similarity guardrail: if restored image degrades
      identity beyond configured threshold, the original is kept.

Dependencies (optional — restoration disabled when absent):
    pip install gfpgan basicsr facexlib
"""

import logging
from dataclasses import dataclass, field
from typing import Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# Lazy import — restoration is optional
_GFPGAN_AVAILABLE = False
try:
    from gfpgan import GFPGANer
    _GFPGAN_AVAILABLE = True
except ImportError:
    pass


@dataclass
class RestorationResult:
    """Result of a face restoration attempt.

    Attributes:
        restored_face: The restored 112×112 BGR face, or None if skipped.
        applied: Whether restoration was actually applied.
        model_name: Name of the restoration model used, if any.
        original_quality_score: Blur/quality score of the original face.
        restored_quality_score: Blur/quality score after restoration.
        similarity_to_original: Cosine similarity between original and
            restored embeddings (populated by caller after embedding).
        rollback_reason: If restoration was rolled back, the reason why.
    """
    restored_face: Optional[np.ndarray] = None
    applied: bool = False
    model_name: str = ""
    original_quality_score: float = 0.0
    restored_quality_score: float = 0.0
    similarity_to_original: float = 1.0
    rollback_reason: str = ""


class FaceRestorer:
    """Optional face restoration for low-quality enrollment source images.

    Wraps GFPGAN-based restoration with:
    - Safe initialization (no-op when dependencies missing)
    - Quality-gated application (only on FLAG status)
    - Identity guardrail support (caller checks similarity post-restoration)

    Usage:
        restorer = FaceRestorer(model_path="models/GFPGANv1.4.pth")
        if restorer.is_available():
            result = restorer.restore(aligned_face)
    """

    def __init__(
        self,
        model_path: str = "",
        upscale: int = 1,
        arch: str = "clean",
        channel_multiplier: int = 2,
        bg_upsampler: Optional[object] = None,
    ) -> None:
        """Initialize the face restorer.

        Args:
            model_path: Path to GFPGAN model weights (.pth file).
                        Empty string disables restoration.
            upscale: Upscale factor (1 = same size, 2 = 2x, etc.).
            arch: GFPGAN architecture variant ("clean" or "original").
            channel_multiplier: Channel multiplier for the generator.
            bg_upsampler: Optional background upsampler (typically RealESRGAN).
        """
        self._available = False
        self._model_path = model_path
        self._restorer = None

        if not model_path:
            logger.info("FaceRestorer: no model path provided — disabled")
            return

        if not _GFPGAN_AVAILABLE:
            logger.warning(
                "FaceRestorer: gfpgan not installed — restoration disabled. "
                "Install with: pip install gfpgan basicsr facexlib"
            )
            return

        try:
            self._restorer = GFPGANer(
                model_path=model_path,
                upscale=upscale,
                arch=arch,
                channel_multiplier=channel_multiplier,
                bg_upsampler=bg_upsampler,
            )
            self._available = True
            logger.info(
                "FaceRestorer initialized: model=%s, upscale=%d",
                model_path, upscale,
            )
        except Exception as e:
            logger.warning(
                "FaceRestorer initialization failed: %s — restoration disabled", e
            )

    def is_available(self) -> bool:
        """Check if restoration is available and properly initialized."""
        return self._available

    def restore(self, aligned_face: np.ndarray) -> RestorationResult:
        """Attempt to restore a low-quality aligned face.

        Args:
            aligned_face: 112×112 BGR uint8 numpy array (ArcFace crop).

        Returns:
            RestorationResult with restored face if successful, or
            original metrics if restoration is unavailable/failed.
        """
        original_quality = self._compute_quality_score(aligned_face)

        if not self._available or self._restorer is None:
            return RestorationResult(
                restored_face=None,
                applied=False,
                original_quality_score=original_quality,
                rollback_reason="restoration_unavailable",
            )

        try:
            # GFPGAN expects BGR uint8 input
            # Returns: (restored_bg, restored_faces, cropped_faces)
            _, restored_faces, _ = self._restorer.enhance(
                aligned_face,
                has_aligned=True,
                only_center_face=True,
                paste_back=False,
            )

            if not restored_faces or len(restored_faces) == 0:
                return RestorationResult(
                    restored_face=None,
                    applied=False,
                    original_quality_score=original_quality,
                    rollback_reason="no_face_restored",
                )

            restored = restored_faces[0]

            # Resize back to 112×112 if restoration changed dimensions
            if restored.shape[:2] != (112, 112):
                restored = cv2.resize(
                    restored, (112, 112), interpolation=cv2.INTER_LANCZOS4
                )

            # Ensure uint8
            if restored.dtype != np.uint8:
                restored = np.clip(restored, 0, 255).astype(np.uint8)

            restored_quality = self._compute_quality_score(restored)

            return RestorationResult(
                restored_face=restored,
                applied=True,
                model_name="gfpgan",
                original_quality_score=original_quality,
                restored_quality_score=restored_quality,
                # similarity_to_original is populated by caller
            )

        except Exception as e:
            logger.warning("Face restoration failed: %s — keeping original", e)
            return RestorationResult(
                restored_face=None,
                applied=False,
                original_quality_score=original_quality,
                rollback_reason=f"restoration_error: {type(e).__name__}",
            )

    @staticmethod
    def _compute_quality_score(face: np.ndarray) -> float:
        """Compute a simple quality score (Laplacian variance) for a face.

        Higher values indicate sharper, higher-quality images.

        Args:
            face: BGR uint8 face image.

        Returns:
            Laplacian variance as a float.
        """
        if face is None or face.size == 0:
            return 0.0
        gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
        return float(cv2.Laplacian(gray, cv2.CV_64F).var())
