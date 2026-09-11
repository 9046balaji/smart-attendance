"""
Face Processor - Face Alignment, Augmentation, and Embedding
=============================================================
Handles face-specific processing operations including alignment,
augmentation for robustness, and embedding extraction.
"""

import os
import sys

import numpy as np
from app.core.lazy import lazy_import

# Deferred: +39 MB / 0.32s per worker at import time, and this module is
# reachable from app.main via the agent tool registry.
cv2 = lazy_import("cv2")

# Add workspace src and src/vision to path to import SCRFD detector
_cur_dir = os.path.dirname(os.path.abspath(__file__))
_workspace_root = os.path.abspath(os.path.join(_cur_dir, "../../../../.."))
sys.path.append(os.path.join(_workspace_root, "src"))
sys.path.append(os.path.join(_workspace_root, "src", "vision"))

# Absolute model paths, resolved from the repository root rather than the
# process working directory.
MODELS_DIR = os.path.join(_workspace_root, "models")
DEFAULT_DETECTOR_MODEL = os.path.join(MODELS_DIR, "det_500m.onnx")
# w600k_r50 is the recognizer used by the enrollment pipeline and the edge node;
# keeping this consistent means embeddings are mutually comparable.
DEFAULT_EMBEDDING_MODEL = os.path.join(MODELS_DIR, "w600k_r50.onnx")

try:
    from detector import SCRFDDetector

    SCRFD_AVAILABLE = True
except ImportError:
    SCRFD_AVAILABLE = False
    print("WARNING: SCRFD detector not available, falling back to Haar cascades")


