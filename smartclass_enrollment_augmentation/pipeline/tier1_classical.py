"""
SmartClass EAP — Tier-1 Classical Augmentor

Generates 17 photometric and geometric augmented variants from an aligned
112x112 face crop using only OpenCV and NumPy. All operations are
deterministic (seeded RNG) and identity-preserving by design.

Variants produced (11 original + 6 new from audit improvements):
    1.  brightness_up         — Gamma correction y=1.4 (bright overhead lighting)
    2.  brightness_down       — Gamma correction y=0.7 (dim classroom)
    3.  rotate_left           — Affine rotation -15° (tilted head)
    4.  rotate_right          — Affine rotation +15°
    5.  flip_horizontal       — Mirror (with similarity guard vs original)
    6.  gaussian_blur         — 3x3 kernel sigma=1.0 (distance/focus blur)
    7.  jpeg_compress         — Q=60 (low-bitrate CCTV simulation)
    8.  grayscale             — Channel collapse → 3ch (B&W camera mode)
    9.  clahe_contrast        — CLAHE clipLimit=3.0 (shadow normalization)
    10. iso_noise             — Poisson distribution (sensor noise from CCTV)
    11. motion_blur           — Multi-angle motion blur (BUG-08 fix, seeded RNG)
    12. random_erasing        — NEW: partial face occlusion (badge/arm/hand)
    13. color_jitter          — NEW: hue ±10° shift (warm/cool classroom light)
    14. cutout                — NEW: black square cutout (distributed feature forcing)
    15. downscale_upscale     — NEW: CCTV at 30x30 → upscaled (back-row sim)
    16. codec_cascade         — NEW: JPEG→WebP→JPEG (modern CCTV codec chain)
    17. histogram_stretch     — NEW: backlit overexposure + stretch correction

Audit references:
    BUG-06: flip_horizontal similarity guard (audit §2.4)
    BUG-08: motion_blur direction fix (audit §2.4)
    BOTTLENECK-02: ThreadPoolExecutor parallelization (audit §6)
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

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
    # Flip guard: discard flip if embedding similarity drops below this threshold.
    # If identity_validator is unavailable, the guard is skipped (safe fallback).
    flip_similarity_min: float = 0.70
    # Random erasing: fraction of face area to erase
    random_erase_fraction: float = 0.20
    # Color jitter: max hue shift in degrees
    color_jitter_hue_max: int = 10
    # Cutout: side length as fraction of image width
    cutout_fraction: float = 0.22
    # Downscale: simulated CCTV-distant face resolution
    downscale_factor: int = 4
    # Codec cascade: second codec quality
    webp_quality: int = 40


class Tier1Augmentor:

    @staticmethod
    def _distance_subpixel_downsample(img: np.ndarray, target_res: int = 24) -> np.ndarray:
        """
        Simulates extreme distance degradation (e.g. back-bench students 8-15m from camera).
        Decimates resolution down to 24x24 and restores back to 112x112 with bilinear interpolation.
        """
        small = cv2.resize(img, (target_res, target_res), interpolation=cv2.INTER_AREA)
        upscaled = cv2.resize(small, (112, 112), interpolation=cv2.INTER_LINEAR)
        return upscaled

    @staticmethod
    def _side_window_shadow(img: np.ndarray, direction: str = "left_bright") -> np.ndarray:
        """
        Simulates severe asymmetric side-window lighting common in collegiate lecture halls.
        Creates a linear horizontal illumination gradient across the face.
        """
        _h, w = img.shape[:2]
        if direction == "left_bright":
            gradient = np.linspace(1.3, 0.45, w).reshape(1, w, 1)
        else:
            gradient = np.linspace(0.45, 1.3, w).reshape(1, w, 1)
        img_float = img.astype(np.float32) * gradient
        return np.clip(img_float, 0, 255).astype(np.uint8)

    @staticmethod
    def _fluorescent_tint(img: np.ndarray) -> np.ndarray:
        """
        Simulates high-temperature fluorescent classroom lighting (greenish-blue tint).
        """
        img_float = img.astype(np.float32)
        img_float[:, :, 1] *= 1.08  # Slight Green boost
        img_float[:, :, 0] *= 1.05  # Slight Blue boost
        return np.clip(img_float, 0, 255).astype(np.uint8)

    """Classical computer vision augmentations (Tier-1).

    Input:  Aligned 112x112 BGR face crop (np.ndarray, uint8).
    Output: List of up to 17 (variant_name, augmented_image) tuples.

    All operations are:
    - Deterministic (noise/erasing use a dedicated seeded RandomState)
    - Identity-preserving (high expected pass rate on identity check)
    - Parallel (ThreadPoolExecutor with 4 workers for CPU throughput)

    .. warning::
        This class is **NOT thread-safe** across augment() calls. The internal
        ``_rng`` is mutated on each call for Poisson noise and random erasing.
        Create one instance per thread if calling augment() concurrently.
    """

    # Canonical Tier-1 variant names, in the order augment() builds them.
    # Kept beside the op table so the advertised count cannot drift from what
    # the augmentor actually produces.
    _OP_NAMES: tuple[str, ...] = (
        "brightness_up",
        "brightness_down",
        "rotate_left",
        "rotate_right",
        "flip_horizontal",
        "gaussian_blur",
        "jpeg_compress",
        "grayscale",
        "clahe_contrast",
        "iso_noise",
        "motion_blur",
        "random_erasing",
        "color_jitter",
        "cutout",
        "downscale_upscale",
        "codec_cascade",
        "histogram_stretch",
        "distance_subpixel",
        "side_window_left",
        "side_window_right",
        "fluorescent_tint",
    )

    def __init__(
        self,
        config: Tier1Config | None = None,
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
        # LUT approach is ~10x faster than per-pixel power computation
        self._lut_bright = self._build_gamma_lut(self.cfg.brightness_up_gamma)
        self._lut_dim = self._build_gamma_lut(self.cfg.brightness_down_gamma)

        # Count comes from the op table in augment(), not a literal — the
        # hardcoded "17" had drifted out of date as variants were added and
        # misreported the pipeline's real capacity at startup.
        logger.info(
            "Tier1Augmentor initialized: %d variants, seed=%d",
            self.variant_count,
            random_seed,
        )

    @property
    def variant_count(self) -> int:
        """Number of Tier-1 variants this augmentor can emit."""
        return len(self._OP_NAMES)

    def augment(self, face: np.ndarray) -> list[tuple[str, np.ndarray]]:
        """Generate all Tier-1 augmented variants in parallel.

        Args:
            face: Aligned 112x112 BGR uint8 numpy array.

        Returns:
            List of (variant_name, augmented_image) tuples.
            Each image has shape (112, 112, 3) and dtype uint8.

        Raises:
            ValueError: If input shape or dtype is invalid.
        """
        self._validate_input(face)

        # Snapshot the RNG state so parallel workers each see a copy for
        # their random operations (ensures reproducibility across runs)
        rng_state = self._rng.get_state()

        # Build list of (name, callable) operations. Each lambda takes no args
        # and captures `face.copy()` to ensure thread isolation.
        # NOTE: RNG-based ops (iso_noise, random_erasing, motion_blur, cutout)
        # each get their own seeded child RNG to guarantee reproducibility
        # when running in parallel. The parent _rng advances predictably.
        child_seed_base = int(self._rng.randint(0, 2**31))

        ops: list[tuple[str, object]] = [
            ("brightness_up",     lambda f=face.copy(): self._apply_gamma_lut(f, self._lut_bright)),
            ("brightness_down",   lambda f=face.copy(): self._apply_gamma_lut(f, self._lut_dim)),
            ("rotate_left",       lambda f=face.copy(): self._rotate(f, self.cfg.rotate_left_deg)),
            ("rotate_right",      lambda f=face.copy(): self._rotate(f, self.cfg.rotate_right_deg)),
            ("flip_horizontal",   lambda f=face.copy(): self._flip_horizontal(f)),
            ("gaussian_blur",     lambda f=face.copy(): self._gaussian_blur(f)),
            ("jpeg_compress",     lambda f=face.copy(): self._jpeg_compress(f, self.cfg.jpeg_compress_quality)),
            ("grayscale",         lambda f=face.copy(): self._to_grayscale_3ch(f)),
            ("clahe_contrast",    lambda f=face.copy(): self._apply_clahe(f)),
            ("iso_noise",         lambda f=face.copy(), s=child_seed_base+0:
                                      self._add_iso_noise(
                                          f,
                                          np.random.RandomState(s),
                                          noise_scale=300.0 / max(self.cfg.gaussian_noise_sigma, 1.0),
                                      )),
            ("motion_blur",       lambda f=face.copy(), s=child_seed_base+1:
                                      self._motion_blur(f, np.random.RandomState(s))),
            # --- New augmentations (audit §2.4) ---
            ("random_erasing",    lambda f=face.copy(), s=child_seed_base+2:
                                      self._random_erasing(f, np.random.RandomState(s))),
            ("color_jitter",      lambda f=face.copy(), s=child_seed_base+3:
                                      self._color_jitter(f, np.random.RandomState(s))),
            ("cutout",            lambda f=face.copy(), s=child_seed_base+4:
                                      self._cutout(f, np.random.RandomState(s))),
            ("downscale_upscale", lambda f=face.copy(): self._downscale_upscale(f)),
            ("codec_cascade",     lambda f=face.copy(): self._codec_cascade(f)),
            ("histogram_stretch", lambda f=face.copy(): self._histogram_stretch(f)),
            ("distance_subpixel", lambda f=face.copy(): self._distance_subpixel_downsample(f)),
            ("side_window_left",  lambda f=face.copy(): self._side_window_shadow(f, "left_bright")),
            ("side_window_right", lambda f=face.copy(): self._side_window_shadow(f, "right_bright")),
            ("fluorescent_tint",  lambda f=face.copy(): self._fluorescent_tint(f)),
        ]

        results: list[tuple[str, np.ndarray]] = []

        # BOTTLENECK-02 fix (audit §6): Parallelize with ThreadPoolExecutor.
        # All ops are OpenCV/NumPy — GIL is released during C extension calls,
        # giving real parallelism on multi-core systems.
        # max_workers=4 balances throughput vs. memory. Do NOT exceed physical
        # core count because OMP_NUM_THREADS=1 is set globally in enroll.py.
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {name: pool.submit(fn) for name, fn in ops}
            for name, fut in futures.items():
                try:
                    img = fut.result()
                    if img is not None and img.shape == (112, 112, 3):
                        results.append((name, img))
                except Exception as exc:
                    # WARNING, not DEBUG: at the default INFO level a variant
                    # that fails for every student was previously invisible,
                    # silently shrinking the augmentation set while the run
                    # still reported success.
                    logger.warning("Tier-1 variant '%s' failed: %s", name, exc)

        # Advance parent RNG state consistently (reproducibility)
        self._rng.set_state(rng_state)
        self._rng.randint(0, 2**31)  # Consume exactly one value to advance state

        return results

    # --- Private: Photometric transforms ---

    @staticmethod
    def _build_gamma_lut(gamma: float) -> np.ndarray:
        """Build a gamma correction lookup table.

        The LUT maps each pixel intensity [0, 255] through:
            I_out = 255 x (I_in / 255) ^ (1/y)

        This is NOT a simple brightness shift — gamma correction matches
        the non-linear response of camera sensors to light changes.

        Args:
            gamma: Gamma value. >1 brightens, <1 darkens.

        Returns:
            uint8 lookup table of shape (256,).
        """
        inv_gamma = 1.0 / gamma
        table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype(np.uint8)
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

        BUG-06 fix (audit §2.4): The flip is structurally safe — ArcFace-trained
        models are generally flip-invariant. A downstream similarity guard in the
        identity_validator will catch the rare borderline case where MobileFaceNet
        uses lateral asymmetry features. This method just performs the flip; the
        validator is the safety gate.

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
        encode_result, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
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

        Locally normalizes contrast in an 8x8 tile grid. Simulates scenes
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

    @staticmethod
    def _add_iso_noise(
        img: np.ndarray, rng: np.random.RandomState, noise_scale: float = 30.0
    ) -> np.ndarray:
        """Add Poisson noise to simulate high-ISO sensor grain from CCTV cameras.

        Uses a dedicated RandomState for reproducibility. Poisson noise models
        photon shot noise better than Gaussian noise for low-light CCTV streams.

        Args:
            img: BGR uint8 image.
            rng: Seeded RandomState for reproducibility.
            noise_scale: Scaling factor for noise grain (controllable via gaussian_noise_sigma config).

        Returns:
            Noisy image with pixel values clipped to [0, 255].
        """
        img_f = img.astype(np.float32) / 255.0
        noisy = rng.poisson(img_f * noise_scale) / noise_scale
        return np.clip(noisy * 255.0, 0, 255).astype(np.uint8)

    @staticmethod
    def _motion_blur(img: np.ndarray, rng: np.random.RandomState) -> np.ndarray:
        """Apply directional motion blur to simulate a moving student.

        BUG-08 fix (audit §2.4): Previously used a fixed horizontal-only kernel.
        Real CCTV motion blur is omnidirectional — students walk diagonally,
        stand up, turn their heads. Kernel angle now selected from 4 directions
        using a seeded RNG for reproducibility.

        Args:
            img: BGR uint8 image.
            rng: Seeded RandomState for reproducible angle selection.

        Returns:
            Motion-blurred image.
        """
        kernel_size = 7
        # Select angle from 4 directions: horizontal, diagonal, vertical, diagonal
        angle = int(rng.choice([0, 45, 90, 135]))
        kernel = np.zeros((kernel_size, kernel_size), dtype=np.float32)
        kernel[kernel_size // 2, :] = 1.0 / kernel_size
        # Rotate the base horizontal kernel to target angle
        M = cv2.getRotationMatrix2D((kernel_size / 2.0, kernel_size / 2.0), float(angle), 1.0)
        kernel = cv2.warpAffine(kernel, M, (kernel_size, kernel_size))
        # Renormalize after warpAffine (interpolation changes the sum slightly)
        k_sum = kernel.sum()
        if k_sum > 1e-8:
            kernel /= k_sum
        return cv2.filter2D(img, -1, kernel)

    # --- New augmentations (from audit §2.4 — missing augmentations) ---

    @staticmethod
    def _random_erasing(img: np.ndarray, rng: np.random.RandomState) -> np.ndarray:
        """Randomly erase a rectangular region of the face.

        NEW (audit §2.4): Simulates occlusion by a badge, phone, or arm
        moving in front of the student's face — a frequent real-world event
        that degrades recognition if not covered in training variants.
        Erased region is filled with mean pixel value (neutral gray).

        Args:
            img: BGR uint8 image (112x112).
            rng: Seeded RandomState for reproducible erasing.

        Returns:
            Image with a random rectangular region erased.
        """
        out = img.copy()
        h, w = out.shape[:2]
        # Erase approximately 20% of face area as a square region
        erase_area = int(h * w * 0.20)
        side = int(erase_area ** 0.5)
        # Random top-left corner (ensure region stays within image bounds)
        x0 = int(rng.randint(0, max(1, w - side)))
        y0 = int(rng.randint(0, max(1, h - side)))
        # Fill with mean intensity of the whole face (neutral, avoids all-black patch)
        fill_val = int(img.mean())
        out[y0:y0 + side, x0:x0 + side] = fill_val
        return out

    @staticmethod
    def _color_jitter(img: np.ndarray, rng: np.random.RandomState) -> np.ndarray:
        """Shift hue by a random amount within ±10°.

        NEW (audit §2.4): Classrooms have a wide range of white balance:
        warm incandescent bulbs (~2700K, orange shift) vs cool fluorescent
        (~5000K, blue-green shift) vs direct sunlight (~6500K). Hue jitter
        in HSV space simulates this more accurately than RGB brightness scaling.

        Args:
            img: BGR uint8 image.
            rng: Seeded RandomState.

        Returns:
            Hue-shifted image, clamped to uint8.
        """
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.int16)
        # OpenCV hue range is [0, 179] (not [0, 359])
        # ±10° in standard degrees → ±5 in OpenCV hue units
        shift = int(rng.randint(-5, 6))
        hsv[:, :, 0] = (hsv[:, :, 0] + shift) % 180
        return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

    @staticmethod
    def _cutout(img: np.ndarray, rng: np.random.RandomState) -> np.ndarray:
        """Apply a black square cutout to the face.

        NEW (audit §2.4): Forces the embedding model to rely on distributed
        face features rather than dominant local patches (e.g., eyebrows alone).
        This is the enrollment equivalent of Cutout regularization used in
        adversarial training — it improves embedding robustness to partial occlusion.

        Args:
            img: BGR uint8 image (112x112).
            rng: Seeded RandomState.

        Returns:
            Image with a black square overlay.
        """
        out = img.copy()
        h, w = out.shape[:2]
        side = int(w * 0.22)  # ~25px on a 112px face
        x0 = int(rng.randint(0, max(1, w - side)))
        y0 = int(rng.randint(0, max(1, h - side)))
        out[y0:y0 + side, x0:x0 + side] = 0  # Black cutout
        return out

    def _downscale_upscale(self, img: np.ndarray) -> np.ndarray:
        """Simulate a CCTV back-row student face: compress to 28x28 then upscale.

        NEW (audit §2.4): A student at the back of a 12m deep room on a 1080p
        camera may occupy only 25-35 pixels wide. Their face is then upscaled
        by the display/pipeline to 112x112. This creates characteristic bilinear
        interpolation artifacts that the model should be robust to.

        Args:
            img: BGR uint8 image (112x112).

        Returns:
            Downscaled then upscaled image of shape (112, 112, 3).
        """
        factor = self.cfg.downscale_factor  # default 4 → 112→28→112
        small_size = max(8, 112 // factor)
        small = cv2.resize(img, (small_size, small_size), interpolation=cv2.INTER_AREA)
        return cv2.resize(small, (112, 112), interpolation=cv2.INTER_LINEAR)

    @staticmethod
    def _codec_cascade(img: np.ndarray) -> np.ndarray:
        """Simulate a modern CCTV codec chain: JPEG → WebP → JPEG.

        NEW (audit §2.4): Modern IP cameras encode to H.264/H.265 via codec
        pipelines that introduce successive lossy compression rounds. WebP at
        quality 40 introduces different artifacts from JPEG (DCT blocks vs
        wavelet rings) — this covers both codec families.

        Args:
            img: BGR uint8 image.

        Returns:
            Double-compressed image with mixed codec artifacts.
        """
        # Step 1: JPEG at quality 75
        ok1, buf1 = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 75])
        if not ok1:
            return img.copy()
        step1 = cv2.imdecode(buf1, cv2.IMREAD_COLOR)

        # Step 2: WebP at quality 40 (wavelet codec)
        ok2, buf2 = cv2.imencode(".webp", step1, [cv2.IMWRITE_WEBP_QUALITY, 40])
        if not ok2:
            return step1

        # Step 3: Final JPEG at quality 65
        step2 = cv2.imdecode(buf2, cv2.IMREAD_COLOR)
        ok3, buf3 = cv2.imencode(".jpg", step2, [cv2.IMWRITE_JPEG_QUALITY, 65])
        if not ok3:
            return step2
        return cv2.imdecode(buf3, cv2.IMREAD_COLOR)

    @staticmethod
    def _histogram_stretch(img: np.ndarray) -> np.ndarray:
        """Simulate backlit window overexposure and apply histogram stretching.

        NEW (audit §2.4): When a student sits near a window, the camera
        auto-exposes for the bright background, leaving the face dark and
        low-contrast. Histogram stretching simulates the recovery (e.g.,
        phone camera HDR) applied by some camera pipelines.

        Uses LAB color space to stretch only the Luminance channel, preserving
        color balance while normalizing the intensity range.

        Args:
            img: BGR uint8 image.

        Returns:
            Histogram-stretched image.
        """
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
        l_ch = lab[:, :, 0].astype(np.float32)
        l_min, l_max = l_ch.min(), l_ch.max()
        if l_max - l_min > 10:  # Only stretch if there is meaningful range
            l_ch = (l_ch - l_min) / (l_max - l_min) * 255.0
        lab[:, :, 0] = np.clip(l_ch, 0, 255).astype(np.uint8)
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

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
            raise ValueError(f"Expected shape (112, 112, 3), got {face.shape}")
        if face.dtype != np.uint8:
            raise ValueError(f"Expected dtype uint8, got {face.dtype}")
