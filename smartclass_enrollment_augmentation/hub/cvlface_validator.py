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

import importlib.util
import io
import logging
import os
import sys
import warnings
from contextlib import contextmanager, redirect_stderr, redirect_stdout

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
    _MODEL_ID = "minchul/cvlface_adaface_vit_base_kprpe_webface12m"

    # Pinned commit, not a branch name. This matters more here than anywhere
    # else in the repo: CVLFace ships custom modeling code, so the loads below
    # pass trust_remote_code=True. Unpinned, that combination executes whatever
    # Python the repo owner has at HEAD on the day the model is first pulled —
    # inside the enrolment pipeline, with filesystem and network access.
    # Pinning turns "run their latest code" into "run exactly this reviewed
    # commit".
    #
    # Refresh deliberately:
    #   curl -s https://huggingface.co/api/models/minchul/cvlface_adaface_vit_base_kprpe_webface12m | jq -r .sha
    _MODEL_REVISION = "daefd5012d369588bd214fbaf4cc6b1d286e7066"

    def __init__(
        self,
        model_cache_dir: str = "./models/cvlface/",
        threshold: float = 0.25,  # Class default — DEPLOYED value is 0.40 (set via cvlface.threshold in eap_config.yaml)
        device: str = "auto",
    ) -> None:
        self._threshold = threshold
        self._model: object | None = None
        self._transform: object | None = None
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
                "CVLFaceValidator: model load failed (%s) — secondary validator disabled",
                e,
            )

    # ──────────────────────────────────────────────────────────────────────────
    # PUBLIC API
    # ──────────────────────────────────────────────────────────────────────────

    def is_available(self) -> bool:
        """Return True if the CVLFace model is loaded and ready."""
        return self._available

    def get_embedding(self, face_bgr_112: np.ndarray) -> np.ndarray | None:
        """Extract a CVLFace embedding from a 112x112 BGR face crop.

        Args:
            face_bgr_112: Aligned 112x112 BGR uint8 numpy array.

        Returns:
            Normalised (512,) float32 embedding, or None if unavailable.
        """
        if not self._available:
            return None

        try:
            import cv2 as _cv2  # noqa: F401

            face_rgb = face_bgr_112[:, :, ::-1]  # BGR → RGB
            pil_img = _PIL_Image.fromarray(face_rgb)  # type: ignore[union-attr]
            tensor = self._transform(pil_img).unsqueeze(0).to(self._device)  # type: ignore[operator]

            with torch.no_grad():  # type: ignore[union-attr]
                emb = self._model(tensor)  # type: ignore[operator]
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

    def get_embeddings_batch(self, faces_bgr_112: list[np.ndarray]) -> np.ndarray | None:
        """Extract CVLFace embeddings from a batch of 112x112 BGR face crops.

        Args:
            faces_bgr_112: List of aligned 112x112 BGR uint8 numpy arrays.

        Returns:
            Normalised (N, 512) float32 embeddings, or None if unavailable.
        """
        if not self._available or not faces_bgr_112:
            return None

        try:
            import cv2 as _cv2  # noqa: F401

            tensors = []
            for face_bgr in faces_bgr_112:
                face_rgb = face_bgr[:, :, ::-1]
                pil_img = _PIL_Image.fromarray(face_rgb)
                tensors.append(self._transform(pil_img))

            batch_tensor = torch.stack(tensors).to(self._device)

            with torch.no_grad():
                emb = self._model(batch_tensor)
                if hasattr(emb, "embeddings"):
                    emb = emb.embeddings
                # Flatten the feature dimension, keep batch dimension
                emb_np = emb.cpu().numpy().astype(np.float32)
                emb_np = emb_np.reshape(emb_np.shape[0], -1)

            norms = np.linalg.norm(emb_np, axis=1, keepdims=True)
            norms[norms < 1e-10] = 1.0
            return emb_np / norms

        except Exception as e:
            logger.debug("CVLFace get_embeddings_batch failed: %s", e)
            return None

    def batch_validate_secondary(
        self,
        source_emb_cvl: np.ndarray | None,
        candidates: list[tuple[str, np.ndarray, float]],  # (name, img, primary_sim)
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

        still_accepted: list = []
        additionally_rejected: list = []

        if not candidates:
            return still_accepted, additionally_rejected

        faces = [c[1] for c in candidates]
        variant_embs = self.get_embeddings_batch(faces)

        if variant_embs is None:
            # Can't check — conservatively accept all
            return list(candidates), []

        similarities = np.dot(variant_embs, source_emb_cvl)

        for i, (name, img_var, primary_sim) in enumerate(candidates):
            secondary_sim = float(similarities[i])
            if secondary_sim >= self._threshold:
                still_accepted.append((name, img_var, primary_sim))
            else:
                logger.debug(
                    "CVLFace secondary rejected '%s': primary=%.3f, cvl=%.3f < %.3f",
                    name,
                    primary_sim,
                    secondary_sim,
                    self._threshold,
                )
                additionally_rejected.append((name, img_var, primary_sim))

        logger.info(
            "CVLFace secondary gate: %d accepted, %d additionally rejected",
            len(still_accepted),
            len(additionally_rejected),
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
        the standard ArcFace 112x112 aligned crop, which is exactly what
        FacePreprocessor produces — no additional alignment step needed.
        """
        try:
            from transformers import AutoFeatureExtractor, AutoModel
        except ImportError:
            raise ImportError("transformers not installed. Install: pip install transformers timm")

        hf_cache_dir = self._resolve_hf_cache_dir(cache_dir)
        model_source, is_local = self._resolve_model_source(cache_dir)
        support_dir = self._resolve_legacy_support_dir()

        # Prefer direct local wrapper loading when bundled assets are present.
        if is_local:
            logger.info("Loading CVLFace model via direct local wrapper: %s", model_source)
            model = self._load_local_wrapper_model(model_source)
            model.eval()
            model.to(self._device)
            self._model = model
        elif support_dir:
            try:
                logger.info(
                    "Loading CVLFace model via bundled local wrapper fallback: %s",
                    support_dir,
                )
                model = self._load_local_wrapper_model(support_dir)
                model.eval()
                model.to(self._device)
                self._model = model
                is_local = True
                model_source = support_dir
            except Exception:
                self._model = None
        if self._model is None:
            if is_local:
                logger.info("Loading CVLFace model from local folder: %s", model_source)
                try:
                    model = self._load_local_model(model_source, AutoModel)
                except Exception as e:
                    logger.warning(
                        "Local CVLFace load failed (%s). Falling back to HuggingFace id '%s'.",
                        e,
                        self._MODEL_ID,
                    )
                    is_local = False
                    model_source = self._MODEL_ID
                    model = AutoModel.from_pretrained(
                        self._MODEL_ID,
                        revision=self._MODEL_REVISION,
                        cache_dir=hf_cache_dir,
                        trust_remote_code=True,
                    )
            else:
                logger.info(
                    "Loading CVLFace model from HuggingFace id '%s' with cache_dir=%s",
                    self._MODEL_ID,
                    hf_cache_dir,
                )
                with self._legacy_wrapper_context(support_dir):
                    model = AutoModel.from_pretrained(
                        self._MODEL_ID,
                        revision=self._MODEL_REVISION,
                        cache_dir=hf_cache_dir,
                        trust_remote_code=True,  # CVLFace uses custom modeling code
                    )
            model.eval()
            model.to(self._device)
            self._model = model

        # Standard 112x112 normalization for ArcFace-aligned crops
        try:
            from torchvision import transforms

            self._transform = transforms.Compose(
                [
                    transforms.Resize((112, 112)),
                    transforms.ToTensor(),
                    transforms.Normalize(
                        mean=[0.5, 0.5, 0.5],
                        std=[0.5, 0.5, 0.5],
                    ),
                ]
            )
        except ImportError:
            # Fallback: try AutoFeatureExtractor
            if is_local:
                try:
                    self._transform = self._load_local_model(model_source, AutoFeatureExtractor)
                except Exception:
                    with self._legacy_wrapper_context(support_dir):
                        self._transform = AutoFeatureExtractor.from_pretrained(
                            self._MODEL_ID,
                            revision=self._MODEL_REVISION,
                            cache_dir=hf_cache_dir,
                            trust_remote_code=True,
                        )
            else:
                with self._legacy_wrapper_context(support_dir):
                    self._transform = AutoFeatureExtractor.from_pretrained(
                        self._MODEL_ID,
                        revision=self._MODEL_REVISION,
                        cache_dir=hf_cache_dir,
                        trust_remote_code=True,
                    )

        self._available = True
        logger.info(
            "CVLFace ViT-Base loaded (device=%s, threshold=%.2f)",
            self._device,
            self._threshold,
        )

    @staticmethod
    def _load_local_model(model_dir: str, loader_cls: object) -> object:
        """Load a trust_remote_code model from a local folder with path quirks.

        Some third-party wrappers use absolute imports like `from models import ...`
        and relative file opens like `open('pretrained_model/model.yaml')`.
        We temporarily add `model_dir` to sys.path and switch cwd so those legacy
        assumptions resolve correctly.
        """
        model_dir = os.path.abspath(model_dir)
        prev_cwd = os.getcwd()
        inserted = False
        try:
            if model_dir not in sys.path:
                sys.path.insert(0, model_dir)
                inserted = True
            os.chdir(model_dir)
            return loader_cls.from_pretrained(
                model_dir,
                trust_remote_code=True,
                local_files_only=True,
            )
        finally:
            os.chdir(prev_cwd)
            if inserted:
                try:
                    sys.path.remove(model_dir)
                except ValueError:
                    pass

    @staticmethod
    def _load_local_wrapper_model(model_dir: str) -> object:
        """Load CVLFace directly from local wrapper module and bundled weights."""
        model_dir = os.path.abspath(model_dir)
        wrapper_path = os.path.join(model_dir, "wrapper.py")
        if not os.path.isfile(wrapper_path):
            raise FileNotFoundError(f"wrapper.py not found in {model_dir}")

        with CVLFaceValidator._legacy_wrapper_context(model_dir):
            spec = importlib.util.spec_from_file_location("cvlface_local_wrapper", wrapper_path)
            if spec is None or spec.loader is None:
                raise RuntimeError(f"Could not create import spec for {wrapper_path}")
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module

            with CVLFaceValidator._quiet_startup_context():
                spec.loader.exec_module(module)
                cfg = module.ModelConfig()
                model = module.CVLFaceRecognitionModel(cfg)
                return model

    @staticmethod
    @contextmanager
    def _quiet_startup_context():
        """Suppress noisy optional CVLFace bootstrap warnings unless disabled.

        Set CVLFACE_QUIET_STARTUP=0 to see full third-party stdout/stderr.
        """
        quiet = os.environ.get("CVLFACE_QUIET_STARTUP", "1").strip().lower()
        if quiet in {"0", "false", "no", "off"}:
            yield
            return

        null_fd = os.open(os.devnull, os.O_WRONLY)
        stdout_backup = os.dup(1)
        stderr_backup = os.dup(2)
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore", message="Importing from timm.models.layers is deprecated"
            )
            warnings.filterwarnings("ignore", category=FutureWarning)
            warnings.filterwarnings("ignore", category=UserWarning)
            try:
                # Redirect OS-level fds so subprocess noise is also silenced.
                os.dup2(null_fd, 1)
                os.dup2(null_fd, 2)
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    yield
            finally:
                os.dup2(stdout_backup, 1)
                os.dup2(stderr_backup, 2)
                os.close(stdout_backup)
                os.close(stderr_backup)
                os.close(null_fd)

    @staticmethod
    def _resolve_model_source(cache_dir: str) -> tuple[str, bool]:
        """Resolve model source with local-first preference.

        Returns:
            (source, is_local)
            - source is either a local folder path or HF model id.
            - is_local indicates whether source is a local folder.
        """

        def _is_model_dir(path: str) -> bool:
            return (
                os.path.isdir(path)
                and os.path.isfile(os.path.join(path, "config.json"))
                and (
                    os.path.isfile(os.path.join(path, "model.safetensors"))
                    or os.path.isfile(os.path.join(path, "model.pt"))
                )
            )

        # 1) Configured directory itself may point directly to the model folder.
        if _is_model_dir(cache_dir):
            return cache_dir, True

        # 2) Configured cache directory may contain the model folder.
        nested = os.path.join(cache_dir, "cvlface_adaface_vit_base_kprpe_webface12m")
        if _is_model_dir(nested):
            return nested, True

        # 3) Fallback to remote model id using cache_dir.
        return CVLFaceValidator._MODEL_ID, False

    @staticmethod
    def _resolve_hf_cache_dir(cache_dir: str) -> str:
        """Resolve a Windows-safe cache dir for HuggingFace downloads.

        Long nested project paths can exceed Win32 path limits when HF creates
        snapshot directories. Prefer a short cache root on Windows.
        """
        cache_dir_abs = os.path.abspath(cache_dir)
        if os.name != "nt":
            os.makedirs(cache_dir_abs, exist_ok=True)
            return cache_dir_abs

        # Allow explicit override.
        env_cache = os.environ.get("CVLFACE_HF_CACHE", "").strip()
        if env_cache:
            os.makedirs(env_cache, exist_ok=True)
            return env_cache

        # Use a short default cache path on Windows.
        short_cache = r"C:\hf_cache\cvlface"
        os.makedirs(short_cache, exist_ok=True)
        return short_cache

    @staticmethod
    def _resolve_legacy_support_dir() -> str | None:
        """Locate optional local CVLFace support files for wrapper compatibility."""
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        candidate = os.path.join(
            project_root, "models", "cvlface_adaface_vit_base_kprpe_webface12m"
        )
        if (
            os.path.isdir(candidate)
            and os.path.isdir(os.path.join(candidate, "models"))
            and os.path.isdir(os.path.join(candidate, "pretrained_model"))
        ):
            return candidate
        return None

    @staticmethod
    @contextmanager
    def _legacy_wrapper_context(support_dir: str | None):
        """Temporarily set cwd/sys.path so CVLFace wrapper legacy imports resolve.
        Also temporarily strips workspace directory paths from sys.path to prevent namespace conflict with local 'models' folder.
        """
        import sys
        old_path = sys.path.copy()

        # Strip local folders from sys.path to bypass local 'models' import collision
        cwd_abs = os.path.abspath(os.getcwd())
        sys.path = [p for p in sys.path if p not in ("", ".", cwd_abs)]

        if support_dir:
            support_dir = os.path.abspath(support_dir)
            if support_dir not in sys.path:
                sys.path.insert(0, support_dir)

        prev_cwd = os.getcwd()
        try:
            if support_dir:
                os.chdir(support_dir)
            yield
        finally:
            os.chdir(prev_cwd)
            sys.path = old_path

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