class FaceAligner:
    """
    Face alignment to canonical pose using facial landmarks.
    Aligns faces to 112x112 standard size for embedding extraction.
    Uses SCRFD detector for production-grade face detection.
    """

    # Canonical 5-point landmark positions for 112x112
    CANONICAL_LANDMARKS = np.array(
        [
            [38.2946, 51.6963],  # Left eye
            [73.5318, 51.5014],  # Right eye
            [56.0252, 71.7366],  # Nose tip
            [41.5493, 92.3655],  # Left mouth corner
            [70.7299, 92.2041],  # Right mouth corner
        ],
        dtype=np.float32,
    )

    def __init__(self, output_size: int = 112, model_path: str | None = None):
        """
        Initialize face aligner.

        Args:
            output_size: Output image size (default 112x112)
            model_path: Path to SCRFD model (optional)
        """
        self.output_size = output_size
        self.scrfd_detector = None

        # Try to initialize SCRFD detector
        if SCRFD_AVAILABLE and model_path and os.path.exists(model_path):
            try:
                session_options = {
                    "providers": ["CPUExecutionProvider"],
                    "inter_op_num_threads": 1,
                    "intra_op_num_threads": 1,
                }
                self.scrfd_detector = SCRFDDetector(model_path, session_options)
                print(f"Initialized SCRFD detector: {model_path}")
            except Exception as e:
                print(f"Failed to initialize SCRFD detector: {e}")
                self.scrfd_detector = None

        # Fallback to Haar cascades if SCRFD not available
        if self.scrfd_detector is None:
            print("Using Haar cascade fallback (not recommended for production)")
            self.face_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            )
            self.eye_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_eye.xml"
            )

    def _align_with_scrfd(self, image: np.ndarray) -> np.ndarray | None:
        """Align face using SCRFD detector and 5-point landmarks."""
        # Convert RGB to BGR for SCRFD
        bgr_image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)

        # Detect faces
        faces = self.scrfd_detector.detect(
            bgr_image, conf_threshold=0.5, nms_threshold=0.4
        )

        if len(faces) == 0:
            return None

        # Use the face with highest confidence
        face = max(faces, key=lambda f: f.score)

        # Extract 5-point landmarks
        landmarks = face.kps  # Shape: (5, 2)

        # Calculate similarity transform from detected landmarks to canonical landmarks
        try:
            from skimage import transform as trans
        except ImportError:
            # Fallback to manual affine transform if scikit-image not available
            print("WARNING: scikit-image not available, using manual affine transform")
            return self._manual_affine_transform(image, landmarks)

        tform = trans.SimilarityTransform()
        tform.estimate(landmarks, self.CANONICAL_LANDMARKS)

        # Apply transformation
        aligned = cv2.warpAffine(
            image,
            tform.params[0:2, :],
            (self.output_size, self.output_size),
            flags=cv2.INTER_LINEAR,
        )

        return aligned

    def _manual_affine_transform(
        self, image: np.ndarray, landmarks: np.ndarray
    ) -> np.ndarray:
        """Manual affine transformation fallback when scikit-image is not available."""
        # Use the first 3 points (left eye, right eye, nose) for affine transform
        src_points = landmarks[:3].astype(np.float32)
        dst_points = self.CANONICAL_LANDMARKS[:3].astype(np.float32)

        # Calculate affine transformation matrix
        M = cv2.getAffineTransform(src_points, dst_points)

        # Apply transformation
        aligned = cv2.warpAffine(
            image, M, (self.output_size, self.output_size), flags=cv2.INTER_LINEAR
        )

        return aligned

    def _align_with_haar(self, image: np.ndarray) -> np.ndarray | None:
        """Fallback alignment using Haar cascades (less accurate)."""
        h, w = image.shape[:2]
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)

        # Detect face
        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=1.05, minNeighbors=6, minSize=(80, 80)
        )

        if len(faces) == 0:
            return None

        # Use largest face
        x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
        face_roi = gray[y : y + fh, x : x + fw]

        # Detect eyes for alignment
        eyes = self.eye_cascade.detectMultiScale(
            face_roi, scaleFactor=1.1, minNeighbors=5, minSize=(20, 20)
        )

        if len(eyes) >= 2:
            # Sort eyes by x position (left to right)
            eyes_sorted = sorted(eyes[:2], key=lambda e: e[0])
            le = eyes_sorted[0]
            re = eyes_sorted[1]

            # Eye centers (relative to full image)
            le_cx = x + le[0] + le[2] / 2
            le_cy = y + le[1] + le[3] / 2
            re_cx = x + re[0] + re[2] / 2
            re_cy = y + re[1] + re[3] / 2

            # Calculate rotation angle
            angle = np.degrees(np.arctan2(re_cy - le_cy, re_cx - le_cx))

            # Calculate scale
            eye_distance = np.sqrt((re_cx - le_cx) ** 2 + (re_cy - le_cy) ** 2)
            desired_eye_distance = (
                self.CANONICAL_LANDMARKS[1][0] - self.CANONICAL_LANDMARKS[0][0]
            )
            scale = desired_eye_distance / eye_distance

            # Rotation center (between eyes)
            center = ((le_cx + re_cx) / 2, (le_cy + re_cy) / 2)

            # Get rotation matrix
            M = cv2.getRotationMatrix2D(center, angle, scale)

            # Adjust translation to center the face
            target_eye_center_y = (
                self.CANONICAL_LANDMARKS[0][1] + self.CANONICAL_LANDMARKS[1][1]
            ) / 2
            target_eye_center_x = (
                self.CANONICAL_LANDMARKS[0][0] + self.CANONICAL_LANDMARKS[1][0]
            ) / 2

            M[0, 2] += target_eye_center_x - center[0]
            M[1, 2] += target_eye_center_y - center[1]

            # Apply transformation
            aligned = cv2.warpAffine(
                image, M, (self.output_size, self.output_size), flags=cv2.INTER_LINEAR
            )

            return aligned
        else:
            # Fallback: simple center crop and resize
            cx, cy = x + fw / 2, y + fh / 2
            crop_size = max(fw, fh) * 1.2
            x1 = max(0, int(cx - crop_size / 2))
            y1 = max(0, int(cy - crop_size / 2))
            x2 = min(w, int(cx + crop_size / 2))
            y2 = min(h, int(cy + crop_size / 2))

            face_crop = image[y1:y2, x1:x2]
            aligned = cv2.resize(face_crop, (self.output_size, self.output_size))

            return aligned

    def align(self, image: np.ndarray) -> np.ndarray | None:
        """
        Align a face image to canonical pose.

        Args:
            image: Input image as numpy array (RGB)

        Returns:
            Aligned face as numpy array, or None if alignment fails
        """
        if self.scrfd_detector is not None:
            return self._align_with_scrfd(image)
        else:
            return self._align_with_haar(image)


