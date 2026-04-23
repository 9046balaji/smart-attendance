"""
SmartClass EAP — Identity Validator

Uses MobileFaceNet ONNX model (same as edge pipeline) to extract 512-dim
embeddings and verify that augmented images preserve the student's identity.

Critical module: the threshold of 0.35 cosine similarity is empirically
calibrated to accept legitimate intra-class variation while rejecting
GAN/warp failures. See doc 02 §Identity Preservation for calibration data.
"""

import logging
from typing import Optional

import cv2
import numpy as np
import onnxruntime as ort


logger = logging.getLogger(__name__)


class IdentityValidator:
    """Validates identity preservation of augmented face images.

    Uses the same MobileFaceNet ONNX model as the edge pipeline to ensure
    embedding consistency between enrollment and runtime recognition.

    The model expects:
        Input:  float32 tensor of shape (1, 3, 112, 112), normalized to [-1, 1]
        Output: float32 tensor of shape (1, 512) — the face embedding
    """

    def __init__(
        self,
        recognizer_model_path: str,
        threshold: float = 0.35,
        use_gpu: bool = False,
    ) -> None:
        """Initialize the identity validator with MobileFaceNet ONNX model.

        Args:
            recognizer_model_path: Path to MobileFaceNet .onnx file.
            threshold: Minimum cosine similarity for identity preservation.
                       Default 0.35 per empirical calibration.
            use_gpu: Whether to use CUDA execution provider.

        Raises:
            FileNotFoundError: If the model file does not exist.
            RuntimeError: If the ONNX session cannot be created.
        """
        self.threshold = threshold

        # Select providers with robust fallback.
        # In Colab and mixed CUDA setups this avoids hard failure when CUDA EP
        # exists but cannot initialize for the current runtime.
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
            logger.info("IdentityValidator providers: %s", active_providers)

        # Cache input/output metadata for validation
        self._input_name = self.session.get_inputs()[0].name
        self._input_shape = self.session.get_inputs()[0].shape  # [1, 3, 112, 112]
        self._output_shape = self.session.get_outputs()[0].shape  # [1, 512]

        logger.info(
            "IdentityValidator initialized: model=%s, threshold=%.2f, "
            "input=%s, output=%s",
            recognizer_model_path,
            threshold,
            self._input_shape,
            self._output_shape,
        )

    def get_embedding(self, face: np.ndarray) -> np.ndarray:
        """Extract L2-normalized 512-dim embedding from an aligned 112×112 face.

        Preprocessing pipeline (must match edge node exactly):
        1. BGR → RGB color conversion
        2. uint8 [0, 255] → float32 [0, 1] via /255
        3. Normalize to [-1, 1] via (x - 0.5) / 0.5
        4. HWC → CHW transpose
        5. Add batch dimension

        Args:
            face: Aligned 112×112 BGR uint8 numpy array.

        Returns:
            L2-normalized float32 embedding of shape (512,).

        Raises:
            ValueError: If input shape or dtype is invalid.
        """
        # Validate input shape and dtype
        if face is None:
            raise ValueError("Input face is None")

        if face.shape != (112, 112, 3):
            raise ValueError(
                f"Expected aligned face of shape (112, 112, 3), got {face.shape}"
            )

        if face.dtype != np.uint8:
            raise ValueError(
                f"Expected uint8 dtype, got {face.dtype}"
            )

        # Preprocess: BGR→RGB, normalize to [-1, 1], HWC→CHW, add batch dim
        img = cv2.cvtColor(face, cv2.COLOR_BGR2RGB)
        img = img.astype(np.float32) / 255.0
        img = (img - 0.5) / 0.5  # Normalize to [-1, 1]
        img = img.transpose(2, 0, 1)  # (3, 112, 112)
        img = np.expand_dims(img, axis=0)  # (1, 3, 112, 112)

        # Validate tensor shape matches model expectation
        expected = tuple(self._input_shape)
        actual = img.shape
        # Model may have dynamic batch dim (None or -1)
        if len(expected) == 4:
            for i in range(1, 4):
                if expected[i] is not None and expected[i] > 0 and expected[i] != actual[i]:
                    raise ValueError(
                        f"Input tensor shape mismatch at dim {i}: "
                        f"expected {expected}, got {actual}"
                    )

        # Run inference
        embedding = self.session.run(None, {self._input_name: img})[0][0]

        # L2-normalize for cosine similarity via dot product
        norm = np.linalg.norm(embedding)
        if norm < 1e-10:
            logger.warning("Embedding has near-zero norm, possible model issue")
            return np.zeros(512, dtype=np.float32)

        embedding = embedding / norm
        return embedding.astype(np.float32)

    def validate(
        self,
        source_embedding: np.ndarray,
        candidate_face: np.ndarray,
    ) -> tuple[bool, float]:
        """Check if a candidate face preserves the source identity.

        Args:
            source_embedding: L2-normalized 512-dim embedding of the original face.
            candidate_face: Aligned 112×112 BGR image of the augmented variant.

        Returns:
            Tuple of (is_valid, cosine_similarity):
                is_valid: True if similarity >= threshold.
                cosine_similarity: Dot product of L2-normalized embeddings.
        """
        candidate_embedding = self.get_embedding(candidate_face)

        # Cosine similarity = dot product of L2-normalized vectors
        similarity = float(np.dot(source_embedding, candidate_embedding))

        return similarity >= self.threshold, similarity

    def batch_validate(
        self,
        source_embedding: np.ndarray,
        candidates: list[tuple[str, np.ndarray]],
    ) -> tuple[list[tuple[str, np.ndarray, float]], list[tuple[str, np.ndarray, float]]]:
        """Validate a batch of candidate images against the source identity.

        Args:
            source_embedding: L2-normalized 512-dim source embedding.
            candidates: List of (variant_name, augmented_image) tuples.

        Returns:
            Tuple of (accepted, rejected):
                accepted: List of (name, image, similarity) for passing variants.
                rejected: List of (name, image, similarity) for failing variants.
        """
        accepted: list[tuple[str, np.ndarray, float]] = []
        rejected: list[tuple[str, np.ndarray, float]] = []

        for name, img in candidates:
            try:
                is_valid, sim = self.validate(source_embedding, img)
                if is_valid:
                    accepted.append((name, img, sim))
                else:
                    rejected.append((name, img, sim))
                    logger.debug(
                        "Rejected variant '%s': similarity=%.3f < threshold=%.2f",
                        name,
                        sim,
                        self.threshold,
                    )
            except ValueError as e:
                logger.warning("Skipping variant '%s': %s", name, e)
                rejected.append((name, img, 0.0))

        return accepted, rejected
