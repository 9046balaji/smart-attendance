import os

# /opt/smartclass/src/recognizer.py
"""
recognizer.py — MobileFaceNet Face Recognizer (ONNX Runtime)
SmartClass Attendance v2.0 — Edge Node

Ref: imp.md §2 — MobileFaceNet (INT8 Quantized), 512-dim facial embeddings
     03_PERFORMANCE_UPGRADE_PLAN.md §Strategy 1 — Config B: w600k_mbf.onnx
     03_PERFORMANCE_UPGRADE_PLAN.md §Strategy 3 — INT8 quantization
     01_VERIFICATION_REPORT.md #4  — MobileFaceNet replaces ResNet-50 on edge

New file replacing: face_recognition/arcface/ (PyTorch) from original repo.
"""

import logging

import numpy as np
import onnxruntime as ort

logger = logging.getLogger(__name__)


class InsightFaceRecognizer:
    """
    Base class for InsightFace ONNX models (MobileFaceNet, ArcFace ResNet50/100).
    Extracts 512-dimensional L2-normalized face embeddings.

    Input:  aligned 112x112 BGR float32 crop (from face_align.py)
    Output: 512-dim unit-norm float32 embedding vector
    """

    def __init__(self, model_path: str, session_options: dict):
        sess_opts = self._build_session_options(session_options)
        # Auto-register torch CUDA DLL directory on Windows for ONNX Runtime CUDA provider
        if os.name == "nt":
            try:
                import site
                for pkg_dir in site.getsitepackages():
                    torch_lib = os.path.join(pkg_dir, "torch", "lib")
                    if os.path.exists(torch_lib):
                        os.add_dll_directory(torch_lib)
            except Exception:
                pass

        default_providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if "CUDAExecutionProvider" in ort.get_available_providers() else ["CPUExecutionProvider"]
        providers = session_options.get("providers", default_providers)

        logger.info("Loading recognizer: %s | providers: %s", model_path, providers)
        self._session = ort.InferenceSession(
            model_path, sess_options=sess_opts, providers=providers
        )

        self._input_name = self._session.get_inputs()[0].name
        self._output_name = self._session.get_outputs()[0].name

        # ORT warm-up: absorb first-inference memory allocation cost.
        _input_shape = self._session.get_inputs()[0].shape
        _h = _input_shape[2] if isinstance(_input_shape[2], int) else 112
        _w = _input_shape[3] if isinstance(_input_shape[3], int) else 112
        _dummy = np.zeros((1, 3, _h, _w), dtype=np.float32)
        self._session.run([self._output_name], {self._input_name: _dummy})

        logger.info("Recognizer ready. Input: %s", self._session.get_inputs()[0].shape)

    def get_embedding(self, aligned_face: np.ndarray, normalize: bool = True) -> np.ndarray:
        """
        Compute L2-normalized 512-dim embedding from an aligned 112x112 face crop.

        Args:
            aligned_face: float32 BGR (H=112, W=112, C=3) from face_align.align_face()
            normalize: if True, applies L2 normalization (default)

        Returns:
            embedding: float32 numpy array, shape (512,)
        """
        blob = self._preprocess(aligned_face)
        raw = self._session.run([self._output_name], {self._input_name: blob})[0]
        emb = raw.flatten().astype(np.float32)
        if not normalize:
            return emb
        # L2 normalize with epsilon floor to avoid NaN on degenerate vectors.
        norm = float(np.linalg.norm(emb))
        if norm < 1e-4:
            return np.zeros(512, dtype=np.float32)
        emb /= norm
        return emb

    def get_embeddings_batch(self, aligned_faces: list[np.ndarray]) -> np.ndarray:
        """
        Batch inference for enrollment augmentation pipeline.
        Returns array shape (N, 512), each row unit-normalized.
        """
        if not aligned_faces:
            return np.zeros((0, 512), dtype=np.float32)

        blobs = np.concatenate([self._preprocess(f) for f in aligned_faces], axis=0)
        raw = self._session.run([self._output_name], {self._input_name: blobs})[0]
        embs = raw.astype(np.float32)
        norms = np.linalg.norm(embs, axis=1, keepdims=True)
        # Handle zero/near-zero vectors without amplification
        valid = (norms > 1e-4).flatten()
        embs[valid] /= norms[valid]
        embs[~valid] = 0.0
        return embs

    # ── Internal helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _preprocess(face: np.ndarray) -> np.ndarray:
        """
        Normalize aligned BGR crop to float32 and transpose to NCHW.
        ArcFace training normalization: (pixel - 127.5) / 128.0
        """
        rgb = face[:, :, ::-1].astype(np.float32)  # BGR → RGB
        normed = (rgb - 127.5) / 128.0
        blob = np.transpose(normed, (2, 0, 1))[np.newaxis]  # (1, 3, 112, 112)
        return blob

    @staticmethod
    def _build_session_options(opts: dict) -> ort.SessionOptions:
        so = ort.SessionOptions()
        so.intra_op_num_threads = opts.get("intra_op_num_threads", 4)
        so.inter_op_num_threads = opts.get("inter_op_num_threads", 1)
        so.enable_mem_pattern = opts.get("enable_mem_pattern", True)
        so.enable_cpu_mem_arena = opts.get("enable_cpu_mem_arena", True)

        level_str = opts.get("graph_optimization_level", "ORT_ENABLE_ALL")
        level_map = {
            "ORT_DISABLE_ALL": ort.GraphOptimizationLevel.ORT_DISABLE_ALL,
            "ORT_ENABLE_BASIC": ort.GraphOptimizationLevel.ORT_ENABLE_BASIC,
            "ORT_ENABLE_EXTENDED": ort.GraphOptimizationLevel.ORT_ENABLE_EXTENDED,
            "ORT_ENABLE_ALL": ort.GraphOptimizationLevel.ORT_ENABLE_ALL,
        }
        so.graph_optimization_level = level_map.get(
            level_str, ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        )
        return so


class MobileFaceNetRecognizer(InsightFaceRecognizer):
    """
    Alias for InsightFaceRecognizer specifically meant for lightweight MobileFaceNet models.
    """
    pass


class ArcFaceRecognizer(InsightFaceRecognizer):
    """
    Alias for InsightFaceRecognizer specifically meant for heavy ArcFace (ResNet) models.
    """
    pass