class FaceAugmentor:
    """
    Generate augmented variants of face images for robust recognition.
    Creates variations in lighting, contrast, and blur to handle
    diverse capture conditions.
    """

    def __init__(self):
        """Initialize face augmentor."""
        pass

    def augment_brightness(
        self, image: np.ndarray, deltas: list[int] | None = None
    ) -> list[np.ndarray]:
        """
        Generate brightness variations.

        Args:
            image: Input image (RGB)
            deltas: Brightness adjustment values

        Returns:
            List of brightness-adjusted images
        """
        if deltas is None:
            deltas = [-30, -15, 15, 30]
        variants = []
        for delta in deltas:
            adjusted = np.clip(image.astype(np.float32) + delta, 0, 255).astype(
                np.uint8
            )
            variants.append(adjusted)
        return variants

    def augment_contrast(
        self, image: np.ndarray, factors: list[float] | None = None
    ) -> list[np.ndarray]:
        """
        Generate contrast variations.

        Args:
            image: Input image (RGB)
            factors: Contrast adjustment factors

        Returns:
            List of contrast-adjusted images
        """
        if factors is None:
            factors = [0.8, 1.2]
        variants = []
        for factor in factors:
            adjusted = np.clip(
                (image.astype(np.float32) - 127.5) * factor + 127.5, 0, 255
            ).astype(np.uint8)
            variants.append(adjusted)
        return variants

    def augment_blur(
        self, image: np.ndarray, sigmas: list[float] | None = None
    ) -> list[np.ndarray]:
        """
        Generate blur variations (simulating motion blur).

        Args:
            image: Input image (RGB)
            sigmas: Gaussian blur sigma values

        Returns:
            List of blurred images
        """
        from scipy.ndimage import gaussian_filter

        if sigmas is None:
            sigmas = [0.5, 1.0]
        variants = []
        for sigma in sigmas:
            blurred = gaussian_filter(image.astype(np.float32), sigma=(sigma, sigma, 0))
            variants.append(blurred.astype(np.uint8))
        return variants

    def augment_noise(
        self, image: np.ndarray, num_variants: int = 2, noise_std: float = 10.0
    ) -> list[np.ndarray]:
        """
        Generate noise variations.

        Args:
            image: Input image (RGB)
            num_variants: Number of noisy variants to generate
            noise_std: Standard deviation of Gaussian noise

        Returns:
            List of noisy images
        """
        variants = []
        for _ in range(num_variants):
            noise = np.random.normal(0, noise_std, image.shape)
            noisy = np.clip(image.astype(np.float32) + noise, 0, 255).astype(np.uint8)
            variants.append(noisy)
        return variants

    def generate_all_variants(
        self,
        image: np.ndarray,
        max_variants: int = 10,
        include_types: list[str] | None = None,
    ) -> list[tuple[str, np.ndarray]]:
        """
        Generate all augmentation variants.

        Args:
            image: Input image (RGB)
            max_variants: Maximum number of variants to generate
            include_types: Types to include (brightness, contrast, blur, noise)

        Returns:
            List of (variant_name, image) tuples
        """
        if include_types is None:
            include_types = ["brightness", "contrast", "blur", "noise"]

        variants = []

        # Brightness
        if "brightness" in include_types and len(variants) < max_variants:
            bright_variants = self.augment_brightness(image)
            for i, var in enumerate(bright_variants):
                if len(variants) >= max_variants:
                    break
                variants.append((f"bright_{i}", var))

        # Contrast
        if "contrast" in include_types and len(variants) < max_variants:
            contrast_variants = self.augment_contrast(image)
            for i, var in enumerate(contrast_variants):
                if len(variants) >= max_variants:
                    break
                variants.append((f"contrast_{i}", var))

        # Blur
        if "blur" in include_types and len(variants) < max_variants:
            blur_variants = self.augment_blur(image)
            for i, var in enumerate(blur_variants):
                if len(variants) >= max_variants:
                    break
                variants.append((f"blur_{i}", var))

        # Noise
        if "noise" in include_types and len(variants) < max_variants:
            remaining = max_variants - len(variants)
            noise_variants = self.augment_noise(image, num_variants=min(remaining, 2))
            for i, var in enumerate(noise_variants):
                if len(variants) >= max_variants:
                    break
                variants.append((f"noise_{i}", var))

        return variants


