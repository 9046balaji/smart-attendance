"""
SmartClass EAP — Tier-2 Pose & Geometry Synthesizer

Generates ~15 pose-varied, lighting-varied, and occlusion-varied face images.
Primary approach: MediaPipe Face Mesh + homography warp for pose synthesis.
This is the documented "lighter weight alternative" from doc 02 §2.4.

Variants produced:
    Pose (4):      yaw_left_soft, yaw_right_soft, yaw_left_hard, yaw_right_hard
    Distance (2):  distance_far, distance_close
    Illumination (3): illum_side_left, illum_side_right, illum_top
    Occlusion (3):    occlude_top, occlude_left, occlude_bottom
    Glasses (1):      glasses_overlay
    Roll (2):         roll_left, roll_right

Total: 15 variants. Expected identity-check pass rate: ≥85%.
"""

import logging
import os
from glob import glob
from dataclasses import dataclass, field
from typing import Optional

import cv2
import numpy as np


logger = logging.getLogger(__name__)


# Lazy import mediapipe — support both old (mp.solutions) and new (mp.tasks) API
_MEDIAPIPE_AVAILABLE = False
_MEDIAPIPE_LEGACY = False  # True if using mp.solutions (< 0.10.18)
_MEDIAPIPE_TASKS = False   # True if using mp.tasks (>= 0.10.18)

try:
    import mediapipe as mp
    # Prefer new tasks API (mediapipe >= 0.10.18)
    if hasattr(mp, 'tasks'):
        try:
            from mediapipe.tasks import python as mp_tasks
            from mediapipe.tasks.python import vision as mp_vision
            _MEDIAPIPE_TASKS = True
            _MEDIAPIPE_AVAILABLE = True
        except ImportError:
            pass
    # Fallback to legacy solutions API
    if not _MEDIAPIPE_AVAILABLE and hasattr(mp, 'solutions'):
        _MEDIAPIPE_LEGACY = True
        _MEDIAPIPE_AVAILABLE = True
except ImportError:
    pass


@dataclass
class Tier2Config:
    """Configuration for Tier-2 pose and geometry augmentations."""

    yaw_soft_deg: float = 20.0
    yaw_hard_deg: float = 35.0
    pitch_deg: float = 15.0
    roll_deg: float = 10.0
    illum_bright: float = 1.35
    illum_dark: float = 0.55
    occlusion_top_ratio: float = 0.20
    occlusion_side_ratio: float = 0.30
    distance_far_scale: float = 0.5
    distance_close_scale: float = 1.3
    glasses_library: str = "assets/glasses_library/"


