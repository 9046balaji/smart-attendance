# /opt/smartclass/src/farl_recognizer.py
"""
farl_recognizer.py — FaRL (Face Representation Learning) ONNX Backbone
SmartClass Attendance v2.0 — Edge Node

FaRL is a CLIP-style ViT-Base model pre-trained on 20M face images
(LAIONFace-20M, 64 epochs).  It produces 512-dim face embeddings with
a different inductive bias from MobileFaceNet — semantic appearance and
identity landmarks rather than frequency-pattern features.  Used as the
3rd backbone in EnsembleFaceSystem for 2-of-3 majority-vote recognition.

Model source:
  HuggingFace: minchul/FaRL-Base-Patch16-LAIONFace20M-ep64
  Export:       python -c "from farl_export import export_onnx; export_onnx()"
  ONNX path:    models/farl/farl_face_b16_ep64.onnx

Input:  112x112 BGR uint8/float32 face crop (same as MobileFaceNet)
Output: 512-dim L2-normalised float32 embedding

Phase 2 dependency: models/farl/farl_face_b16_ep64.onnx must be present.
When the model file is absent, FaRLRecognizer gracefully returns zero vectors
so the ensemble degrades to a 2-model system without crashing.
"""

import logging
import os

import cv2
import numpy as np

logger = logging.getLogger(__name__)


def _build_ort_session(model_path: str, session_opts: dict):
    """Create an ONNX Runtime InferenceSession reusing the project's standard opts."""
    try:
        import onnxruntime as ort

        providers = session_opts.get(
            "providers",
            session_opts.get(
                "provider_list", ["CUDAExecutionProvider", "CPUExecutionProvider"]
            ),
        )

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = int(session_opts.get("intra_op_num_threads", 4))
        opts.inter_op_num_threads = int(session_opts.get("inter_op_num_threads", 1))

        graph_opt = session_opts.get("graph_optimization_level", "ORT_ENABLE_ALL")
        if isinstance(graph_opt, str):
            graph_opt = getattr(
                ort.GraphOptimizationLevel,
                graph_opt,
                ort.GraphOptimizationLevel.ORT_ENABLE_ALL,
            )
        opts.graph_optimization_level = graph_opt

        opts.enable_mem_pattern = bool(session_opts.get("enable_mem_pattern", True))
        opts.enable_cpu_mem_arena = bool(session_opts.get("enable_cpu_mem_arena", True))

        return ort.InferenceSession(model_path, sess_options=opts, providers=providers)
    except Exception as exc:
        logger.error("FaRL ORT session init failed: %s", exc)
        return None


class FaRLRecognizer:
    """
    ONNX-based FaRL (ViT-B/16) face embedding extractor.

    Interface is intentionally identical to MobileFaceNetRecognizer so it
    can be dropped into EnsembleFaceSystem alongside MFN and AdaFace.

    Expected ONNX I/O
    -----------------
    Input  node:  "input"  — (1, 3, 112, 112)  float32  normalised [-1, 1]
    Output node:  "output" — (1, 512)           float32  unit-normalised

    If the model is exported with different node names, pass
    ``input_name`` / ``output_name`` keyword args to __init__.
    """

    _MEAN = np.array([0.5, 0.5, 0.5], dtype=np.float32)
    _STD = np.array([0.5, 0.5, 0.5], dtype=np.float32)

    def __init__(
        self,
        model_path: str,
        session_opts: dict,
        input_name: str = "input",
        output_name: str = "output",
    ):
        self._model_path = model_path
        self._session = None
        self._input_name = input_name
        self._output_name = output_name

        if os.path.exists(model_path):
            self._session = _build_ort_session(model_path, session_opts)
            if self._session is not None:
                logger.info("FaRL ONNX loaded: %s", model_path)
            else:
                logger.error("FaRL ONNX failed to load: %s", model_path)
        else:
            logger.warning(
                "FaRL model not found at %s — backbone unavailable. "
                "Download from HuggingFace and export to ONNX to enable it.",
                model_path,
            )

    @property
    def is_available(self) -> bool:
        return self._session is not None

    def _preprocess(self, crop_bgr: np.ndarray) -> np.ndarray:
        """
        Converts a 112x112 BGR uint8 or float32 crop to the NCHW tensor
        FaRL expects: float32 in [-1, 1], shape (1, 3, 112, 112).
        """
        if crop_bgr.dtype in (np.float32, np.float64):
            img = crop_bgr.astype(np.float32)
            if img.max() <= 1.0:
                img = img * 255.0
        else:
            img = crop_bgr.astype(np.float32)

        # Resize to 112x112 if necessary
        if img.shape[:2] != (112, 112):
            img = cv2.resize(img, (112, 112))

        # BGR → RGB
        img = img[:, :, ::-1]

        # Normalise to [-1, 1]
        img = (img / 255.0 - self._MEAN) / self._STD

        # HWC → CHW, add batch dim
        img = img.transpose(2, 0, 1).astype(np.float32)
        return np.expand_dims(img, axis=0)

    def get_embedding(self, crop_bgr: np.ndarray) -> np.ndarray:
        """
        Returns a 512-dim L2-normalised float32 embedding.
        Falls back to zero-vector when model is unavailable.
        """
        if self._session is None:
            return np.zeros(512, dtype=np.float32)

        try:
            inp = self._preprocess(crop_bgr)

            # Resolve actual I/O node names (tolerates renamed exports)
            input_node = self._session.get_inputs()[0].name
            output_node = self._session.get_outputs()[0].name

            emb = self._session.run([output_node], {input_node: inp})[0]
            emb = emb.flatten().astype(np.float32)

            # L2-normalise
            norm = np.linalg.norm(emb)
            if norm > 1e-6:
                emb = emb / norm
            return emb

        except Exception as exc:
            logger.warning("FaRL embedding failed: %s", exc)
            return np.zeros(512, dtype=np.float32)

    def get_embeddings_batch(self, crops: list[np.ndarray]) -> np.ndarray:
        """
        Batch version — runs each crop individually (ONNX model is single-sample).
        Returns shape (N, 512) float32 array.
        """
        return np.vstack([self.get_embedding(c) for c in crops])