class EmbeddingExtractor:
    """
    Extract face embeddings using ONNX models.
    Supports MobileFaceNet and other face recognition models.
    """

    def __init__(self, model_path: str, embedding_dim: int = 512):
        """
        Initialize embedding extractor.

        Args:
            model_path: Path to ONNX model file
            embedding_dim: Expected embedding dimension
        """
        self.model_path = model_path
        self.embedding_dim = embedding_dim
        self.session = None

        # Deliberately does NOT load here. Construction used to build the ONNX
        # session eagerly whenever the file happened to exist, so merely creating
        # a FaceProcessor cost a few hundred MB that was never released. The
        # session is now built on first extract() and freed with the instance.
        #
        # The old code also swallowed a missing file: `if os.path.exists(...)`
        # left self.session as None and the failure only surfaced later as an
        # opaque "Model not loaded" from extract(). Missing files now raise at
        # the point of use, naming the path.

    def _load_model(self):
        """Build the ONNX session. Idempotent; called on first use."""
        if self.session is not None:
            return
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(
                f"Embedding model not found: {self.model_path}. "
                "Set model_path explicitly or place the model in the models/ directory."
            )
        try:
            import onnxruntime as ort

            self.session = ort.InferenceSession(self.model_path)
            self.input_name = self.session.get_inputs()[0].name
            self.output_name = self.session.get_outputs()[0].name
        except Exception as e:
            raise RuntimeError(f"Failed to load ONNX model {self.model_path}: {e}") from e

    def close(self) -> None:
        """Release the ONNX session and its arena."""
        self.session = None

    def preprocess(self, image: np.ndarray) -> np.ndarray:
        """
        Preprocess image for model input.

        Args:
            image: Input image (RGB, 112x112)

        Returns:
            Preprocessed image ready for inference
        """
        # Normalize to [-1, 1]
        img = image.astype(np.float32)
        img = (img - 127.5) / 128.0

        # Transpose from HWC to CHW
        img = np.transpose(img, (2, 0, 1))

        # Add batch dimension: (1, C, H, W)
        img = np.expand_dims(img, 0)

        return img

    def extract(self, image: np.ndarray, normalize: bool = True) -> np.ndarray:
        """
        Extract embedding from aligned face image.

        Args:
            image: Aligned face image (RGB, 112x112)
            normalize: L2 normalize the embedding

        Returns:
            Embedding vector (512-dim)
        """
        self._load_model()

        # Preprocess
        input_data = self.preprocess(image)

        # Run inference
        embedding = self.session.run([self.output_name], {self.input_name: input_data})[
            0
        ]

        # Flatten
        embedding = embedding.flatten()

        # Normalize
        if normalize:
            norm = np.linalg.norm(embedding)
            if norm > 0:
                embedding = embedding / norm

        return embedding

    def extract_batch(
        self, images: list[np.ndarray], normalize: bool = True
    ) -> np.ndarray:
        """
        Extract embeddings from multiple images.

        Args:
            images: List of aligned face images
            normalize: L2 normalize embeddings

        Returns:
            Array of embeddings (N x 512)
        """
        embeddings = []
        for img in images:
            emb = self.extract(img, normalize=normalize)
            embeddings.append(emb)
        return np.array(embeddings)


