"""
SmartClass EAP — CVLFace Secondary Identity Validator

Optional secondary quality gate using CVLFace ViT-Base model for a second
opinion on identity preservation. Uses a different embedding space from MobileFaceNet,
reducing false-positives from the primary validator.

GRACEFUL DEGRADATION:
    If torch, transformers, or the CVLFace model are not available, is_available()
    returns False and all validate_* methods return full acceptance (pass-through).
    This means the primary MobileFaceNet validator remains the sole gate, which is
    safe and still production-quality.

INSTALLATION (optional):
    pip install torch transformers timm
    # CVLFace model weights are downloaded automatically on first use
    # or place them in model_cache_dir manually

USAGE:
    from hub.cvlface_validator import CVLFaceValidator

    validator = CVLFaceValidator(model_cache_dir="./models/cvlface/")
    if validator.is_available():
        emb = validator.get_embedding(face_112_bgr)
        accepted, rejected = validator.batch_validate_secondary(src_emb, candidates)
"""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────────────────────
# OPTIONAL TORCH/TRANSFORMERS IMPORT
# ──────────────────────────────────────────────────────────────────────────────

try:
    import torch
    _TORCH_OK = True
except ImportError:
    torch = None  # type: ignore[assignment]
    _TORCH_OK = False

try:
    from PIL import Image as _PIL_Image
    _PIL_OK = True
except ImportError:
    _PIL_Image = None  # type: ignore[assignment]
    _PIL_OK = False


