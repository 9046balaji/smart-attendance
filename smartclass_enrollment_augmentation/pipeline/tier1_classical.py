"""
SmartClass EAP — Tier-1 Classical Augmentor

Generates 10 photometric and geometric augmented variants from an aligned
112×112 face crop using only OpenCV and NumPy. All operations are
deterministic (seeded RNG) and identity-preserving by design.

Variants produced:
    1. brightness_up    — Gamma correction γ=1.4 (bright overhead lighting)
    2. brightness_down  — Gamma correction γ=0.7 (dim classroom)
    3. rotate_left      — Affine rotation -15° (tilted head)
    4. rotate_right     — Affine rotation +15°
    5. flip_horizontal  — Mirror along vertical axis
    6. gaussian_blur    — 3×3 kernel σ=1.0 (distance/focus blur)
    7. jpeg_compress    — Q=60 (low-bitrate CCTV simulation)
    8. grayscale        — Channel collapse → 3ch (B&W camera mode)
    9. clahe_contrast   — CLAHE clipLimit=3.0 (shadow normalization)
    10. iso_noise        — Poisson distribution (sensor noise from CCTV)
   11. motion_blur      — Directional motion blur (student walking)
"""

import logging
from dataclasses import dataclass, field
from typing import Optional

import cv2
import numpy as np


logger = logging.getLogger(__name__)


@dataclass
class Tier1Config:
    """Configuration for Tier-1 classical augmentations.

    All values have defaults matching the PRD specification (doc 01, FR-03).
    """

    brightness_up_gamma: float = 1.4
    brightness_down_gamma: float = 0.7
    rotate_left_deg: float = -15.0
    rotate_right_deg: float = 15.0
    gaussian_noise_sigma: float = 10.0
    jpeg_compress_quality: int = 60
    clahe_clip_limit: float = 3.0
    clahe_grid_size: list[int] = field(default_factory=lambda: [8, 8])
    blur_kernel_size: int = 3
    blur_sigma: float = 1.0


