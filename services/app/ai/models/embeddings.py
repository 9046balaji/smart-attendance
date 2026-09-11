import os
import logging
from pathlib import Path

import numpy as np
from PIL import Image

from app.core.model_registry import registry

logger = logging.getLogger(__name__)

# Absolute, resolved by walking up from this file. The default used to be the
# relative string "models/w600k_mbf.onnx", which resolved against the process
# working directory -- so whether the model was found depended on where uvicorn
# happened to be started from.
#
# A fixed parent index does not work here: on the host this file is
# services/app/ai/models/embeddings.py, but the image copies services/app to
# /app/app, dropping a level. Searching upward for the directory is correct in
# both layouts.
def _find_models_dir() -> Path:
    override = os.environ.get("MODELS_DIR")
    if override:
        return Path(override)
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "models"
        # Must actually contain ONNX weights. Checking only for a directory
        # named "models" is not enough -- this package is app/ai/models, and
        # app/models is the SQLAlchemy ORM package; the upward walk hits both
        # before reaching the real weights directory.
        if candidate.is_dir() and any(candidate.glob("*.onnx")):
            return candidate
    return Path("models")


_MODELS_DIR = _find_models_dir()
DEFAULT_MODEL_PATH = str(_MODELS_DIR / "w600k_mbf.onnx")

#: Idle lifetime for embedding sessions, in seconds. Shorter than the enrollment
#: pair's: this one is driven by ad-hoc agent tool calls rather than a batch, so
#: it is far more likely to load once and then sit idle.
_EMBEDDING_IDLE_TTL = 300.0


def get_client(model_path: str | None = None) -> "MobileFaceNetClient":
    """Return a registry-managed client for `model_path`.

    Sessions obtained this way are released once they have gone unused for
    _EMBEDDING_IDLE_TTL seconds, instead of being pinned for the life of the
    worker. Keyed by path so two different models do not evict each other.
    """
    path = model_path or DEFAULT_MODEL_PATH
    key = f"embeddings:{path}"

    def _load() -> "MobileFaceNetClient":
        client = MobileFaceNetClient(path)
        client.setup()
        return client

    registry.register(key, _load, idle_ttl=_EMBEDDING_IDLE_TTL)
    return registry.get(key)


class MobileFaceNetClient:
    """MobileFaceNet embedding extraction client."""
    def __init__(self, model_path: str | None = None):
        self.model_path = model_path or DEFAULT_MODEL_PATH
        self.session = None
        self.input_name = None
        self.output_name = None

    def setup(self):
        """Build the ONNX session. Idempotent.

        Raises rather than no-op'ing on a missing file: the old `if
        os.path.exists(...)` guard left self.session as None and the failure
        surfaced much later, at extract(), as a confusing ValueError.
        """
        if self.session is not None:
            return
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(
                f"MobileFaceNet model not found: {self.model_path}"
            )
        import onnxruntime as ort

        self.session = ort.InferenceSession(self.model_path)
        self.input_name = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name

    def close(self) -> None:
        """Drop the ONNX session so its arena can be reclaimed."""
        self.session = None
        self.input_name = None
        self.output_name = None

    def extract(self, aligned_face_path: str, normalize: bool = True) -> np.ndarray:
        self.setup()
        if self.session is None:
            raise ValueError(f"MobileFaceNet model file not found at {self.model_path}")

        img = Image.open(aligned_face_path).convert("RGB")
        img_array = np.array(img, dtype=np.float32)

        # Preprocessing: normalize to [-1, 1]
        img_array = (img_array - 127.5) / 127.5

        # Add batch dimension
        img_array = np.expand_dims(img_array, 0)

        # Run inference
        embedding = self.session.run(
            [self.output_name], {self.input_name: img_array}
        )[0]

        # Flatten and normalize
        embedding = embedding.flatten()

        if normalize:
            norm = np.linalg.norm(embedding)
            if norm > 0:
                embedding = embedding / norm

        return embedding
