# /opt/smartclass/src/detector.py
"""
detector.py — SCRFD Face Detector (ONNX Runtime)
SmartClass Attendance v2.0 — Edge Node

Ref: 03_PERFORMANCE_UPGRADE_PLAN.md §Strategy 1 — SCRFD-2.5GF (Config B)
     03_PERFORMANCE_UPGRADE_PLAN.md §Strategy 2 — ONNX Runtime session options
     03_PERFORMANCE_UPGRADE_PLAN.md §Strategy 3 — INT8 quantized model
     01_VERIFICATION_REPORT.md #2  — replace buffalo_l with lighter model

Refactored from: face_detection/ (PyTorch InsightFace) → pure ONNX Runtime.
SCRFD outputs 5 facial keypoints (used by face_align.py).
"""

import cv2
import numpy as np
import onnxruntime as ort
import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class DetectedFace:
    """Single detected face with bounding box, confidence, and 5 keypoints."""
    bbox: np.ndarray          # [x1, y1, x2, y2] float32
    score: float
    kps: np.ndarray           # shape (5, 2) — left_eye, right_eye, nose, left_mouth, right_mouth


class SCRFDDetector:
    """
    Lightweight SCRFD face detector using ONNX Runtime.

    Performance Upgrade Plan Config B:
      - SCRFD-2.5GF INT8 on RPi5 → ~6–10 FPS (detection only)
      - SCRFD-500M INT8 on RPi5  → ~10–15 FPS (detection only)
    """

    # SCRFD standard input size — must match model export
    _MEAN = np.array([127.5, 127.5, 127.5], dtype=np.float32)
    _STD  = np.array([128.0, 128.0, 128.0], dtype=np.float32)
    _STRIDES = [8, 16, 32]

    def __init__(self, model_path: str, session_options: dict):
        sess_opts = self._build_session_options(session_options)
        providers = session_options.get("providers", ["CPUExecutionProvider"])

        logger.info("Loading detector: %s | providers: %s", model_path, providers)
        self._session = ort.InferenceSession(model_path, sess_options=sess_opts,
                                             providers=providers)

        # Cache I/O names for speed
        self._input_name  = self._session.get_inputs()[0].name
        self._input_shape = self._session.get_inputs()[0].shape   # [1, 3, H, W]
        self._output_names = [o.name for o in self._session.get_outputs()]

        self._input_h = self._input_shape[2] if isinstance(self._input_shape[2], int) else 640
        self._input_w = self._input_shape[3] if isinstance(self._input_shape[3], int) else 640

        # Pre-compute anchor centres for each stride
        self._anchor_centres = self._build_anchor_centres()

        logger.info("Detector ready: input=%dx%d, outputs=%s",
                    self._input_w, self._input_h, self._output_names)

    def _build_anchor_centres(self) -> list[np.ndarray]:
        """Pre-compute anchor (cx, cy) for each stride's feature map."""
        centres = []
        for stride in self._STRIDES:
            fh = self._input_h // stride
            fw = self._input_w // stride
            # 2 anchors per position
            cy, cx = np.mgrid[:fh, :fw]
            cx = ((cx.flatten() + 0.5) * stride).astype(np.float32)
            cy = ((cy.flatten() + 0.5) * stride).astype(np.float32)
            # Duplicate for 2 anchors
            cx = np.repeat(cx, 2)
            cy = np.repeat(cy, 2)
            centres.append(np.stack([cx, cy], axis=1))
        return centres

    # ── Public API ────────────────────────────────────────────────────────────

    def detect(self,
               image: np.ndarray,
               conf_threshold: float = 0.45,
               nms_threshold: float = 0.4) -> list[DetectedFace]:
        """
        Run SCRFD detection on a BGR image.
        Returns list of DetectedFace sorted by score descending.
        """
        blob, scale = self._preprocess(image)
        raw_outputs = self._session.run(self._output_names, {self._input_name: blob})
        faces = self._postprocess(raw_outputs, scale, conf_threshold, nms_threshold)
        return faces

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _preprocess(self, image: np.ndarray) -> tuple[np.ndarray, float]:
        """Resize, normalize, and transpose to NCHW float32."""
        h, w = image.shape[:2]
        scale = min(self._input_h / h, self._input_w / w)
        new_h, new_w = int(h * scale), int(w * scale)

        resized = cv2.resize(image, (new_w, new_h))
        padded  = np.zeros((self._input_h, self._input_w, 3), dtype=np.uint8)
        padded[:new_h, :new_w] = resized

        rgb   = padded[:, :, ::-1].astype(np.float32)
        normed = (rgb - self._MEAN) / self._STD
        blob  = np.transpose(normed, (2, 0, 1))[np.newaxis]  # NCHW
        return blob, scale

    def _postprocess(self,
                     raw_outputs: list,
                     scale: float,
                     conf_threshold: float,
                     nms_threshold: float) -> list[DetectedFace]:
        """
        Decode SCRFD anchor-based outputs into DetectedFace objects.
        SCRFD outputs are grouped: [scores_s8, scores_s16, scores_s32,
                                    bboxes_s8, bboxes_s16, bboxes_s32,
                                    kps_s8, kps_s16, kps_s32]
        Bboxes are distance-from-anchor (left, top, right, bottom).
        Kps are offsets from anchor centre.
        """
        scores_list, bboxes_list, kps_list = [], [], []
        num_strides = len(self._STRIDES)

        for i in range(num_strides):
            stride = self._STRIDES[i]
            centres = self._anchor_centres[i]  # (N, 2) — cx, cy

            scores_raw = raw_outputs[i].reshape(-1)
            bbox_raw   = raw_outputs[num_strides + i].reshape(-1, 4)
            kps_raw    = raw_outputs[num_strides * 2 + i].reshape(-1, 10)

            # Decode bboxes: anchor centre ± distance * stride
            cx, cy = centres[:, 0], centres[:, 1]
            x1 = cx - bbox_raw[:, 0] * stride
            y1 = cy - bbox_raw[:, 1] * stride
            x2 = cx + bbox_raw[:, 2] * stride
            y2 = cy + bbox_raw[:, 3] * stride
            decoded_bboxes = np.stack([x1, y1, x2, y2], axis=1)

            # Decode keypoints: anchor centre + offset * stride
            decoded_kps = np.zeros_like(kps_raw)
            for k in range(5):
                decoded_kps[:, k*2]     = cx + kps_raw[:, k*2]     * stride
                decoded_kps[:, k*2 + 1] = cy + kps_raw[:, k*2 + 1] * stride

            scores_list.append(scores_raw)
            bboxes_list.append(decoded_bboxes)
            kps_list.append(decoded_kps)

        scores = np.concatenate(scores_list, axis=0)
        bboxes = np.concatenate(bboxes_list, axis=0)
        kps    = np.concatenate(kps_list, axis=0).reshape(-1, 5, 2)

        # Confidence filter
        mask = scores >= conf_threshold
        if not mask.any():
            return []

        scores = scores[mask]
        bboxes = bboxes[mask] / scale    # un-scale back to original image coords
        kps    = kps[mask]    / scale

        # NMS
        x1, y1, x2, y2 = bboxes[:, 0], bboxes[:, 1], bboxes[:, 2], bboxes[:, 3]
        areas = (x2 - x1) * (y2 - y1)
        order = scores.argsort()[::-1]
        keep  = []

        while order.size > 0:
            i = order[0]
            keep.append(i)
            xx1 = np.maximum(x1[i], x1[order[1:]])
            yy1 = np.maximum(y1[i], y1[order[1:]])
            xx2 = np.minimum(x2[i], x2[order[1:]])
            yy2 = np.minimum(y2[i], y2[order[1:]])
            inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
            iou   = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)
            order = order[1:][iou < nms_threshold]

        faces = []
        for idx in keep:
            faces.append(DetectedFace(
                bbox=bboxes[idx].astype(np.float32),
                score=float(scores[idx]),
                kps=kps[idx].astype(np.float32),
            ))
        return faces

    @staticmethod
    def _build_session_options(opts: dict) -> ort.SessionOptions:
        """
        Build ORT SessionOptions from edge_config.yaml onnxruntime block.
        Ref: Performance Upgrade Plan §Strategy 2
        """
        so = ort.SessionOptions()
        so.intra_op_num_threads = opts.get("session_options", {}).get("intra_op_num_threads", 4)
        so.inter_op_num_threads = opts.get("session_options", {}).get("inter_op_num_threads", 1)
        so.enable_mem_pattern   = opts.get("session_options", {}).get("enable_mem_pattern", True)
        so.enable_cpu_mem_arena = opts.get("session_options", {}).get("enable_cpu_mem_arena", True)

        level_str = opts.get("session_options", {}).get(
            "graph_optimization_level", "ORT_ENABLE_ALL"
        )
        level_map = {
            "ORT_DISABLE_ALL":  ort.GraphOptimizationLevel.ORT_DISABLE_ALL,
            "ORT_ENABLE_BASIC": ort.GraphOptimizationLevel.ORT_ENABLE_BASIC,
            "ORT_ENABLE_EXTENDED": ort.GraphOptimizationLevel.ORT_ENABLE_EXTENDED,
            "ORT_ENABLE_ALL":   ort.GraphOptimizationLevel.ORT_ENABLE_ALL,
        }
        so.graph_optimization_level = level_map.get(level_str,
                                                     ort.GraphOptimizationLevel.ORT_ENABLE_ALL)
        return so