class FaceProcessor:
    """
    Complete face processing pipeline combining alignment,
    augmentation, and embedding extraction.
    """

    def __init__(
        self,
        model_path: str | None = None,
        detector_path: str | None = None,
        output_size: int = 112,
        embedding_dim: int = 512,
    ):
        # The defaults used to be the literals "models/adaface_ir_18.onnx" and
        # "models/det_500m.onnx". Two problems with that:
        #
        # 1. adaface_ir_18.onnx does not exist. The file shipped in models/ is
        #    adaface_ir_18.pt — a PyTorch checkpoint — and this image has no
        #    torch. Nothing caught it because EmbeddingExtractor silently
        #    tolerated a missing file.
        # 2. Both were relative paths, so they resolved against the process
        #    working directory rather than the repository.
        #
        # Now resolved absolutely against MODELS_DIR, and defaulted to the
        # recognizer the rest of the system actually uses (w600k_r50.onnx via
        # app.services.enrollment), so embeddings from this path are comparable
        # with the ones already in the FAISS index.
        model_path = str(model_path or DEFAULT_EMBEDDING_MODEL)
        detector_path = str(detector_path or DEFAULT_DETECTOR_MODEL)
        """
        Initialize face processor.

        Args:
            model_path: Path to embedding model
            detector_path: Path to SCRFD detector model
            output_size: Aligned face size
            embedding_dim: Embedding dimension
        """
        self.aligner = FaceAligner(output_size=output_size, model_path=detector_path)
        self.augmentor = FaceAugmentor()
        self.extractor = EmbeddingExtractor(
            model_path=model_path, embedding_dim=embedding_dim
        )

    def process_face(
        self,
        image: np.ndarray,
        generate_variants: bool = False,
        max_variants: int = 5,
    ) -> dict:
        """
        Process a face through the complete pipeline.

        Args:
            image: Input image (RGB)
            generate_variants: Generate augmented variants
            max_variants: Maximum number of variants

        Returns:
            Dict with aligned_face, embedding, and optional variants
        """
        # Align face
        aligned = self.aligner.align(image)
        if aligned is None:
            return {"success": False, "error": "Face alignment failed"}

        # Extract embedding
        embedding = self.extractor.extract(aligned, normalize=True)

        result = {
            "success": True,
            "aligned_face": aligned,
            "embedding": embedding,
            "variants": [],
        }

        # Generate variants if requested
        if generate_variants:
            variants = self.augmentor.generate_all_variants(
                aligned, max_variants=max_variants
            )

            variant_embeddings = []
            for name, var_img in variants:
                var_emb = self.extractor.extract(var_img, normalize=True)
                variant_embeddings.append(
                    {
                        "name": name,
                        "image": var_img,
                        "embedding": var_emb,
                    }
                )

            result["variants"] = variant_embeddings

        return result

    def detect_faces(self, image: np.ndarray) -> list[dict]:
        """
        Detect faces in a BGR image.

        Args:
            image: Input image (BGR)

        Returns:
            List of dicts representing detected faces, sorted by score/size descending.
            Each dict contains 'bbox' (numpy array of [x1, y1, x2, y2]) and other metadata.
        """
        if getattr(self.aligner, "scrfd_detector", None) is not None:
            # scrfd_detector.detect expects BGR
            detected = self.aligner.scrfd_detector.detect(
                image, conf_threshold=0.5, nms_threshold=0.4
            )
            faces = []
            for f in detected:
                faces.append(
                    {
                        "bbox": f.bbox,
                        "kps": f.kps,
                        "score": f.score,
                        "detector_type": "scrfd",
                    }
                )
            return faces
        else:
            # Fallback to Haar cascade
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            detected = self.aligner.face_cascade.detectMultiScale(
                gray, scaleFactor=1.05, minNeighbors=6, minSize=(80, 80)
            )
            faces = []
            for x, y, w, h in detected:
                faces.append(
                    {
                        "bbox": np.array([x, y, x + w, y + h], dtype=np.float32),
                        "haar_box": (x, y, w, h),
                        "score": float(w * h),
                        "detector_type": "haar",
                    }
                )
            faces = sorted(faces, key=lambda x: x["score"], reverse=True)
            return faces

    def align_face(self, image: np.ndarray, face: dict) -> np.ndarray | None:
        """
        Align a detected face from a BGR image.

        Args:
            image: Input BGR image
            face: Face dictionary containing bbox and keypoints

        Returns:
            Aligned RGB face image (112x112), or None if alignment fails
        """
        detector_type = face.get("detector_type", "haar")
        if detector_type == "scrfd":
            landmarks = face["kps"]
            rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            try:
                from skimage import transform as trans

                tform = trans.SimilarityTransform()
                tform.estimate(landmarks, self.aligner.CANONICAL_LANDMARKS)
                aligned = cv2.warpAffine(
                    rgb_image,
                    tform.params[0:2, :],
                    (self.aligner.output_size, self.aligner.output_size),
                    flags=cv2.INTER_LINEAR,
                )
            except ImportError:
                src_points = landmarks[:3].astype(np.float32)
                dst_points = self.aligner.CANONICAL_LANDMARKS[:3].astype(np.float32)
                M = cv2.getAffineTransform(src_points, dst_points)
                aligned = cv2.warpAffine(
                    rgb_image,
                    M,
                    (self.aligner.output_size, self.aligner.output_size),
                    flags=cv2.INTER_LINEAR,
                )
            return aligned
        else:
            # Haar alignment
            rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            x, y, fw, fh = face["haar_box"]
            h, w = rgb_image.shape[:2]
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            face_roi = gray[y : y + fh, x : x + fw]

            eyes = self.aligner.eye_cascade.detectMultiScale(
                face_roi, scaleFactor=1.1, minNeighbors=5, minSize=(20, 20)
            )

            if len(eyes) >= 2:
                eyes_sorted = sorted(eyes[:2], key=lambda e: e[0])
                le = eyes_sorted[0]
                re = eyes_sorted[1]

                le_cx = x + le[0] + le[2] / 2
                le_cy = y + le[1] + le[3] / 2
                re_cx = x + re[0] + re[2] / 2
                re_cy = y + re[1] + re[3] / 2

                angle = np.degrees(np.arctan2(re_cy - le_cy, re_cx - le_cx))
                eye_distance = np.sqrt((re_cx - le_cx) ** 2 + (re_cy - le_cy) ** 2)
                desired_eye_distance = (
                    self.aligner.CANONICAL_LANDMARKS[1][0]
                    - self.aligner.CANONICAL_LANDMARKS[0][0]
                )
                scale = desired_eye_distance / eye_distance

                center = ((le_cx + re_cx) / 2, (le_cy + re_cy) / 2)
                M = cv2.getRotationMatrix2D(center, angle, scale)

                target_eye_center_y = (
                    self.aligner.CANONICAL_LANDMARKS[0][1]
                    + self.aligner.CANONICAL_LANDMARKS[1][1]
                ) / 2
                target_eye_center_x = (
                    self.aligner.CANONICAL_LANDMARKS[0][0]
                    + self.aligner.CANONICAL_LANDMARKS[1][0]
                ) / 2

                M[0, 2] += target_eye_center_x - center[0]
                M[1, 2] += target_eye_center_y - center[1]

                aligned = cv2.warpAffine(
                    rgb_image,
                    M,
                    (self.aligner.output_size, self.aligner.output_size),
                    flags=cv2.INTER_LINEAR,
                )
                return aligned
            else:
                cx, cy = x + fw / 2, y + fh / 2
                crop_size = max(fw, fh) * 1.2
                x1 = max(0, int(cx - crop_size / 2))
                y1 = max(0, int(cy - crop_size / 2))
                x2 = min(w, int(cx + crop_size / 2))
                y2 = min(h, int(cy + crop_size / 2))

                face_crop = rgb_image[y1:y2, x1:x2]
                aligned = cv2.resize(
                    face_crop, (self.aligner.output_size, self.aligner.output_size)
                )
                return aligned

    def extract_embedding(self, aligned_image: np.ndarray) -> np.ndarray | None:
        """
        Extract face embedding from an aligned face image (RGB).

        Args:
            aligned_image: Aligned face image (RGB, 112x112)

        Returns:
            Embedding vector (512-dim) or None if extraction fails
        """
        try:
            return self.extractor.extract(aligned_image, normalize=True)
        except Exception as e:
            print(f"Failed to extract embedding: {e}")
            return None
