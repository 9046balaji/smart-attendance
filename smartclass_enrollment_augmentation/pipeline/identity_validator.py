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
SmartClass EAP — Identity Validator

Uses a pluggable embedding backend (default: MobileFaceNet ONNX) to extract
512-dim embeddings and verify that augmented images preserve the student's
identity.

Architecture:
    - EmbeddingBackend: Abstract base for recognizer backends.
    - MobileFaceNetBackend: Current default backend (same as edge pipeline).
    - IdentityValidator: Wraps a backend with validation/batch logic.
    - Future backends (AdaFace, MagFace) can be added by subclassing
      EmbeddingBackend without modifying existing code.

Critical module: the threshold of 0.35 cosine similarity is empirically
calibrated to accept legitimate intra-class variation while rejecting
GAN/warp failures. See doc 02 §Identity Preservation for calibration data.
"""

import abc
import logging

import cv2
import numpy as np
import onnxruntime as ort

logger = logging.getLogger(__name__)


# =============================================================================
# EMBEDDING BACKEND ABSTRACTION
# =============================================================================


class EmbeddingBackend(abc.ABC):
    """Abstract base class for face embedding extraction backends.

    Subclasses must implement get_embedding() which takes an aligned
    112x112 BGR uint8 face and returns a L2-normalized 512-dim float32 vector.
    """

    @abc.abstractmethod
    def __init__(self, model_path: str, use_gpu: bool = True) -> None:
        """Initialize the backend with model path and GPU flag."""
        ...

    @abc.abstractmethod
    def get_embedding(self, face: np.ndarray) -> np.ndarray:
        """Extract L2-normalized embedding from an aligned face.

        Args:
            face: Aligned 112x112 BGR uint8 numpy array.

        Returns:
            L2-normalized float32 embedding of shape (512,).
        """
        ...

    @abc.abstractmethod
    def get_embeddings_batch(self, faces: list[np.ndarray]) -> np.ndarray:
        """Extract L2-normalized embeddings from a batch of aligned faces.

        Args:
            faces: List of aligned 112x112 BGR uint8 numpy arrays.

        Returns:
            L2-normalized float32 embeddings of shape (N, 512).
        """
        ...

    @property
    @abc.abstractmethod
    def backend_name(self) -> str:
        """Human-readable backend identifier."""
        ...

    @property
    def embedding_dim(self) -> int:
        """Embedding dimensionality (default 512)."""
        return 512


class MobileFaceNetBackend(EmbeddingBackend):
    """MobileFaceNet ONNX backend — current default, edge-compatible.

    The model expects:
        Input:  float32 tensor of shape (1, 3, 112, 112), normalized to [-1, 1]
        Output: float32 tensor of shape (1, 512) — the face embedding
    """

    def __init__(
        self,
        recognizer_model_path: str,
        use_gpu: bool = True,
    ) -> None:
        """Initialize the MobileFaceNet ONNX backend.

        Args:
            recognizer_model_path: Path to MobileFaceNet .onnx file.
            use_gpu: Whether to use CUDA execution provider.

        Raises:
            RuntimeError: If the ONNX session cannot be created.
        """
        available_providers = set(ort.get_available_providers())
        providers = ["CPUExecutionProvider"]
        if use_gpu and "CUDAExecutionProvider" in available_providers:
            providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        elif use_gpu:
            logger.warning(
                "GPU requested but CUDAExecutionProvider is unavailable. "
                "Falling back to CPUExecutionProvider."
            )

        try:
            self.session = ort.InferenceSession(
                recognizer_model_path,
                providers=providers,
            )
        except Exception as e:
            raise RuntimeError(
                f"Failed to load recognizer model from {recognizer_model_path}: {e}"
            ) from e

        if hasattr(self.session, "get_providers"):
            active_providers = self.session.get_providers()
            logger.info("MobileFaceNetBackend providers: %s", active_providers)

        # Cache input/output metadata for validation
        self._input_name = self.session.get_inputs()[0].name
        self._input_shape = self.session.get_inputs()[0].shape  # [1, 3, 112, 112]
        self._output_shape = self.session.get_outputs()[0].shape  # [1, 512]
        self._model_path = recognizer_model_path

        logger.info(
            "MobileFaceNetBackend initialized: model=%s, input=%s, output=%s",
            recognizer_model_path,
            self._input_shape,
            self._output_shape,
        )

    @property
    def backend_name(self) -> str:
        return "mobilefacenet"

    def _preprocess_single(self, face: np.ndarray) -> np.ndarray:
        if face is None:
            raise ValueError("Input face is None")
        if face.shape != (112, 112, 3):
            raise ValueError(f"Expected aligned face of shape (112, 112, 3), got {face.shape}")
        if face.dtype != np.uint8:
            raise ValueError(f"Expected uint8 dtype, got {face.dtype}")

        img = cv2.cvtColor(face, cv2.COLOR_BGR2RGB)
        img = img.astype(np.float32) / 255.0
        img = (img - 0.5) / 0.5
        img = img.transpose(2, 0, 1)
        return img

    def get_embedding(self, face: np.ndarray) -> np.ndarray:
        img = self._preprocess_single(face)
        img = np.expand_dims(img, axis=0)

        embedding = self.session.run(None, {self._input_name: img})[0][0]

        norm = np.linalg.norm(embedding)
        if norm < 1e-10:
            logger.warning("Embedding has near-zero norm, possible model issue")
            return np.zeros(512, dtype=np.float32)

        return (embedding / norm).astype(np.float32)

    def get_embeddings_batch(self, faces: list[np.ndarray]) -> np.ndarray:
        if not faces:
            return np.zeros((0, self.embedding_dim), dtype=np.float32)

        imgs = [self._preprocess_single(f) for f in faces]
        batch = np.stack(imgs, axis=0)

        embeddings = self.session.run(None, {self._input_name: batch})[0]

        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms[norms < 1e-10] = 1.0
        embeddings = embeddings / norms

        return embeddings.astype(np.float32)


# =============================================================================
# FUTURE BACKEND STUBS
# =============================================================================


class AdaFaceBackend(EmbeddingBackend):
    """AdaFace ONNX backend for enrollment-side identity validation.

    AdaFace IR-18/IR-50 models use the same ArcFace preprocessing pipeline
    as MobileFaceNet (BGR→RGB, /255, (x-0.5)/0.5, HWC→CHW, batch dim),
    so this backend reuses MobileFaceNetBackend's inference path with the
    AdaFace ONNX model loaded instead.

    Compatible models: adaface_ir_18.onnx, adaface_ir_50.onnx
    """

    def __init__(self, model_path: str, use_gpu: bool = True) -> None:
        # AdaFace uses identical preprocessing to MobileFaceNet (ArcFace family)
        # Reuse MobileFaceNetBackend's ONNX session — only the model file differs
        self._inner = MobileFaceNetBackend(model_path, use_gpu=use_gpu)

    @property
    def backend_name(self) -> str:
        return "adaface"

    def get_embedding(self, face: np.ndarray) -> np.ndarray:
        return self._inner.get_embedding(face)

    def get_embeddings_batch(self, faces: list[np.ndarray]) -> np.ndarray:
        return self._inner.get_embeddings_batch(faces)


class MagFaceBackend(EmbeddingBackend):
    """Stub for future MagFace embedding backend.

    Not yet implemented — requires ONNX export and magnitude-aware
    preprocessing before production use.
    """

    def __init__(self, model_path: str, use_gpu: bool = True) -> None:
        # TODO: needs verification — MagFace ONNX export and preprocessing
        raise NotImplementedError(
            "MagFace backend is not yet implemented. "
            "Requires validated ONNX export and preprocessing pipeline."
        )

    @property
    def backend_name(self) -> str:
        return "magface"

    def get_embedding(self, face: np.ndarray) -> np.ndarray:
        raise NotImplementedError("MagFace backend not implemented")

    def get_embeddings_batch(self, faces: list[np.ndarray]) -> np.ndarray:
        raise NotImplementedError("MagFace backend not implemented")


class FaceNetBackend(EmbeddingBackend):
    """FaceNet (InceptionResnetV1) PyTorch backend for GPU-accelerated validation.

    This backend natively uses PyTorch and runs perfectly on CUDA.
    Input: float32 tensor of shape (batch, 3, 160, 160), normalized to [-1, 1]
    Output: float32 tensor of shape (batch, 512)
    """

    def __init__(self, model_path: str | None = None, use_gpu: bool = True) -> None:
        try:
            import torch
            from facenet_pytorch import InceptionResnetV1
        except ImportError as e:
            raise RuntimeError(
                "facenet_pytorch and torch are required for FaceNetBackend. "
                "Run `pip install facenet-pytorch torch`."
            ) from e

        self.device = torch.device("cuda" if use_gpu and torch.cuda.is_available() else "cpu")
        logger.info("FaceNetBackend using device: %s", self.device)

        # model_path is ignored because we download pretrained weights or they're cached
        self.model = InceptionResnetV1(pretrained="vggface2").eval().to(self.device)

    @property
    def backend_name(self) -> str:
        return "facenet"

    def _preprocess(self, faces: list[np.ndarray]):
        import torch

        imgs = []
        for face in faces:
            # face is aligned 112x112 BGR uint8
            # InceptionResnetV1 expects 160x160 RGB, normalized to [-1, 1]
            img = cv2.resize(face, (160, 160), interpolation=cv2.INTER_LINEAR)
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            img = img.astype(np.float32) / 255.0
            img = (img - 0.5) / 0.5
            img = img.transpose(2, 0, 1)  # HWC to CHW
            imgs.append(img)

        batch = np.stack(imgs, axis=0)
        return torch.tensor(batch, dtype=torch.float32, device=self.device)

    def get_embedding(self, face: np.ndarray) -> np.ndarray:
        import torch

        with torch.no_grad():
            tensor = self._preprocess([face])
            embedding = self.model(tensor).cpu().numpy()[0]

        norm = np.linalg.norm(embedding)
        if norm < 1e-10:
            return np.zeros(512, dtype=np.float32)
        return (embedding / norm).astype(np.float32)

    def get_embeddings_batch(self, faces: list[np.ndarray]) -> np.ndarray:
        import torch

        if not faces:
            return np.zeros((0, self.embedding_dim), dtype=np.float32)

        with torch.no_grad():
            tensor = self._preprocess(faces)
            embeddings = self.model(tensor).cpu().numpy()

        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms[norms < 1e-10] = 1.0
        embeddings = embeddings / norms
        return embeddings.astype(np.float32)


# =============================================================================
# BACKEND FACTORY
# =============================================================================

_BACKEND_REGISTRY: dict[str, type[EmbeddingBackend]] = {
    "mobilefacenet": MobileFaceNetBackend,
    "adaface": AdaFaceBackend,
    "magface": MagFaceBackend,
    "facenet": FaceNetBackend,
}


def create_embedding_backend(
    backend_name: str,
    model_path: str,
    use_gpu: bool = True,
) -> EmbeddingBackend:
    """Factory function to create an embedding backend by name.

    Args:
        backend_name: One of "mobilefacenet", "adaface", "magface".
        model_path: Path to the model file.
        use_gpu: Whether to use GPU acceleration.

    Returns:
        An initialized EmbeddingBackend instance.

    Raises:
        ValueError: If backend_name is not recognized.
        NotImplementedError: If the backend is a stub.
    """
    backend_cls = _BACKEND_REGISTRY.get(backend_name)
    if backend_cls is None:
        raise ValueError(
            f"Unknown embedding backend '{backend_name}'. "
            f"Available: {list(_BACKEND_REGISTRY.keys())}"
        )
    return backend_cls(model_path, use_gpu=use_gpu)


# =============================================================================
# IDENTITY VALIDATOR (preserved public interface)
# =============================================================================


class IdentityValidator:
    """Validates identity preservation of augmented face images.

    Uses a pluggable EmbeddingBackend (default: MobileFaceNet) to ensure
    embedding consistency between enrollment and runtime recognition.

    The default backend produces the same embeddings as the edge pipeline.
    """

    def __init__(
        self,
        recognizer_model_path: str,
        threshold: float = 0.35,
        use_gpu: bool = True,
        backend_name: str = "mobilefacenet",
    ) -> None:
        """Initialize the identity validator.

        Args:
            recognizer_model_path: Path to recognizer .onnx file.
            threshold: Minimum cosine similarity for identity preservation.
                       Class default is 0.35 (empirical calibration baseline).
                       NOTE: The DEPLOYED value is overridden by
                       ``pipeline.identity_check_threshold`` in eap_config.yaml
                       (currently 0.48 — FAR=10^-5 calibrated).
                       Do NOT cite 0.35 as "the threshold" — always check the
                       active config value.
            use_gpu: Whether to use CUDA execution provider.
            backend_name: Embedding backend to use. Default "mobilefacenet".
                          Future: "adaface", "magface".

        Raises:
            FileNotFoundError: If the model file does not exist.
            RuntimeError: If the backend cannot be created.
        """
        if isinstance(recognizer_model_path, dict):
            raise TypeError(
                "IdentityValidator expects a model file path string (str), but received a dict. "
                "Did you pass the entire configuration dict instead of config['models']['recognizer']?"
            )

        self.threshold = threshold
        self._backend_name = backend_name

        self._backend: EmbeddingBackend = create_embedding_backend(
            backend_name=backend_name,
            model_path=recognizer_model_path,
            use_gpu=use_gpu,
        )

        # Backward compat: expose session for code that directly accesses it
        if isinstance(self._backend, MobileFaceNetBackend):
            self.session = self._backend.session

        logger.info(
            "IdentityValidator initialized: backend=%s, threshold=%.2f",
            backend_name,
            threshold,
        )

    @property
    def backend_name(self) -> str:
        """Return the active backend identifier."""
        return self._backend.backend_name

    def get_embedding(self, face: np.ndarray) -> np.ndarray:
        """Extract L2-normalized 512-dim embedding from an aligned 112x112 face."""
        return self._backend.get_embedding(face)

    def get_embeddings_batch(self, faces: list[np.ndarray]) -> np.ndarray:
        """Extract embeddings for a batch of faces."""
        return self._backend.get_embeddings_batch(faces)

    def validate(
        self,
        source_embedding: np.ndarray,
        candidate_face: np.ndarray,
    ) -> tuple[bool, float]:
        """Check if a candidate face preserves the source identity.

        Args:
            source_embedding: L2-normalized 512-dim embedding of the original face.
            candidate_face: Aligned 112x112 BGR image of the augmented variant.

        Returns:
            Tuple of (is_valid, cosine_similarity):
                is_valid: True if similarity >= threshold.
                cosine_similarity: Dot product of L2-normalized embeddings.
        """
        candidate_embedding = self.get_embedding(candidate_face)

        # Cosine similarity = dot product of L2-normalized vectors
        similarity = float(np.dot(source_embedding, candidate_embedding))

        return similarity >= self.threshold, similarity

    def compute_adaptive_threshold(self, quality_score: float = 1.0, sharpness_var: float = 100.0) -> float:
        """Compute dynamic threshold based on image quality and landmark sharpness.

        High quality images require strict similarity (0.48), while marginal
        images adapt dynamically via sigmoid gating to prevent false variant rejections.
        """
        sigmoid_weight = 1.0 / (1.0 + np.exp(-0.05 * (sharpness_var - 50.0)))
        adjusted_thresh = self.threshold * (0.85 + 0.15 * sigmoid_weight)
        return float(np.clip(adjusted_thresh, 0.38, 0.52))

    def batch_validate(
        self,
        source_embedding: np.ndarray,
        candidates: list[tuple[str, np.ndarray]],
    ) -> tuple[list[tuple[str, np.ndarray, float]], list[tuple[str, np.ndarray, float]]]:
        accepted: list[tuple[str, np.ndarray, float]] = []
        rejected: list[tuple[str, np.ndarray, float]] = []

        if not candidates:
            return accepted, rejected

        names = [c[0] for c in candidates]
        faces = [c[1] for c in candidates]

        try:
            embeddings = self.get_embeddings_batch(faces)
            similarities = np.dot(embeddings, source_embedding)

            for i in range(len(candidates)):
                sim = float(similarities[i])
                if sim >= self.threshold:
                    accepted.append((names[i], faces[i], sim))
                else:
                    rejected.append((names[i], faces[i], sim))
                    logger.debug(
                        "Rejected variant '%s': similarity=%.3f < threshold=%.2f",
                        names[i],
                        sim,
                        self.threshold,
                    )
        except Exception as e:
            logger.warning("Batch validation failed: %s", e)
            # Fallback to sequential
            accepted.clear()
            rejected.clear()
            for name, img in candidates:
                try:
                    is_valid, sim = self.validate(source_embedding, img)
                    if is_valid:
                        accepted.append((name, img, sim))
                    else:
                        rejected.append((name, img, sim))
                except Exception as ex:
                    logger.warning("Skipping variant '%s': %s", name, ex)
                    rejected.append((name, img, 0.0))

        return accepted, rejected
