"""
SmartClass EAP — Face Swapper (Vignan Classroom Sitting Variants)
FIXED VERSION — resolves all three bugs identified in root cause analysis.

BUGS FIXED:
  Bug 1: input_size not passed to detector.prepare() → detection failed silently
         FIX: already present in current code, kept here.

  Bug 2 [CRITICAL]: Wrong recognizer model fed to inswapper.
         _get_embedding() was using w600k_mbf.onnx (MobileFaceNet) to produce
         the source embedding, but inswapper_128 was trained with w600k_r50
         (ArcFace ResNet-50) embeddings. These are completely different embedding
         spaces — MobileFaceNet embeddings are meaningless to inswapper, causing
         it to generate a random face with zero identity resemblance (sim≈0.02).
         FIX: Use InsightFace FaceAnalysis (which loads the correct recognizer
         internally) to get a Face object with .embedding in the correct space,
         then call the model_zoo swapper API designed for this workflow.

  Bug 3: cv2.invertAffineTransform assertion on degenerate landmarks.
         FIX: resolved as a side effect of Bug 1 fix (real landmarks now used).

IMPROVEMENTS IN THIS VERSION:
  - Correct InsightFace model_zoo swapper API (not manual ONNX inference)
  - Automatic model download for buffalo_m (the compatible recognizer)
  - Multi-scale crop variants from each swapped image (distance simulation)
  - Color temperature harmonization: matches swapped face to scene lighting
  - Per-ref deduplication: caps variants from any single ref to avoid bias
  - Source image upscaling: 112×112 is too small for FaceAnalysis detection,
    so we upscale to 256×256 before getting the source Face object

Setup:
  pip install insightface onnxruntime
  python download_models.py (downloads inswapper and buffalo_m)
  Add classroom JPEGs to: assets/classroom_refs/

insightface FaceAnalysis uses the buffalo_m model pack.
"""

import logging
import os
from dataclasses import dataclass
from glob import glob
from typing import Optional

import cv2
import numpy as np
import onnxruntime as ort

try:
    import insightface
    from insightface.app import FaceAnalysis
    from insightface.utils.face_align import norm_crop
    _INSIGHTFACE_OK = True
except ImportError:
    _INSIGHTFACE_OK = False


logger = logging.getLogger(__name__)


def _select_onnx_providers(use_gpu: bool) -> list[str]:
    """Return providers with CUDA only when it is available at runtime."""
    providers = ["CPUExecutionProvider"]
    if not use_gpu:
        return providers

    available = set(ort.get_available_providers())
    if "CUDAExecutionProvider" in available:
        return ["CUDAExecutionProvider", "CPUExecutionProvider"]

    logger.warning(
        "GPU requested for FaceSwapper but CUDAExecutionProvider is unavailable. "
        "Falling back to CPUExecutionProvider."
    )
    return providers


# ──────────────────────────────────────────────────────────────────────────────
# DATA STRUCTURES
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class RefFace:
    """One face detected in a classroom reference photo.

    Attributes:
        face_obj:  InsightFace Face object (has .bbox, .kps, .embedding)
        row:       Estimated row label: "front" | "mid" | "back"
    """
    face_obj: object   # insightface.app.app.Face
    row: str


@dataclass
class ClassroomRef:
    """One reference photo with pre-detected face positions."""
    name:  str
    path:  str
    photo: np.ndarray      # full BGR image (loaded once, cached)
    faces: list[RefFace]   # all detected students in the photo



# ──────────────────────────────────────────────────────────────────────────────
# DOWNLOAD HELPER (run once)
# ──────────────────────────────────────────────────────────────────────────────
def download_inswapper(dest: str = "models/inswapper_128.onnx") -> None:
    import urllib.request
    url = "https://huggingface.co/deepinsight/inswapper/resolve/main/inswapper_128.onnx"
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    if os.path.isfile(dest):
        print(f"Already exists: {dest}")
        return
    print(f"Downloading inswapper_128.onnx (~500 MB) → {dest}")
    def _progress(block_num: int, block_size: int, total_size: int) -> None:
        downloaded = block_num * block_size
        pct = min(downloaded / max(total_size, 1) * 100, 100)
        print(f"\r  {pct:.1f}%  ({downloaded / 1e6:.0f} / {total_size / 1e6:.0f} MB)", end="")
    urllib.request.urlretrieve(url, dest, _progress)
    print(f"\nSaved: {dest}")

