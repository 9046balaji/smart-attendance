import os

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

import logging
from dataclasses import dataclass

import cv2
import numpy as np
import onnxruntime as ort

logger = logging.getLogger(__name__)


@dataclass
class DetectedFace:
    """Single detected face with bounding box, confidence, and 5 keypoints."""

    bbox: np.ndarray  # [x1, y1, x2, y2] float32
    score: float
    kps: np.ndarray  # shape (5, 2) — left_eye, right_eye, nose, left_mouth, right_mouth


class SCRFDDetector:
    """
    Lightweight SCRFD face detector using ONNX Runtime.

    Performance Upgrade Plan Config B:
      - SCRFD-2.5GF INT8 on RPi5 → ~6-10 FPS (detection only)
      - SCRFD-500M INT8 on RPi5  → ~10-15 FPS (detection only)
    """

    # SCRFD standard input size — must match model export
    _MEAN = np.array([127.5, 127.5, 127.5], dtype=np.float32)
    _STD = np.array([128.0, 128.0, 128.0], dtype=np.float32)
    _STRIDES = [8, 16, 32]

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

        logger.info("Loading detector: %s | providers: %s", model_path, providers)
        self._session = ort.InferenceSession(
            model_path, sess_options=sess_opts, providers=providers
        )

        # Cache I/O names for speed
        self._input_name = self._session.get_inputs()[0].name
        self._input_shape = self._session.get_inputs()[0].shape  # [1, 3, H, W]
        self._output_names = [o.name for o in self._session.get_outputs()]

        self._input_h = (
            self._input_shape[2] if isinstance(self._input_shape[2], int) else 640
        )
        self._input_w = (
            self._input_shape[3] if isinstance(self._input_shape[3], int) else 640
        )

        # Pre-compute anchor centres for each stride
        self._anchor_centres = self._build_anchor_centres()

        # ORT warm-up: first inference pays ~200-500ms for memory allocation.
        # Run a dummy pass at startup to absorb this cost.
        _dummy = np.zeros((1, 3, self._input_h, self._input_w), dtype=np.float32)
        self._session.run(self._output_names, {self._input_name: _dummy})

        logger.info(
            "Detector ready: input=%dx%d, outputs=%s",
            self._input_w,
            self._input_h,
            self._output_names,
        )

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

    def detect(
        self,
        image: np.ndarray,
        conf_threshold: float = 0.45,
        nms_threshold: float = 0.4,
    ) -> list[DetectedFace]:
        """
        Run SCRFD detection on a BGR image.
        Returns list of DetectedFace sorted by score descending.
        """
        h, w = image.shape[:2]
        if max(h, w) < 160:
            target_size = 256
            top = (target_size - h) // 2
            bottom = target_size - h - top
            left = (target_size - w) // 2
            right = target_size - w - left
            padded_image = cv2.copyMakeBorder(
                image, top, bottom, left, right, cv2.BORDER_CONSTANT, value=[0, 0, 0]
            )

            blob, scale = self._preprocess(padded_image)
            raw_outputs = self._session.run(
                self._output_names, {self._input_name: blob}
            )
            faces = self._postprocess(raw_outputs, scale, conf_threshold, nms_threshold)

            for face in faces:
                # Issue #5: Clamp coordinates to valid range after offset removal
                face.bbox[0] = np.clip(face.bbox[0] - left, 0, w)
                face.bbox[1] = np.clip(face.bbox[1] - top, 0, h)
                face.bbox[2] = np.clip(face.bbox[2] - left, 0, w)
                face.bbox[3] = np.clip(face.bbox[3] - top, 0, h)
                face.kps[:, 0] = np.clip(face.kps[:, 0] - left, 0, w)
                face.kps[:, 1] = np.clip(face.kps[:, 1] - top, 0, h)
            return faces
        else:
            blob, scale = self._preprocess(image)
            raw_outputs = self._session.run(
                self._output_names, {self._input_name: blob}
            )
            faces = self._postprocess(raw_outputs, scale, conf_threshold, nms_threshold)
            return faces

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _preprocess(self, image: np.ndarray) -> tuple[np.ndarray, float]:
        """Resize, normalize, and transpose to NCHW float32."""
        h, w = image.shape[:2]
        scale = min(self._input_h / h, self._input_w / w)
        new_h, new_w = int(h * scale), int(w * scale)

        resized = cv2.resize(image, (new_w, new_h))
        padded = np.zeros((self._input_h, self._input_w, 3), dtype=np.uint8)
        padded[:new_h, :new_w] = resized

        rgb = padded[:, :, ::-1].astype(np.float32)
        normed = (rgb - self._MEAN) / self._STD
        blob = np.transpose(normed, (2, 0, 1))[np.newaxis]  # NCHW
        return blob, scale

    def _postprocess(
        self,
        raw_outputs: list,
        scale: float,
        conf_threshold: float,
        nms_threshold: float,
    ) -> list[DetectedFace]:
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
            bbox_raw = raw_outputs[num_strides + i].reshape(-1, 4)
            kps_raw = raw_outputs[num_strides * 2 + i].reshape(-1, 10)

            # Decode bboxes: anchor centre ± distance * stride
            cx, cy = centres[:, 0], centres[:, 1]
            x1 = cx - bbox_raw[:, 0] * stride
            y1 = cy - bbox_raw[:, 1] * stride
            x2 = cx + bbox_raw[:, 2] * stride
            y2 = cy + bbox_raw[:, 3] * stride
            decoded_bboxes = np.stack([x1, y1, x2, y2], axis=1)

            # Decode keypoints: anchor centre + offset * stride
            decoded_kps = np.zeros_like(kps_raw)
            decoded_kps[:, 0::2] = cx[:, np.newaxis] + kps_raw[:, 0::2] * stride
            decoded_kps[:, 1::2] = cy[:, np.newaxis] + kps_raw[:, 1::2] * stride

            scores_list.append(scores_raw)
            bboxes_list.append(decoded_bboxes)
            kps_list.append(decoded_kps)

        scores = np.concatenate(scores_list, axis=0)
        bboxes = np.concatenate(bboxes_list, axis=0)
        kps = np.concatenate(kps_list, axis=0).reshape(-1, 5, 2)

        # Confidence filter
        mask = scores >= conf_threshold
        if not mask.any():
            return []

        scores = scores[mask]
        bboxes = bboxes[mask] / scale  # un-scale back to original image coords
        kps = kps[mask] / scale

        # NMS
        # Performance Note: This NMS loop is O(n²) worst-case. For typical
        # classrooms (<30 faces), this overhead is negligible. For extreme crowds
        # (>500 faces), this may become a bottleneck.
        x1, y1, x2, y2 = bboxes[:, 0], bboxes[:, 1], bboxes[:, 2], bboxes[:, 3]
        areas = (x2 - x1) * (y2 - y1)
        order = scores.argsort()[::-1]
        keep = []

        while order.size > 0:
            i = order[0]
            keep.append(i)
            xx1 = np.maximum(x1[i], x1[order[1:]])
            yy1 = np.maximum(y1[i], y1[order[1:]])
            xx2 = np.minimum(x2[i], x2[order[1:]])
            yy2 = np.minimum(y2[i], y2[order[1:]])
            inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
            iou = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)
            order = order[1:][iou < nms_threshold]

        faces = []
        for idx in keep:
            faces.append(
                DetectedFace(
                    bbox=bboxes[idx].astype(np.float32),
                    score=float(scores[idx]),
                    kps=kps[idx].astype(np.float32),
                )
            )
        return faces

    # ── Multi-Scale Detection ─────────────────────────────────────────────────

    def detect_multiscale(
        self,
        image: np.ndarray,
        conf_threshold: float = 0.45,
        nms_threshold: float = 0.4,
        scales: list[float] | None = None,
        tile_size: int | None = None,
        tile_overlap: float = 0.2,
    ) -> list[DetectedFace]:
        """
        Multi-scale detection with optional tiling for small/far faces.

        For each scale, the image is resized and run through detect().
        Boxes and keypoints are projected back to original coordinates.
        Results are merged across scales with global NMS.

        If tile_size is set and the (scaled) image exceeds tile_size,
        the image is split into overlapping tiles for finer detection.

        Args:
            image:          BGR uint8 image
            conf_threshold: Detection confidence threshold
            nms_threshold:  NMS IoU threshold
            scales:         List of scale factors (e.g. [0.5, 0.75, 1.0, 1.5])
            tile_size:      Optional tile size for large images (e.g. 640)
            tile_overlap:   Overlap fraction between tiles (0.0-0.5)

        Returns:
            Deduplicated list of DetectedFace.
        """
        if scales is None:
            scales = [1.0]

        all_faces: list[DetectedFace] = []
        h_orig, w_orig = image.shape[:2]

        for sc in scales:
            if abs(sc - 1.0) < 1e-6:
                scaled_img = image
            else:
                new_w = max(1, int(w_orig * sc))
                new_h = max(1, int(h_orig * sc))
                scaled_img = cv2.resize(image, (new_w, new_h))

            sh, sw = scaled_img.shape[:2]

            # Decide whether to tile
            if tile_size and (sw > tile_size * 1.3 or sh > tile_size * 1.3):
                tile_faces = self._detect_tiled(
                    scaled_img, conf_threshold, nms_threshold, tile_size, tile_overlap
                )
            else:
                tile_faces = self.detect(scaled_img, conf_threshold, nms_threshold)

            # Project back to original coordinates
            if abs(sc - 1.0) > 1e-6:
                inv_sc = 1.0 / sc
                for f in tile_faces:
                    f.bbox = f.bbox * inv_sc
                    f.kps = f.kps * inv_sc

            all_faces.extend(tile_faces)

        # Global NMS across all scales
        if len(all_faces) <= 1:
            return all_faces
        return self._nms_merge(all_faces, nms_threshold)

    def _detect_tiled(
        self,
        image: np.ndarray,
        conf_threshold: float,
        nms_threshold: float,
        tile_size: int,
        tile_overlap: float,
    ) -> list[DetectedFace]:
        """Split image into overlapping tiles, detect on each, merge results."""
        h, w = image.shape[:2]
        stride = max(1, int(tile_size * (1.0 - tile_overlap)))
        all_faces: list[DetectedFace] = []

        for y0 in range(0, h, stride):
            for x0 in range(0, w, stride):
                x1 = min(x0 + tile_size, w)
                y1 = min(y0 + tile_size, h)
                tile = image[y0:y1, x0:x1]

                if tile.shape[0] < 32 or tile.shape[1] < 32:
                    continue

                faces = self.detect(tile, conf_threshold, nms_threshold)
                # Offset to global coordinates
                for f in faces:
                    f.bbox += np.array([x0, y0, x0, y0], dtype=np.float32)
                    f.kps += np.array([x0, y0], dtype=np.float32)
                all_faces.extend(faces)

        if len(all_faces) <= 1:
            return all_faces
        return self._nms_merge(all_faces, nms_threshold)

    @staticmethod
    def _nms_merge(
        faces: list[DetectedFace], nms_threshold: float
    ) -> list[DetectedFace]:
        """
        Apply NMS across a merged list of DetectedFace from multiple sources.

        Performance Note: This NMS implementation has O(n²) time complexity.
        This is negligible for typical classrooms (<30 faces), but may become a
        bottleneck for extremely crowded scenes (>500 faces). If scaling to massive
        crowds, consider replacing this with an optimized spatial-partitioned NMS.
        """
        if not faces:
            return []

        bboxes = np.array([f.bbox for f in faces], dtype=np.float32)
        scores = np.array([f.score for f in faces], dtype=np.float32)

        x1, y1, x2, y2 = bboxes[:, 0], bboxes[:, 1], bboxes[:, 2], bboxes[:, 3]
        areas = (x2 - x1) * (y2 - y1)
        order = scores.argsort()[::-1]
        keep: list[int] = []

        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0

        while order.size > 0:
            i = order[0]
            keep.append(int(i))
            xx1 = np.maximum(x1[i], x1[order[1:]])
            yy1 = np.maximum(y1[i], y1[order[1:]])
            xx2 = np.minimum(x2[i], x2[order[1:]])
            yy2 = np.minimum(y2[i], y2[order[1:]])
            inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
            iou = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)

            # Distance-IoU (DIoU) calculation for crowded classroom scenes
            center_dist_sq = (cx[i] - cx[order[1:]]) ** 2 + (cy[i] - cy[order[1:]]) ** 2
            enc_x1 = np.minimum(x1[i], x1[order[1:]])
            enc_y1 = np.minimum(y1[i], y1[order[1:]])
            enc_x2 = np.maximum(x2[i], x2[order[1:]])
            enc_y2 = np.maximum(y2[i], y2[order[1:]])
            diag_sq = (enc_x2 - enc_x1) ** 2 + (enc_y2 - enc_y1) ** 2 + 1e-6
            diou = iou - (center_dist_sq / diag_sq)

            order = order[1:][diou < nms_threshold]

        return [faces[k] for k in keep]

    @staticmethod
    def _build_session_options(opts: dict) -> ort.SessionOptions:
        """
        Build ORT SessionOptions from edge_config.yaml onnxruntime block.
        Ref: Performance Upgrade Plan §Strategy 2
        """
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

    def detect_batch(
        self,
        images: list[np.ndarray],
        conf_threshold: float = 0.45,
        nms_threshold: float = 0.4,
    ) -> list[list[DetectedFace]]:
        """
        Batch face detection across multiple BGR images.
        Iterates over images executing SCRFD detection, returning a list of DetectedFace per image.
        """
        results: list[list[DetectedFace]] = []
        for img in images:
            faces = self.detect(img, conf_threshold=conf_threshold, nms_threshold=nms_threshold)
            results.append(faces)
        return results