class Tier2PoseSynthesizer:
    """Generates pose-varied and lighting-varied face images for Tier-2.

    Uses MediaPipe Face Mesh (468-point landmarks) to estimate facial
    geometry and applies homography-based perspective warps to simulate
    head rotation. This is lighter than 3DDFA_V2 but runs reliably on CPU.

    Also generates synthetic illumination gradients, occlusion masks,
    distance simulation, and glasses overlays.
    """

    def __init__(
        self,
        config: Optional[Tier2Config] = None,
        random_seed: int = 42,
    ) -> None:
        """Initialize Tier-2 pose synthesizer.

        Args:
            config: Tier-2 augmentation parameters. Uses defaults if None.
            random_seed: Seed for reproducible glasses selection.
        """
        self.cfg = config or Tier2Config()
        self._rng = np.random.RandomState(random_seed)

        # Initialize MediaPipe Face Mesh (supports both old and new API)
        self._face_mesh = None
        self._face_landmarker = None  # New API object

        if _MEDIAPIPE_TASKS:
            try:
                # New MediaPipe tasks API (>= 0.10.18)
                # FaceLandmarker needs a .task model file
                import urllib.request
                import tempfile
                
                # Check local models directory first
                local_model_path = os.path.join("models", "face_landmarker.task")
                if os.path.isfile(local_model_path):
                    model_path = local_model_path
                else:
                    model_url = (
                        "https://storage.googleapis.com/mediapipe-models/"
                        "face_landmarker/face_landmarker/float16/1/"
                        "face_landmarker.task"
                    )
                    model_path = os.path.join(
                        tempfile.gettempdir(), "face_landmarker.task"
                    )
                    if not os.path.isfile(model_path):
                        logger.info("Downloading MediaPipe FaceLandmarker model to temp...")
                        urllib.request.urlretrieve(model_url, model_path)

                base_options = mp_tasks.BaseOptions(
                    model_asset_path=model_path
                )
                options = mp_vision.FaceLandmarkerOptions(
                    base_options=base_options,
                    output_face_blendshapes=False,
                    output_facial_transformation_matrixes=False,
                    num_faces=1,
                )
                self._face_landmarker = mp_vision.FaceLandmarker.create_from_options(
                    options
                )
                logger.info(
                    "MediaPipe FaceLandmarker (tasks API) initialized"
                )
            except Exception as e:
                logger.warning(
                    "Failed to initialize MediaPipe tasks API: %s — "
                    "pose synthesis disabled",
                    e,
                )
                self._face_landmarker = None

        elif _MEDIAPIPE_LEGACY:
            try:
                self._face_mesh = mp.solutions.face_mesh.FaceMesh(
                    static_image_mode=True,
                    max_num_faces=1,
                    refine_landmarks=False,
                    min_detection_confidence=0.5,
                )
                logger.info("MediaPipe Face Mesh (legacy API) initialized")
            except Exception as e:
                logger.warning(
                    "Failed to initialize MediaPipe legacy API: %s", e
                )
                self._face_mesh = None
        else:
            logger.warning(
                "MediaPipe not available — pose synthesis (yaw warp) disabled. "
                "Install with: pip install mediapipe"
            )

        # Load glasses library
        self._glasses_cache = self._load_glasses_library(
            self.cfg.glasses_library
        )
        if self._glasses_cache:
            logger.info(
                "Loaded %d glasses overlays from %s",
                len(self._glasses_cache),
                self.cfg.glasses_library,
            )

    def augment(
        self,
        face: np.ndarray,
        quality_flagged: bool = False,
    ) -> list[tuple[str, np.ndarray]]:
        """Generate all Tier-2 augmented variants.

        Args:
            face: Aligned 112×112 BGR uint8 face crop.
            quality_flagged: If True, skip aggressive pose variants.

        Returns:
            List of (variant_name, augmented_image) tuples.
            Typically 13–15 variants depending on MediaPipe availability.

        Raises:
            ValueError: If input shape is invalid.
        """
        if face is None or face.shape != (112, 112, 3):
            raise ValueError(
                f"Expected (112,112,3) uint8 face, got "
                f"{'None' if face is None else face.shape}"
            )

        variants: list[tuple[str, np.ndarray]] = []

        # --- Pose variants via MediaPipe homography warp ---
        if self._face_landmarker is not None or self._face_mesh is not None:
            variants.extend(
                self._mediapipe_pose_variants(
                    face,
                    skip_hard=quality_flagged,
                )
            )

        # --- Roll variants (simple affine rotation) ---
        variants.extend(self._roll_variants(face))

        # --- Distance simulation variants ---
        variants.extend(self._distance_variants(face))

        # --- Illumination gradient variants ---
        variants.extend(self._illumination_variants(face))

        # --- Occlusion mask variants ---
        variants.extend(self._occlusion_variants(face))

        # --- Glasses overlay ---
        glasses = self._overlay_glasses(face)
        if glasses is not None:
            variants.append(("glasses_overlay", glasses))

        return variants

    # =========================================================================
    # POSE SYNTHESIS — MediaPipe + Homography
    # =========================================================================

    def _mediapipe_pose_variants(
        self,
        face: np.ndarray,
        skip_hard: bool = False,
    ) -> list[tuple[str, np.ndarray]]:
        """Generate yaw-varied faces using MediaPipe Face Mesh landmarks.

        Uses 4 key face landmarks (nose tip, eye corners, chin) to compute
        a homography that simulates yaw rotation by horizontally shifting
        landmark positions proportional to the desired angle.

        Args:
            face: Aligned 112×112 BGR face.

        Returns:
            List of up to 4 (name, image) tuples for yaw variants.
        """
        variants = []
        h, w = face.shape[:2]

        # Get landmarks from whichever API is available
        lm = None
        if self._face_landmarker is not None:
            # New tasks API
            rgb = cv2.cvtColor(face, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            try:
                result = self._face_landmarker.detect(mp_image)
                if result.face_landmarks:
                    lm = result.face_landmarks[0]
            except Exception as e:
                logger.debug("FaceLandmarker.detect failed: %s", e)
                return variants
        elif self._face_mesh is not None:
            # Legacy solutions API
            rgb = cv2.cvtColor(face, cv2.COLOR_BGR2RGB)
            results = self._face_mesh.process(rgb)
            if results.multi_face_landmarks:
                lm = results.multi_face_landmarks[0].landmark

        if lm is None:
            logger.debug("MediaPipe found no face landmarks — skipping pose variants")
            return variants

        # Key landmarks for homography estimation:
        # Index 1  = nose tip
        # Index 33 = left eye outer corner
        # Index 263 = right eye outer corner
        # Index 152 = chin
        src_pts = np.float32([
            [lm[1].x * w, lm[1].y * h],        # nose tip
            [lm[33].x * w, lm[33].y * h],      # left eye outer
            [lm[263].x * w, lm[263].y * h],     # right eye outer
            [lm[152].x * w, lm[152].y * h],     # chin
        ])

        # Define yaw configurations
        # The warp factor is a normalized shift: sin(angle) × face_width × scale
        # Larger factor = more apparent rotation
        yaw_configs = [
            ("yaw_left_soft", -self.cfg.yaw_soft_deg),
            ("yaw_right_soft", self.cfg.yaw_soft_deg),
        ]
        if not skip_hard:
            yaw_configs.extend([
                ("yaw_left_hard", -self.cfg.yaw_hard_deg),
                ("yaw_right_hard", self.cfg.yaw_hard_deg),
            ])

        for name, yaw_deg in yaw_configs:
            # Convert angle to horizontal pixel shift
            # sin(yaw) gives a sub-linear relationship mimicking perspective
            shift = np.sin(np.radians(yaw_deg)) * w * 0.15

            # Each landmark shifts differently to create perspective effect:
            # - Nose (closest to camera) shifts most
            # - Eyes shift less (they're further from the rotation axis)
            # - Chin shifts moderately
            dst_pts = src_pts.copy()
            dst_pts[:, 0] += shift * np.float32([-1.0, -0.5, 0.5, 0.0])

            # Compute perspective transform
            homography, _ = cv2.findHomography(src_pts, dst_pts)
            if homography is None:
                continue

            warped = cv2.warpPerspective(
                face,
                homography,
                (w, h),
                borderMode=cv2.BORDER_REPLICATE,
            )
            variants.append((name, warped))

        # Pitch variants: subtle perspective shift in vertical direction.
        pitch_configs = [
            ("pitch_up", -self.cfg.pitch_deg),
            ("pitch_down", self.cfg.pitch_deg),
        ]
        for name, pitch_deg in pitch_configs:
            vshift = np.sin(np.radians(pitch_deg)) * h * 0.12
            dst_pts = src_pts.copy()
            # Nose/chin move more than eye corners for plausible tilt effect.
            dst_pts[:, 1] += vshift * np.float32([-0.9, -0.4, -0.4, 0.9])

            homography, _ = cv2.findHomography(src_pts, dst_pts)
            if homography is None:
                continue

            warped = cv2.warpPerspective(
                face,
                homography,
                (w, h),
                borderMode=cv2.BORDER_REPLICATE,
            )
            variants.append((name, warped))

        return variants

    # =========================================================================
    # ROLL VARIANTS — Simple affine rotation (±10°)
    # =========================================================================

    def _roll_variants(self, face: np.ndarray) -> list[tuple[str, np.ndarray]]:
        """Generate roll variants using affine rotation.

        Simulates slight head tilt to the side.

        Args:
            face: Aligned 112×112 BGR face.

        Returns:
            2 roll variants (left and right).
        """
        h, w = face.shape[:2]
        center = (w / 2.0, h / 2.0)

        variants = []
        for name, angle in [
            ("roll_left", -self.cfg.roll_deg),
            ("roll_right", self.cfg.roll_deg),
        ]:
            M = cv2.getRotationMatrix2D(center, angle, 1.0)
            rotated = cv2.warpAffine(
                face, M, (w, h), borderMode=cv2.BORDER_REPLICATE
            )
            variants.append((name, rotated))

        return variants

    # =========================================================================
    # DISTANCE SIMULATION
    # =========================================================================

    def _distance_variants(
        self, face: np.ndarray
    ) -> list[tuple[str, np.ndarray]]:
        """Simulate distance variation (front row vs back row students).

        - Far: Downscale → upscale to 112×112 (simulates smaller face + blur)
        - Close: Center crop → upscale to 112×112 (simulates nearby student)

        Args:
            face: Aligned 112×112 BGR face.

        Returns:
            2 distance variants.
        """
        h, w = face.shape[:2]
        variants = []

        # --- Far distance: downscale then upscale ---
        # Simulates a face that's farther from the camera
        far_scale = self.cfg.distance_far_scale
        small_h, small_w = int(h * far_scale), int(w * far_scale)
        if small_h > 10 and small_w > 10:
            small = cv2.resize(face, (small_w, small_h), interpolation=cv2.INTER_AREA)
            # Apply slight Gaussian blur to simulate distance-induced blur
            small = cv2.GaussianBlur(small, (3, 3), 0.5)
            far_img = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
            variants.append(("distance_far", far_img))

        # --- Close distance: center crop + upscale ---
        # Simulates a student sitting closer; face fills more of the frame
        close_scale = self.cfg.distance_close_scale
        crop_size = int(h / close_scale)
        if crop_size > 20:
            y_start = (h - crop_size) // 2
            x_start = (w - crop_size) // 2
            cropped = face[y_start:y_start + crop_size, x_start:x_start + crop_size]
            close_img = cv2.resize(cropped, (w, h), interpolation=cv2.INTER_LINEAR)
            variants.append(("distance_close", close_img))

        return variants

    # =========================================================================
    # SYNTHETIC ILLUMINATION
    # =========================================================================

    def _illumination_variants(
        self, face: np.ndarray
    ) -> list[tuple[str, np.ndarray]]:
        """Generate synthetic directional lighting variants.

        Applies multiplicative gradient masks to simulate:
        - Side window light from left/right
        - Top overhead fluorescent shadow

        This is computationally trivial but covers a critical domain gap.

        Args:
            face: Aligned 112×112 BGR face.

        Returns:
            3 illumination variants.
        """
        h, w = face.shape[:2]
        bright = self.cfg.illum_bright
        dark = self.cfg.illum_dark

        variants = []

        # Left side illumination: left side bright, right side dark
        grad_lr = np.linspace(bright, dark, w, dtype=np.float32)
        mask_left = np.tile(grad_lr, (h, 1))
        variants.append((
            "illum_side_left",
            self._apply_illumination_mask(face, mask_left),
        ))

        # Right side illumination
        grad_rl = np.linspace(dark, bright, w, dtype=np.float32)
        mask_right = np.tile(grad_rl, (h, 1))
        variants.append((
            "illum_side_right",
            self._apply_illumination_mask(face, mask_right),
        ))

        # Top-down illumination: top bright, bottom dark
        grad_tb = np.linspace(bright + 0.05, dark + 0.05, h, dtype=np.float32)
        mask_top = np.tile(grad_tb.reshape(-1, 1), (1, w))
        variants.append((
            "illum_top",
            self._apply_illumination_mask(face, mask_top),
        ))

        return variants

    @staticmethod
    def _apply_illumination_mask(
        img: np.ndarray, mask: np.ndarray
    ) -> np.ndarray:
        """Apply a 2D multiplicative illumination mask to an image.

        Args:
            img: BGR uint8 image, shape (H, W, 3).
            mask: Float32 mask, shape (H, W). Values >1 brighten, <1 darken.

        Returns:
            Illumination-adjusted image, uint8 clipped to [0, 255].
        """
        result = img.astype(np.float32) * mask[:, :, np.newaxis]
        return np.clip(result, 0, 255).astype(np.uint8)

    # =========================================================================
    # OCCLUSION MASKS
    # =========================================================================

    def _occlusion_variants(
        self, face: np.ndarray
    ) -> list[tuple[str, np.ndarray]]:
        """Generate partial occlusion variants.

        Simulates:
        - Top occlusion: hair/forehead coverage or high-angle camera crop
        - Left occlusion: student partially turned away
        - Bottom occlusion: surgical mask or chin occlusion

        Args:
            face: Aligned 112×112 BGR face.

        Returns:
            3 occlusion variants.
        """
        h, w = face.shape[:2]
        variants = []

        # Top occlusion (forehead/hair) — top 20% blacked out
        top = face.copy()
        top_cut = int(h * self.cfg.occlusion_top_ratio)
        top[:top_cut, :] = 0
        variants.append(("occlude_top", top))

        # Left side occlusion — left 30% blacked out
        left = face.copy()
        left_cut = int(w * self.cfg.occlusion_side_ratio)
        left[:, :left_cut] = 0
        variants.append(("occlude_left", left))

        # Bottom occlusion (mask/chin) — bottom 30% blacked out
        bottom = face.copy()
        bottom_start = int(h * (1.0 - self.cfg.occlusion_side_ratio))
        bottom[bottom_start:, :] = 0
        variants.append(("occlude_bottom", bottom))

        return variants

    # =========================================================================
    # GLASSES OVERLAY
    # =========================================================================

    def _load_glasses_library(self, glasses_dir: str) -> list[np.ndarray]:
        """Load glasses PNG images with alpha channels.

        Args:
            glasses_dir: Path to directory containing BGRA .png files.

        Returns:
            List of loaded glasses images (BGRA uint8).
            Empty list if directory doesn't exist or is empty.
        """
        if not os.path.isdir(glasses_dir):
            logger.info(
                "Glasses library not found at %s — glasses overlay disabled",
                glasses_dir,
            )
            return []

        glasses = []
        for path in sorted(glob(os.path.join(glasses_dir, "*.png"))):
            try:
                img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
                if img is not None and img.ndim == 3 and img.shape[2] == 4:
                    glasses.append(img)
                else:
                    logger.warning(
                        "Skipping glasses file (not BGRA): %s", path
                    )
            except cv2.error as e:
                logger.warning("Failed to load glasses file %s: %s", path, e)

        return glasses

    def _overlay_glasses(self, face: np.ndarray) -> Optional[np.ndarray]:
        """Overlay synthetic glasses onto the face image.

        Positions glasses in the upper 40% of the face (covering the eye
        region for an aligned 112×112 crop) using alpha compositing.

        Args:
            face: Aligned 112×112 BGR face.

        Returns:
            Face with glasses overlaid, or None if no glasses available.
        """
        if not self._glasses_cache:
            return None

        h, w = face.shape[:2]

        # Deterministic but varied selection using seeded RNG
        idx = self._rng.randint(0, len(self._glasses_cache))
        glasses = self._glasses_cache[idx].copy()

        # Scale glasses to ~85% of face width
        target_w = int(w * 0.85)
        scale = target_w / glasses.shape[1]
        new_h = int(glasses.shape[0] * scale)
        glasses_resized = cv2.resize(
            glasses, (target_w, new_h), interpolation=cv2.INTER_AREA
        )

        gh, gw = glasses_resized.shape[:2]

        # Position: vertically centered around 28% from top (eye region)
        y_start = int(h * 0.28)
        x_start = (w - gw) // 2

        # Check bounds
        if y_start + gh > h or x_start < 0 or x_start + gw > w:
            return None

        # Alpha compositing
        result = face.copy()
        alpha = glasses_resized[:, :, 3:4].astype(np.float32) / 255.0
        bgr = glasses_resized[:, :, :3].astype(np.float32)
        roi = result[y_start:y_start + gh, x_start:x_start + gw].astype(np.float32)

        blended = (alpha * bgr + (1.0 - alpha) * roi)
        result[y_start:y_start + gh, x_start:x_start + gw] = np.clip(
            blended, 0, 255
        ).astype(np.uint8)

        return result

    def close(self) -> None:
        """Release MediaPipe resources."""
        if self._face_landmarker is not None:
            self._face_landmarker.close()
            self._face_landmarker = None
        if self._face_mesh is not None:
            self._face_mesh.close()
            self._face_mesh = None