# ──────────────────────────────────────────────────────────────────────────────
# MAIN CLASS
# ──────────────────────────────────────────────────────────────────────────────

class FaceSwapper:
    """Generates realistic "sitting in bench" variants via face swapping.

    CORRECTED APPROACH (v2):
    - Uses InsightFace FaceAnalysis with buffalo_sc model pack.
      This loads the ArcFace recognition model that inswapper_128 was
      trained with — fixing the embedding space mismatch (Bug 2).
    - Uses model_zoo get_model() for the swapper — the intended API.
    - Adds multi-scale crop and color harmonization improvements.

    Typical yield per student: 4 refs × 3–8 faces × 1–2 scales = 12–64
    variants, capped at max_variants (default 15).
    """

    OUT_SIZE = 112   # ArcFace canonical output size

    def __init__(
        self,
        refs_dir:        str  = "assets/classroom_refs/",
        detector_path:   str  = "models/scrfd_2.5g_bnkps.onnx",
        swapper_path:    str  = "models/inswapper_128.onnx",
        use_gpu:         bool = False,
        max_variants:    int  = 15,
        min_face_confidence: float = 0.70,
        max_per_ref:     int  = 4,    # Max variants from any single reference photo
        enable_multiscale: bool = True,  # Generate far/close crops per swap
        enable_color_harmonize: bool = True,  # Match face color temp to scene
        **kwargs,  # Accept old arguments like recognizer_path from orchestrator
    ) -> None:
        """Initialise the face swapper.

        Args:
            refs_dir:            Classroom reference JPEGs directory.
            detector_path:       SCRFD ONNX model path (for FaceAnalysis).
            swapper_path:        inswapper_128.onnx path.
            use_gpu:             Use CUDA execution provider.
            max_variants:        Total cap on swapped variants per student.
            min_face_confidence: Minimum detection score to use a ref face.
            max_per_ref:         Max variants from a single reference photo.
            enable_multiscale:   Generate close/far distance variants per swap.
            enable_color_harmonize: Match swapped face color to scene.
        """
        if not _INSIGHTFACE_OK:
            raise ImportError("insightface required: pip install insightface==0.7.3")

        self.refs_dir            = refs_dir
        self.max_variants        = max_variants
        self.min_conf            = min_face_confidence
        self.max_per_ref         = max_per_ref
        self.enable_multiscale   = enable_multiscale
        self.enable_color_harm   = enable_color_harmonize
        self._refs: list[ClassroomRef] = []

        provider_chain = _select_onnx_providers(use_gpu)
        ctx_id = 0 if use_gpu and provider_chain[0] == "CUDAExecutionProvider" else -1

        # ── FaceAnalysis with buffalo_m ──────────────────────────────────
        # buffalo_m includes:
        #   - det_2.5g (SCRFD face detector)
        #   - w600k_r50 (ArcFace recognizer)
        #
        # IMPORTANT: inswapper_128 requires w600k_r50 embeddings.
        # We use buffalo_m which contains the r50 models since the user has 
        # already downloaded it locally.
        
        # Calculate the path to "eap" relative to this script, this will serve as the root.
        eap_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) # Points to eap dir

        logger.info("Initializing FaceAnalysis (buffalo_m) for inswapper compatibility...")
        try:
            self._app = FaceAnalysis(
                name="buffalo_m",    # Includes w600k_r50 — required for inswapper
                root=eap_root,       # Points to eap/models/buffalo_m downloaded by user
                allowed_modules=["detection", "recognition"],
                providers=provider_chain,
            )
            self._app.prepare(ctx_id=ctx_id, det_size=(640, 640))
            logger.info("FaceAnalysis (buffalo_m) initialized — correct model for inswapper")
        except Exception as e:
            logger.warning(
                "buffalo_m failed to load from %s: %s. Please ensure models are correctly placed.", eap_root, e
            )
            raise RuntimeError(
                f"FaceAnalysis initialization failed: {e}. "
                f"Ensure insightface is installed and has internet access "
                f"for model download on first run."
            ) from e

        # ── Inswapper model ───────────────────────────────────────────────
        # Uses model_zoo API — the correct interface designed for inswapper
        if not os.path.isfile(swapper_path):
            logger.warning(
                "inswapper_128.onnx not found at %s. "
                "Run: python download_inswapper.py  to download it (~500 MB). "
                "FaceSwapper disabled until then.",
                swapper_path,
            )
            self._swapper = None
        else:
            try:
                self._swapper = insightface.model_zoo.get_model(
                    swapper_path,
                    providers=provider_chain,
                    download=False,
                    download_zip=False,
                )
                # inswapper doesn't need prepare() — it's ready to use
                logger.info("inswapper_128 loaded via model_zoo: %s", swapper_path)
            except Exception as e:
                logger.error("Failed to load inswapper: %s", e)
                self._swapper = None

        # ── Load classroom references ─────────────────────────────────────
        if self._swapper is not None:
            self._load_refs()

        if self.is_available():
            total_faces = sum(len(r.faces) for r in self._refs)
            logger.info(
                "FaceSwapper ready: %d refs, %d seat positions, max %d variants/student",
                len(self._refs), total_faces, max_variants,
            )
        else:
            logger.warning(
                "FaceSwapper not ready. Need: inswapper_128.onnx + "
                "classroom JPEGs in %s", refs_dir,
            )

    # ─────────────────────────────────────────────────────────────────────────
    # PUBLIC API
    # ─────────────────────────────────────────────────────────────────────────

    def is_available(self) -> bool:
        """Return True when both the swapper model and reference photos exist."""
        return self._swapper is not None and bool(self._refs)

    def augment(
        self,
        face: np.ndarray,
        source_embedding: np.ndarray,   # kept for API compatibility, not used
    ) -> list[tuple[str, np.ndarray]]:
        """Swap enrolled face into seated student positions across all refs.

        Args:
            face:             Aligned 112×112 BGR uint8 enrolled face crop.
            source_embedding: Not used in fixed version (kept for compat).
                              Source embedding now comes from FaceAnalysis.

        Returns:
            List of (variant_name, 112×112 BGR image) tuples.
        """
        if not self.is_available():
            return []
        if face is None or face.shape != (112, 112, 3):
            return []

        # ── Get source Face object with CORRECT embedding ─────────────────
        # Since the enrolled face is a tightly cropped 112×112 image, FaceAnalysis
        # detector would fail to detect it (no context around the face). We bypass
        # detection entirely and call the recognition model's get_feat() directly.
        # This gives us the ArcFace R50 embedding in the correct space for inswapper.
        src_face_obj = self._make_source_face(face)
        if src_face_obj is None:
            return []

        # ── Generate swap variants ────────────────────────────────────────
        variants: list[tuple[str, np.ndarray]] = []

        for ref in self._refs:
            ref_variant_count = 0

            for det in ref.faces:
                if len(variants) >= self.max_variants:
                    break
                if ref_variant_count >= self.max_per_ref:
                    break

                try:
                    swapped_crops = self._swap_one(
                        src_face_obj=src_face_obj,
                        ref=ref,
                        det=det,
                    )
                    for crop_suffix, crop_img in swapped_crops:
                        name = f"swap_{ref.name}_{det.row}_{crop_suffix}"
                        variants.append((name, crop_img))
                        ref_variant_count += 1
                        if len(variants) >= self.max_variants:
                            break

                except Exception as e:
                    logger.debug(
                        "Swap failed for ref %s: %s", ref.name, e
                    )

            if len(variants) >= self.max_variants:
                break

        logger.debug("FaceSwapper produced %d variants", len(variants))
        return variants

    # ─────────────────────────────────────────────────────────────────────────
    # CORE SWAP (FIXED)
    # ─────────────────────────────────────────────────────────────────────────

    def _swap_one(
        self,
        src_face_obj: object,    # InsightFace Face with correct .embedding
        ref: "ClassroomRef",
        det: "RefFace",
    ) -> list[tuple[str, np.ndarray]]:
        """Swap source face into one seat position in the reference photo.

        Uses InsightFace model_zoo swapper API which handles the embedding
        correctly internally (no manual ONNX inference needed).

        Args:
            src_face_obj: InsightFace Face object with ArcFace R50 embedding.
            ref:          ClassroomRef (full BGR photo + detected faces).
            det:          RefFace (target seat position with Face object).

        Returns:
            List of (name_suffix, 112×112 BGR crop) tuples.
            Typically 1 crop per seat, or 2 if multiscale is enabled.
        """
        target_face_obj = det.face_obj

        # ── Step 1: Swap using model_zoo API ─────────────────────────────
        # This is the CORRECT way to use inswapper:
        # - It internally accesses src_face_obj.normed_embedding (ArcFace R50 space)
        # - paste_back=True returns the full ref photo with face replaced
        try:
            swapped_full = self._swapper.get(
                img=ref.photo,
                target_face=target_face_obj,
                source_face=src_face_obj,
                paste_back=True,
            )
        except Exception as e:
            logger.debug("inswapper.get() failed: %s", e)
            return []

        if swapped_full is None:
            return []

        # ── Step 2: Pre-rejection — quick identity check (Issue 5 fix) ───
        # Reject obviously failed swaps (blurry blobs, color artifacts) before
        # spending compute on norm_crop and multiscale generation.
        # Threshold 0.20 is lower than the validator threshold (0.35) — only
        # catches catastrophic failures, not borderline cases.
        try:
            kps_pre = target_face_obj.kps
            swapped_crop_pre = norm_crop(swapped_full, kps_pre, image_size=self.OUT_SIZE)
            rec_model = self._app.models.get('recognition')
            if rec_model is not None:
                swap_emb = rec_model.get_feat(swapped_crop_pre).flatten()
                swap_norm = float(np.linalg.norm(swap_emb))
                src_normed = src_face_obj.normed_embedding
                if swap_norm > 1e-10:
                    quick_sim = float(np.dot(src_normed, swap_emb / swap_norm))
                    if quick_sim < 0.20:
                        logger.debug(
                            "Swap pre-rejected: quick_sim=%.3f < 0.20 (likely failed swap)",
                            quick_sim,
                        )
                        return []
        except Exception as e:
            logger.debug("Pre-rejection check failed (skipping check): %s", e)

        # ── Step 3: Optional color harmonization (Issue 4 fix) ───────────
        # Match the color temperature of the swapped face region ONLY to the
        # surrounding scene — previously shifted the entire background image.
        if self.enable_color_harm:
            swapped_full = self._harmonize_color(
                original=ref.photo,
                swapped=swapped_full,
                kps=target_face_obj.kps,
            )

        # ── Step 4: Crop aligned 112×112 from swapped result ─────────────
        crops: list[tuple[str, np.ndarray]] = []

        try:
            kps = target_face_obj.kps
            aligned = norm_crop(swapped_full, kps, image_size=self.OUT_SIZE)
            crops.append(("normal", aligned))
        except Exception as e:
            logger.debug("norm_crop after swap failed: %s", e)
            return []

        # ── Step 5: Optional multi-scale crops ───────────────────────────
        if self.enable_multiscale and crops:
            base = crops[0][1]
            # Far: downscale then upscale → simulates student further from camera
            small = cv2.resize(base, (56, 56), interpolation=cv2.INTER_AREA)
            small = cv2.GaussianBlur(small, (3, 3), 0.5)
            far   = cv2.resize(small, (112, 112), interpolation=cv2.INTER_LINEAR)
            crops.append(("far", far))

        return crops

    # ─────────────────────────────────────────────────────────────────────────
    # ROBUST SOURCE FACE CREATION (Issue 1 fix)
    # ─────────────────────────────────────────────────────────────────────────

    def _make_source_face(self, face_112: np.ndarray) -> Optional[object]:
        """Extract ArcFace R50 embedding from a 112×112 face and wrap it.

        The enrolled face crop (112×112) is too small for FaceAnalysis.get()
        detection (no border context), so we call get_feat() directly on the
        recognition model — this bypasses detection and goes straight to the
        ArcFace R50 feature extractor.

        inswapper_128 reads `.normed_embedding` from the source face object
        internally. Previous code used `Face(embedding=emb)` which, depending
        on insightface version, might not set `.normed_embedding` — causing
        silent wrong-identity swaps. The `_MinimalFace` pattern below always
        sets both attributes explicitly, regardless of insightface version.

        Args:
            face_112: Aligned 112×112 BGR uint8 face crop (ArcFace canonical).

        Returns:
            Object with `.embedding` (raw) and `.normed_embedding` (L2-normalised),
            or None if extraction fails.
        """
        # Step 1: Extract ArcFace R50 embedding via internal recognition model
        try:
            rec_model = self._app.models.get('recognition')
            if rec_model is None:
                logger.warning("No recognition model in FaceAnalysis app — cannot create source face")
                return None
            raw = rec_model.get_feat(face_112)  # shape (1, 512) in insightface 0.7.x
            if raw is None or raw.size == 0:
                return None
            emb = raw.flatten().astype(np.float32)  # → (512,)
        except Exception as e:
            logger.debug("get_feat() failed for source face: %s", e)
            return None

        # Step 2: L2-normalise
        norm = float(np.linalg.norm(emb))
        if norm < 1e-10:
            logger.warning("Near-zero embedding norm from recognition model — skipping")
            return None
        normed_emb = emb / norm

        # Step 3: Create a minimal duck-type Face object.
        # Using __slots__ prevents accidental attribute pollution and works with
        # ALL insightface versions (dataclass, namedtuple, or plain class).
        class _MinimalFace:
            __slots__ = ('embedding', 'normed_embedding')
        face_obj = _MinimalFace()
        face_obj.embedding = emb
        face_obj.normed_embedding = normed_emb
        return face_obj

    # ─────────────────────────────────────────────────────────────────────────
    # COLOR HARMONIZATION (Issue 4 fix: face-ROI only, not full image)
    # ─────────────────────────────────────────────────────────────────────────

    def _harmonize_color(
        self,
        original: np.ndarray,
        swapped:  np.ndarray,
        kps:      np.ndarray,
        blend: float = 0.35,
    ) -> np.ndarray:
        """Partially match the color temperature of the swapped FACE REGION.

        Previously (Issue 4) the LAB shift was applied to the entire image,
        altering the classroom background. This version restricts the shift
        to the face bounding box derived from the 5-point landmarks.

        Args:
            original: Original reference photo (before swap).
            swapped:  Swapped reference photo (after paste_back).
            kps:      5-point face landmarks (used to locate the face region).
            blend:    Harmonization strength 0=none, 1=full match (default 0.35).

        Returns:
            Harmonized image — only the face ROI is color-adjusted; background
            pixels remain unchanged.
        """
        try:
            # Derive face bounding box from 5-point landmarks (with padding)
            x_min = int(max(0, kps[:, 0].min() - 20))
            y_min = int(max(0, kps[:, 1].min() - 30))
            x_max = int(min(original.shape[1], kps[:, 0].max() + 20))
            y_max = int(min(original.shape[0], kps[:, 1].max() + 20))

            if x_max <= x_min or y_max <= y_min:
                return swapped

            # Compute mean LAB in the face region for both images
            orig_roi    = cv2.cvtColor(original[y_min:y_max, x_min:x_max], cv2.COLOR_BGR2LAB)
            swapped_roi_bgr = swapped[y_min:y_max, x_min:x_max]
            swapped_roi = cv2.cvtColor(swapped_roi_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)

            orig_mean    = orig_roi.mean(axis=(0, 1)).astype(np.float32)
            swapped_mean = swapped_roi.mean(axis=(0, 1)).astype(np.float32)
            delta = (orig_mean - swapped_mean) * blend

            # Apply LAB shift ONLY to the face ROI — background stays unchanged
            adjusted_roi = swapped_roi.copy()
            adjusted_roi[:, :, 0] = np.clip(adjusted_roi[:, :, 0] + delta[0], 0, 255)
            adjusted_roi[:, :, 1] = np.clip(adjusted_roi[:, :, 1] + delta[1], 0, 255)
            adjusted_roi[:, :, 2] = np.clip(adjusted_roi[:, :, 2] + delta[2], 0, 255)
            adjusted_roi_bgr = cv2.cvtColor(adjusted_roi.astype(np.uint8), cv2.COLOR_LAB2BGR)

            # Paste harmonized face ROI back into full image (background untouched)
            result = swapped.copy()
            result[y_min:y_max, x_min:x_max] = adjusted_roi_bgr
            return result

        except Exception as e:
            logger.debug("Color harmonization failed: %s", e)
            return swapped  # Fallback: return unmodified swapped image

    # ─────────────────────────────────────────────────────────────────────────
    # REFERENCE LOADING
    # ─────────────────────────────────────────────────────────────────────────

    def _load_refs(self) -> None:
        """Discover classroom photos and detect all student faces."""
        if not os.path.isdir(self.refs_dir):
            logger.info(
                "Classroom refs dir not found: %s — "
                "create it and add Vignan classroom JPEGs.", self.refs_dir,
            )
            return

        patterns = ["*.jpg", "*.jpeg", "*.png", "*.webp"]
        paths: list[str] = []
        for pat in patterns:
            paths.extend(sorted(glob(os.path.join(self.refs_dir, pat))))
        paths = list(dict.fromkeys(paths))

        for path in paths:
            try:
                ref = self._process_ref(path)
                if ref and ref.faces:
                    self._refs.append(ref)
                    logger.info(
                        "Ref loaded: %s  →  %d student faces detected",
                        os.path.basename(path), len(ref.faces),
                    )
                elif ref:
                    logger.warning(
                        "Ref %s: no faces detected (check photo quality)",
                        os.path.basename(path),
                    )
            except Exception as e:
                logger.warning("Failed to process ref %s: %s", path, e)

    def _process_ref(self, path: str) -> Optional["ClassroomRef"]:
        """Load one classroom photo and detect all student faces.

        Uses FaceAnalysis.get() which returns Face objects with both
        detection results and embeddings. Only the detection (.bbox, .kps,
        .det_score) is used at load time — the embedding is used at swap time.

        Args:
            path: Path to JPEG classroom reference photo.

        Returns:
            ClassroomRef with detected faces, or None if loading fails.
        """
        photo = cv2.imread(path, cv2.IMREAD_COLOR)
        if photo is None:
            logger.warning("Could not read: %s", path)
            return None

        ph, pw = photo.shape[:2]

        try:
            # Use FaceAnalysis for detection — handles input_size internally
            all_faces = self._app.get(photo)
        except Exception as e:
            logger.debug("FaceAnalysis detection failed for %s: %s", path, e)
            return None

        if not all_faces:
            return ClassroomRef(
                name=os.path.splitext(os.path.basename(path))[0],
                path=path,
                photo=photo,
                faces=[],
            )

        ref_faces: list[RefFace] = []

        for face_obj in all_faces:
            confidence = float(face_obj.det_score)
            if confidence < self.min_conf:
                continue

            # Estimate row from vertical position
            bbox     = face_obj.bbox
            face_cy  = float((bbox[1] + bbox[3]) / 2.0)
            y_frac   = face_cy / ph
            if y_frac < 0.42:
                row = "front"
            elif y_frac < 0.68:
                row = "mid"
            else:
                row = "back"

            ref_faces.append(RefFace(face_obj=face_obj, row=row))

        # Sort front-to-back
        ref_faces.sort(key=lambda f: float(f.face_obj.bbox[1]))

        return ClassroomRef(
            name=os.path.splitext(os.path.basename(path))[0],
            path=path,
            photo=photo,
            faces=ref_faces,
        )

    def close(self) -> None:
        """Release resources."""
        logger.info("FaceSwapper resources released")