class Tier1Augmentor:
    """Classical computer vision augmentations (Tier-1).

    Input:  Aligned 112×112 BGR face crop (np.ndarray, uint8).
    Output: List of 11 (variant_name, augmented_image) tuples.

    All operations are:
    - Deterministic (noise uses a dedicated seeded RandomState)
    - Identity-preserving (100% expected pass rate on identity check)
    - In-memory only (no disk I/O)

    .. warning::
        This class is **NOT thread-safe**. The internal ``_rng``
        (numpy.random.RandomState) is mutated on every call to
        ``augment()`` for Poisson noise generation. If you need to
        call ``augment()`` from multiple threads, create a separate
        ``Tier1Augmentor`` instance per thread.
    """

    def __init__(
        self,
        config: Optional[Tier1Config] = None,
        random_seed: int = 42,
    ) -> None:
        """Initialize Tier-1 augmentor.

        Args:
            config: Augmentation parameters. Uses defaults if None.
            random_seed: Seed for reproducible noise generation.
        """
        self.cfg = config or Tier1Config()
        self._rng = np.random.RandomState(random_seed)

        # Pre-build CLAHE operator (reusable, thread-safe for single thread)
        self._clahe = cv2.createCLAHE(
            clipLimit=self.cfg.clahe_clip_limit,
            tileGridSize=tuple(self.cfg.clahe_grid_size),
        )

        # Pre-compute gamma lookup tables for brightness variants
        # LUT approach is ~10× faster than per-pixel power computation
        self._lut_bright = self._build_gamma_lut(self.cfg.brightness_up_gamma)
        self._lut_dim = self._build_gamma_lut(self.cfg.brightness_down_gamma)

        logger.info(
            "Tier1Augmentor initialized: 11 variants, seed=%d", random_seed
        )

    def augment(self, face: np.ndarray) -> list[tuple[str, np.ndarray]]:
        """Generate all 11 Tier-1 augmented variants.

        Args:
            face: Aligned 112×112 BGR uint8 numpy array.

        Returns:
            List of 11 (variant_name, augmented_image) tuples.
            Each image has shape (112, 112, 3) and dtype uint8.

        Raises:
            ValueError: If input shape or dtype is invalid.
        """
        self._validate_input(face)

        return [
            ("brightness_up", self._apply_gamma_lut(face, self._lut_bright)),
            ("brightness_down", self._apply_gamma_lut(face, self._lut_dim)),
            ("rotate_left", self._rotate(face, self.cfg.rotate_left_deg)),
            ("rotate_right", self._rotate(face, self.cfg.rotate_right_deg)),
            ("flip_horizontal", self._flip_horizontal(face)),
            ("gaussian_blur", self._gaussian_blur(face)),
            ("jpeg_compress", self._jpeg_compress(face)),
            ("grayscale", self._to_grayscale_3ch(face)),
            ("clahe_contrast", self._apply_clahe(face)),
            ("iso_noise", self._add_iso_noise(face)),
            ("motion_blur", self._motion_blur(face)),
        ]

    # --- Private: Photometric transforms ---

    @staticmethod
    def _build_gamma_lut(gamma: float) -> np.ndarray:
        """Build a gamma correction lookup table.

        The LUT maps each pixel intensity [0, 255] through:
            I_out = 255 × (I_in / 255) ^ (1/γ)

        This is NOT a simple brightness shift — gamma correction matches
        the non-linear response of camera sensors to light changes.

        Args:
            gamma: Gamma value. >1 brightens, <1 darkens.

        Returns:
            uint8 lookup table of shape (256,).
        """
        inv_gamma = 1.0 / gamma
        table = np.array(
            [((i / 255.0) ** inv_gamma) * 255 for i in range(256)]
        ).astype(np.uint8)
        return table

    @staticmethod
    def _apply_gamma_lut(img: np.ndarray, lut: np.ndarray) -> np.ndarray:
        """Apply a pre-computed gamma LUT to an image.

        Args:
            img: BGR uint8 image.
            lut: Gamma lookup table of shape (256,).

        Returns:
            Gamma-corrected image, same shape and dtype.
        """
        return cv2.LUT(img, lut)

    @staticmethod
    def _flip_horizontal(img: np.ndarray) -> np.ndarray:
        """Mirror image along the vertical axis.

        Simulates the student being photographed from slightly different sides.

        Args:
            img: BGR uint8 image.

        Returns:
            Horizontally flipped image.
        """
        return cv2.flip(img, 1)

    def _gaussian_blur(self, img: np.ndarray) -> np.ndarray:
        """Apply Gaussian blur to simulate distance or focus issues.

        Args:
            img: BGR uint8 image.

        Returns:
            Blurred image.
        """
        ksize = (self.cfg.blur_kernel_size, self.cfg.blur_kernel_size)
        return cv2.GaussianBlur(img, ksize, self.cfg.blur_sigma)

    @staticmethod
    def _jpeg_compress(img: np.ndarray, quality: int = 60) -> np.ndarray:
        """Simulate JPEG compression artifacts from low-bitrate CCTV streams.

        Encodes → decodes in memory to introduce block artifacts and
        chroma subsampling loss without touching disk.

        Args:
            img: BGR uint8 image.
            quality: JPEG quality factor (1-100). Lower = more artifacts.

        Returns:
            JPEG-compressed image, same shape but with compression artifacts.
        """
        encode_result, buf = cv2.imencode(
            ".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality]
        )
        if not encode_result:
            return img.copy()  # Fallback: return uncompressed copy
        return cv2.imdecode(buf, cv2.IMREAD_COLOR)

    @staticmethod
    def _to_grayscale_3ch(img: np.ndarray) -> np.ndarray:
        """Convert to grayscale and replicate to 3 channels.

        Simulates B&W CCTV cameras or IR night mode. The output is still
        3-channel so it's compatible with the MobileFaceNet input pipeline.

        Args:
            img: BGR uint8 image.

        Returns:
            3-channel grayscale image.
        """
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    def _apply_clahe(self, img: np.ndarray) -> np.ndarray:
        """Apply Contrast Limited Adaptive Histogram Equalization.

        Locally normalizes contrast in an 8×8 tile grid. Simulates scenes
        where one side of the face is in shadow — extremely common with
        classroom window lighting.

        Args:
            img: BGR uint8 image.

        Returns:
            Contrast-enhanced image.
        """
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
        lab[:, :, 0] = self._clahe.apply(lab[:, :, 0])
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

    def _add_iso_noise(self, img: np.ndarray) -> np.ndarray:
        """Add Poisson noise to simulate high-ISO sensor grain from CCTV cameras.

        Uses a dedicated RandomState for reproducibility. Poisson noise models
        photon shot noise better than Gaussian noise for low-light CCTV streams.

        Args:
            img: BGR uint8 image.

        Returns:
            Noisy image with pixel values clipped to [0, 255].
        """
        img_f = img.astype(np.float32) / 255.0
        # A scale factor of ~30.0 introduces visible but realistic ISO grain
        noise_scale = 30.0
        noisy = self._rng.poisson(img_f * noise_scale) / noise_scale
        return np.clip(noisy * 255.0, 0, 255).astype(np.uint8)

    def _motion_blur(self, img: np.ndarray) -> np.ndarray:
        """Apply directional motion blur to simulate a student walking.

        Args:
            img: BGR uint8 image.

        Returns:
            Blurred image.
        """
        # Create a horizontal motion blur kernel
        kernel_size = 7
        kernel = np.zeros((kernel_size, kernel_size), dtype=np.float32)
        kernel[kernel_size // 2, :] = 1.0
        kernel /= kernel_size
        return cv2.filter2D(img, -1, kernel)

    # --- Private: Geometric transforms ---

    @staticmethod
    def _rotate(img: np.ndarray, angle: float) -> np.ndarray:
        """Rotate image around its center using affine transformation.

        Rotation is around the FACE CENTER (which is the image center
        for aligned crops), not the image origin. Border pixels are
        replicated to avoid black edges.

        Args:
            img: BGR uint8 image.
            angle: Rotation angle in degrees. Positive = counter-clockwise.

        Returns:
            Rotated image, same shape.
        """
        h, w = img.shape[:2]
        center = (w / 2.0, h / 2.0)
        rotation_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        return cv2.warpAffine(
            img,
            rotation_matrix,
            (w, h),
            borderMode=cv2.BORDER_REPLICATE,
        )

    # --- Validation ---

    @staticmethod
    def _validate_input(face: np.ndarray) -> None:
        """Validate that the input face meets Tier-1 requirements.

        Args:
            face: Input face image.

        Raises:
            ValueError: If shape or dtype is invalid.
        """
        if face is None:
            raise ValueError("Input face is None")
        if face.shape != (112, 112, 3):
            raise ValueError(
                f"Expected shape (112, 112, 3), got {face.shape}"
            )
        if face.dtype != np.uint8:
            raise ValueError(
                f"Expected dtype uint8, got {face.dtype}"
            )