class CVLFaceValidator:
    """Secondary identity validator using CVLFace ViT-Base model.

    Conservative secondary gate — only rejects candidates that the primary
    validator accepted but which score below threshold in the CVLFace space.
    Never adds additional candidates.

    CVLFace reference:
        Yixuan Ren et al., "An Efficient Face Recognition Framework with
        Cross-Model Label Integration" (CVLFace ViT-Base-Patch16-112)
        HuggingFace: hf-vision/cvlface_adaface_vit_base_kprpe_webface12m_ls

    Args:
        model_cache_dir: Directory to cache downloaded model weights.
        threshold:       Cosine similarity threshold for secondary rejection.
                         Default 0.25 is deliberately loose (primary threshold
                         is 0.35) — we only reject catastrophic failures here.
        device:          "auto" (default), "cuda", or "cpu".
    """

    # HuggingFace model ID for CVLFace ViT-Base
    _MODEL_ID = "hf-vision/cvlface_adaface_vit_base_kprpe_webface12m_ls"

    def __init__(
        self,
        model_cache_dir: str = "./models/cvlface/",
        threshold: float = 0.25,
        device: str = "auto",
    ) -> None:
        self._threshold = threshold
        self._model: Optional[object] = None
        self._transform: Optional[object] = None
        self._device: str = self._resolve_device(device)
        self._available = False

        if not _TORCH_OK or not _PIL_OK:
            logger.info(
                "CVLFaceValidator: torch or PIL not installed — secondary validator disabled. "
                "Install with: pip install torch transformers timm pillow"
            )
            return

        try:
            self._load_model(model_cache_dir)
        except Exception as e:
            logger.warning(
                "CVLFaceValidator: model load failed (%s) — secondary validator disabled", e
            )

    # ──────────────────────────────────────────────────────────────────────────
    # PUBLIC API
    # ──────────────────────────────────────────────────────────────────────────

    def is_available(self) -> bool:
        """Return True if the CVLFace model is loaded and ready."""
        return self._available

    def get_embedding(self, face_bgr_112: np.ndarray) -> Optional[np.ndarray]:
        """Extract a CVLFace embedding from a 112×112 BGR face crop.

        Args:
            face_bgr_112: Aligned 112×112 BGR uint8 numpy array.

        Returns:
            Normalised (512,) float32 embedding, or None if unavailable.
        """
        if not self._available:
            return None

        try:
            import cv2 as _cv2  # noqa: F401
            face_rgb = face_bgr_112[:, :, ::-1]           # BGR → RGB
            pil_img  = _PIL_Image.fromarray(face_rgb)     # type: ignore[union-attr]
            tensor   = self._transform(pil_img).unsqueeze(0).to(self._device)  # type: ignore[operator]

            with torch.no_grad():  # type: ignore[union-attr]
                emb = self._model(tensor)                  # type: ignore[operator]
                if hasattr(emb, "embeddings"):
                    emb = emb.embeddings
                emb_np = emb.squeeze().cpu().numpy().astype(np.float32)

            norm = float(np.linalg.norm(emb_np))
            if norm < 1e-10:
                return None
            return emb_np / norm

        except Exception as e:
            logger.debug("CVLFace get_embedding failed: %s", e)
            return None

    def batch_validate_secondary(
        self,
        source_emb_cvl:  Optional[np.ndarray],
        candidates:      list[tuple[str, np.ndarray, float]],  # (name, img, primary_sim)
    ) -> tuple[list, list]:
        """Secondary filter on already-primary-accepted candidates.

        Only rejects candidates whose CVLFace similarity falls below threshold.
        Primary-accepted candidates that pass secondary are returned in `still_accepted`.
        Primary-accepted candidates that fail secondary are moved to `additionally_rejected`.

        If CVLFace is unavailable, returns (candidates, []) — full pass-through.

        Args:
            source_emb_cvl: CVLFace embedding of the source (enrolled) face.
                            Use get_embedding() to produce this.
            candidates:     List of (name, image, primary_similarity) from primary validator.

        Returns:
            (still_accepted, additionally_rejected) — each is same tuple format.
        """
        if not self._available or source_emb_cvl is None:
            return list(candidates), []

        still_accepted: list  = []
        additionally_rejected: list = []

        for name, img_var, primary_sim in candidates:
            variant_emb = self.get_embedding(img_var)
            if variant_emb is None:
                # Can't check — conservatively accept
                still_accepted.append((name, img_var, primary_sim))
                continue

            secondary_sim = float(np.dot(source_emb_cvl, variant_emb))
            if secondary_sim >= self._threshold:
                still_accepted.append((name, img_var, primary_sim))
            else:
                logger.debug(
                    "CVLFace secondary rejected '%s': primary=%.3f, cvl=%.3f < %.3f",
                    name, primary_sim, secondary_sim, self._threshold,
                )
                additionally_rejected.append((name, img_var, primary_sim))

        logger.info(
            "CVLFace secondary gate: %d accepted, %d additionally rejected",
            len(still_accepted), len(additionally_rejected),
        )
        return still_accepted, additionally_rejected

    # ──────────────────────────────────────────────────────────────────────────
    # PRIVATE HELPERS
    # ──────────────────────────────────────────────────────────────────────────

    def _load_model(self, cache_dir: str) -> None:
        """Download and load the CVLFace ViT-Base model from HuggingFace.

        Uses transformers AutoModel for loading. The model weights are cached
        locally after first download (typically ~340 MB).

        NOTE: CVLFace uses a 5-point DFA (Dense Face Alignment) for KPRPE
        (Key-Point Relative Position Encoding). The ViT-Base variant expects
        the standard ArcFace 112×112 aligned crop, which is exactly what
        FacePreprocessor produces — no additional alignment step needed.
        """
        try:
            from transformers import AutoModel, AutoFeatureExtractor
        except ImportError:
            raise ImportError("transformers not installed. Install: pip install transformers timm")

        logger.info("Loading CVLFace model from %s (first run may download ~340 MB)", cache_dir)

        model = AutoModel.from_pretrained(
            self._MODEL_ID,
            cache_dir=cache_dir,
            trust_remote_code=True,   # CVLFace uses custom modeling code
        )
        model.eval()
        model.to(self._device)
        self._model = model

        # Standard 112×112 normalization for ArcFace-aligned crops
        try:
            from torchvision import transforms
            self._transform = transforms.Compose([
                transforms.Resize((112, 112)),
                transforms.ToTensor(),
                transforms.Normalize(
                    mean=[0.5, 0.5, 0.5],
                    std=[0.5, 0.5, 0.5],
                ),
            ])
        except ImportError:
            # Fallback: try AutoFeatureExtractor
            self._transform = AutoFeatureExtractor.from_pretrained(
                self._MODEL_ID,
                cache_dir=cache_dir,
                trust_remote_code=True,
            )

        self._available = True
        logger.info("CVLFace ViT-Base loaded (device=%s, threshold=%.2f)", self._device, self._threshold)

    @staticmethod
    def _resolve_device(device: str) -> str:
        """Resolve 'auto' to 'cuda' if available, else 'cpu'."""
        if device == "auto":
            if _TORCH_OK and torch.cuda.is_available():  # type: ignore[union-attr]
                return "cuda"
            return "cpu"
        if device == "cuda":
            if _TORCH_OK and torch.cuda.is_available():  # type: ignore[union-attr]
                return "cuda"
            logger.warning("CVLFace requested device=cuda but CUDA is unavailable; using CPU")
            return "cpu"
        return device
