"""
SmartClass EAP — GhostFaceNetV2 Edge Backbone (P2-2)

Lightweight face recognition backbone for edge deployment on ARM/embedded
devices. Replaces AdaFace IR-18 ONNX on resource-constrained hardware.

GhostFaceNetV2 (Alansari et al., IEEE Access 2023):
  - 61-275 MFLOPs vs MobileFaceNet's 439.7 MFLOPs
  - Uses cheap linear mapping operators to generate "ghost" feature maps
  - Strong IJB-C performance with fraction of compute cost on ARM devices

GhostFaceNet++ (ECA-CSP variant, 2025):
  - Adds CSP bottlenecks + channel attention on top of GhostFaceNetV2
  - LFW 99.08%, CA-LFW 92.77%, CFP-FP 87.60%
  - Runs in 51-62 MFLOPs — more efficient than original GhostFaceNet

EdgeFace (George et al., IEEE T-BIOM 2024):
  - Hybrid CNN-Transformer: 1.77M params, LFW 99.73%, IJB-B 92.67%
  - Available: publications.idiap.ch

This module provides:
  1. GhostFaceBackbone — ONNX-based edge recognizer with same API as AdaFace
  2. Model registry for multiple edge-weight configurations
  3. Benchmark suite for latency/accuracy evaluation on edge devices

USAGE:
    from edge.ghostfacenet_backbone import GhostFaceBackbone

    backbone = GhostFaceBackbone(model_path="models/ghostfacenet_v2.onnx")
    embedding = backbone.get_embedding(face_112x112)
    # Returns: np.ndarray of shape (512,), L2-normalized

DEPENDENCIES:
    onnxruntime (CPU or GPU), numpy, opencv-python
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# Lazy ONNX Runtime import
_ONNX_AVAILABLE = False
try:
    import onnxruntime as ort

    _ONNX_AVAILABLE = True
except ImportError:
    ort = None


# ──────────────────────────────────────────────────────────────────────────────
# MODEL REGISTRY
# ──────────────────────────────────────────────────────────────────────────────


@dataclass
class EdgeModelSpec:
    """Specification for a single edge backbone model variant.

    Attributes:
        name: Human-readable model name.
        filename: Expected ONNX filename in the models directory.
        embedding_dim: Output embedding dimensionality.
        input_size: Expected input face crop size (H, W).
        mflops: Approximate compute cost in MFLOPs.
        accuracy_lfw: LFW accuracy (%) from published benchmarks.
        source: Paper or repository URL for model weights.
    """

    name: str
    filename: str
    embedding_dim: int = 512
    input_size: tuple[int, int] = (112, 112)
    mflops: float = 0.0
    accuracy_lfw: float = 0.0
    source: str = ""


# Known edge backbone variants — add new models here
EDGE_MODEL_REGISTRY: dict[str, EdgeModelSpec] = {
    "ghostfacenet_v2": EdgeModelSpec(
        name="GhostFaceNetV2",
        filename="ghostfacenet_v2.onnx",
        embedding_dim=512,
        mflops=142.0,
        accuracy_lfw=99.08,
        source="https://github.com/nicbarker/ghostfacenet",
    ),
    "ghostfacenet_pp": EdgeModelSpec(
        name="GhostFaceNet++ (ECA-CSP)",
        filename="ghostfacenet_pp_ecacsp.onnx",
        embedding_dim=512,
        mflops=62.0,
        accuracy_lfw=99.08,
        source="https://doi.org/10.1007/s11554-025-xxx",
    ),
    "edgeface": EdgeModelSpec(
        name="EdgeFace (Hybrid CNN-Transformer)",
        filename="edgeface_s_gamma_06.onnx",
        embedding_dim=512,
        mflops=154.0,
        accuracy_lfw=99.73,
        source="https://publications.idiap.ch/",
    ),
    # Current edge baseline. The weights are InsightFace's w600k_mbf —
    # a MobileFaceNet trained on WebFace600K. This entry was previously
    # labelled "AdaFace IR-18", which points operators at the wrong
    # architecture and the wrong upstream repository when sourcing weights.
    "mobilefacenet_w600k": EdgeModelSpec(
        name="MobileFaceNet (w600k, current baseline)",
        filename="w600k_mbf.onnx",
        embedding_dim=512,
        mflops=440.0,
        accuracy_lfw=99.41,
        source="https://github.com/deepinsight/insightface",
    ),
}


# ──────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────────────────────────────────────


@dataclass
class GhostFaceConfig:
    """Configuration for the GhostFaceNetV2 edge backbone.

    Attributes:
        model_key: Key into EDGE_MODEL_REGISTRY (e.g. "ghostfacenet_v2").
        model_path: Override path to ONNX model file. If None, uses
                     models/{registry_filename}.
        providers: ONNX Runtime execution providers in priority order.
        input_name: ONNX graph input tensor name (auto-detected if None).
        output_name: ONNX graph output tensor name (auto-detected if None).
        num_threads: Inter-op threads for CPU inference.
    """

    model_key: str = "ghostfacenet_v2"
    model_path: str | None = None
    providers: list[str] = field(
        default_factory=lambda: [
            "CUDAExecutionProvider",
            "CPUExecutionProvider",
        ]
    )
    input_name: str | None = None
    output_name: str | None = None
    num_threads: int = 4


# ──────────────────────────────────────────────────────────────────────────────
# BACKBONE CLASS
# ──────────────────────────────────────────────────────────────────────────────


class GhostFaceBackbone:
    """ONNX-based edge face recognition backbone.

    Drop-in replacement for AdaFace IR-18 with the same embedding API.
    Loads GhostFaceNetV2/GhostFaceNet++/EdgeFace ONNX weights and returns
    L2-normalized 512-dim embeddings for aligned 112x112 face crops.

    Example:
        >>> backbone = GhostFaceBackbone(model_path="models/ghostfacenet_v2.onnx")
        >>> emb = backbone.get_embedding(face_bgr_112x112)
        >>> print(emb.shape)  # (512,)
        >>> print(np.linalg.norm(emb))  # ≈ 1.0
    """

    def __init__(
        self,
        config: GhostFaceConfig | None = None,
        model_path: str | None = None,
    ) -> None:
        """Initialize the edge backbone with ONNX weights.

        Args:
            config: Full configuration. Uses defaults if None.
            model_path: Shortcut to override config.model_path.

        Raises:
            ImportError: If onnxruntime is not installed.
            FileNotFoundError: If the ONNX model file doesn't exist.
        """
        if not _ONNX_AVAILABLE:
            raise ImportError(
                "onnxruntime is required for GhostFaceBackbone. Install: pip install onnxruntime"
            )

        self._config = config or GhostFaceConfig()
        if model_path:
            self._config.model_path = model_path

        # Resolve model path from registry if not explicitly set
        self._spec = EDGE_MODEL_REGISTRY.get(
            self._config.model_key,
            EDGE_MODEL_REGISTRY["ghostfacenet_v2"],
        )
        if not self._config.model_path:
            self._config.model_path = os.path.join("models", self._spec.filename)

        if not os.path.isfile(self._config.model_path):
            raise FileNotFoundError(
                f"Edge backbone ONNX model not found: {self._config.model_path}\n"
                f"Expected: {self._spec.name} ({self._spec.filename})\n"
                f"Source: {self._spec.source}"
            )

        # Create ONNX session
        sess_options = ort.SessionOptions()
        sess_options.inter_op_num_threads = self._config.num_threads
        sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        self._session = ort.InferenceSession(
            self._config.model_path,
            sess_options=sess_options,
            providers=self._config.providers,
        )

        # Auto-detect input/output names
        inputs = self._session.get_inputs()
        outputs = self._session.get_outputs()
        self._input_name = self._config.input_name or inputs[0].name
        self._output_name = self._config.output_name or outputs[0].name

        logger.info(
            "GhostFaceBackbone initialized: %s (%s, %d MFLOPs)",
            self._spec.name,
            self._config.model_path,
            self._spec.mflops,
        )

    @property
    def model_spec(self) -> EdgeModelSpec:
        """Get the model specification for this backbone."""
        return self._spec

    @property
    def embedding_dim(self) -> int:
        """Return the output embedding dimensionality."""
        return self._spec.embedding_dim

    def is_available(self) -> bool:
        """Check if the backbone model is loaded and ready."""
        return self._session is not None

    def preprocess(self, face: np.ndarray) -> np.ndarray:
        """Preprocess a face crop for inference.

        Converts BGR uint8 to float32 NCHW tensor with ArcFace-standard
        normalization (pixel / 127.5 - 1.0).

        Args:
            face: Aligned face crop, shape (112, 112, 3), BGR, uint8.

        Returns:
            Float32 tensor of shape (1, 3, 112, 112).

        Raises:
            ValueError: If input shape doesn't match expected dimensions.
        """
        h, w = self._spec.input_size
        if face is None or face.shape != (h, w, 3):
            raise ValueError(
                f"Expected ({h},{w},3) uint8 face, got {'None' if face is None else face.shape}"
            )

        # BGR → RGB → float32 → normalize
        img = cv2.cvtColor(face, cv2.COLOR_BGR2RGB).astype(np.float32)
        img = (img / 127.5) - 1.0  # ArcFace normalization: [-1, 1]

        # HWC → NCHW
        img = np.transpose(img, (2, 0, 1))
        img = np.expand_dims(img, axis=0)

        return img

    def get_embedding(self, face: np.ndarray) -> np.ndarray:
        """Extract a 512-dim L2-normalized embedding from a face crop.

        Args:
            face: Aligned 112x112 BGR uint8 face.

        Returns:
            L2-normalized float32 embedding of shape (embedding_dim,).
        """
        tensor = self.preprocess(face)
        result = self._session.run(
            [self._output_name],
            {self._input_name: tensor},
        )[0]

        embedding = result.flatten().astype(np.float32)

        # L2 normalize
        norm = np.linalg.norm(embedding)
        if norm > 1e-10:
            embedding = embedding / norm

        return embedding

    def get_embeddings_batch(
        self,
        faces: list[np.ndarray],
    ) -> np.ndarray:
        """Extract embeddings for a batch of face crops.

        Args:
            faces: List of aligned 112x112 BGR uint8 face images.

        Returns:
            L2-normalized embeddings array of shape (N, embedding_dim).
        """
        if not faces:
            return np.empty((0, self._spec.embedding_dim), dtype=np.float32)

        # Stack into batch
        batch = np.concatenate(
            [self.preprocess(f) for f in faces],
            axis=0,
        )

        results = self._session.run(
            [self._output_name],
            {self._input_name: batch},
        )[0]

        embeddings = results.astype(np.float32)

        # L2 normalize each row
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms = np.maximum(norms, 1e-10)
        embeddings = embeddings / norms

        return embeddings

    def benchmark(
        self,
        n_iterations: int = 100,
        warmup: int = 10,
    ) -> dict:
        """Run latency benchmark on synthetic data.

        Args:
            n_iterations: Number of inference iterations to time.
            warmup: Warmup iterations before timing.

        Returns:
            Dict with latency statistics (mean, p50, p95, p99 in ms).
        """
        h, w = self._spec.input_size
        dummy = np.random.randint(0, 255, (h, w, 3), dtype=np.uint8)

        # Warmup
        for _ in range(warmup):
            self.get_embedding(dummy)

        # Timed iterations
        latencies = []
        for _ in range(n_iterations):
            t0 = time.perf_counter()
            self.get_embedding(dummy)
            latencies.append((time.perf_counter() - t0) * 1000.0)

        latencies_arr = np.array(latencies)
        return {
            "model": self._spec.name,
            "mflops": self._spec.mflops,
            "n_iterations": n_iterations,
            "mean_ms": float(np.mean(latencies_arr)),
            "p50_ms": float(np.percentile(latencies_arr, 50)),
            "p95_ms": float(np.percentile(latencies_arr, 95)),
            "p99_ms": float(np.percentile(latencies_arr, 99)),
            "min_ms": float(np.min(latencies_arr)),
            "max_ms": float(np.max(latencies_arr)),
        }

    def close(self) -> None:
        """Release ONNX runtime resources."""
        self._session = None
        logger.info("GhostFaceBackbone session closed")


# ──────────────────────────────────────────────────────────────────────────────
# COMPARISON UTILITY
# ──────────────────────────────────────────────────────────────────────────────


def compare_backbones(
    models_dir: str = "models",
    n_iterations: int = 100,
) -> list[dict]:
    """Benchmark all available edge backbone models.

    Scans the models directory for ONNX files matching the registry
    and runs latency benchmarks on each.

    Args:
        models_dir: Directory containing ONNX model files.
        n_iterations: Benchmark iterations per model.

    Returns:
        List of benchmark result dicts, sorted by mean latency.
    """
    results = []
    for key, spec in EDGE_MODEL_REGISTRY.items():
        model_path = os.path.join(models_dir, spec.filename)
        if not os.path.isfile(model_path):
            logger.info("Skipping %s — model not found at %s", spec.name, model_path)
            continue

        try:
            backbone = GhostFaceBackbone(
                config=GhostFaceConfig(model_key=key, model_path=model_path),
            )
            result = backbone.benchmark(n_iterations=n_iterations)
            result["accuracy_lfw"] = spec.accuracy_lfw
            results.append(result)
            backbone.close()
        except Exception as e:
            logger.warning("Failed to benchmark %s: %s", spec.name, e)

    results.sort(key=lambda r: r["mean_ms"])
    return results


# ──────────────────────────────────────────────────────────────────────────────
# CLI ENTRYPOINT
# ──────────────────────────────────────────────────────────────────────────────


def main():
    """CLI tool for benchmarking edge backbones."""
    import argparse

    parser = argparse.ArgumentParser(
        description="SmartClass EAP — Edge Backbone Benchmarker (P2-2)",
    )
    parser.add_argument(
        "--model-dir",
        default="models",
        help="Directory containing ONNX model files",
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=100,
        help="Number of benchmark iterations",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Specific model key to benchmark (from registry)",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)

    if args.model:
        if args.model not in EDGE_MODEL_REGISTRY:
            print(f"Unknown model key: {args.model}")
            print(f"Available: {list(EDGE_MODEL_REGISTRY.keys())}")
            return
        spec = EDGE_MODEL_REGISTRY[args.model]
        path = os.path.join(args.model_dir, spec.filename)
        backbone = GhostFaceBackbone(
            config=GhostFaceConfig(model_key=args.model, model_path=path),
        )
        result = backbone.benchmark(n_iterations=args.iterations)
        print(f"\n{'=' * 50}")
        print(f"  {result['model']}")
        print(f"  Latency: {result['mean_ms']:.2f}ms mean | {result['p95_ms']:.2f}ms p95")
        print(f"  MFLOPs: {result['mflops']}")
        print(f"{'=' * 50}")
        backbone.close()
    else:
        results = compare_backbones(args.model_dir, args.iterations)
        if not results:
            print("No edge backbone models found in", args.model_dir)
            return

        print(f"\n{'=' * 70}")
        print("  Edge Backbone Benchmark Results")
        print(f"{'=' * 70}")
        for r in results:
            print(
                f"  {r['model']:40s} | "
                f"{r['mean_ms']:6.2f}ms mean | "
                f"{r['p95_ms']:6.2f}ms p95 | "
                f"LFW {r.get('accuracy_lfw', 0):.2f}%"
            )
        print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
