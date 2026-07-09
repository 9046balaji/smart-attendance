import os
import logging
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

class MobileFaceNetClient:
    """MobileFaceNet embedding extraction client."""
    def __init__(self, model_path: str = "models/w600k_mbf.onnx"):
        self.model_path = model_path
        self.session = None
        self.input_name = None
        self.output_name = None

    def setup(self):
        if self.session is None and os.path.exists(self.model_path):
            import onnxruntime as ort
            self.session = ort.InferenceSession(self.model_path)
            self.input_name = self.session.get_inputs()[0].name
            self.output_name = self.session.get_outputs()[0].name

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
