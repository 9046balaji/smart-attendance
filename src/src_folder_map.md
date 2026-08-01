# Repository Map — Vision, Recognition, Tracking, & Main Pipeline

> **Part 1 of 2** — This file documents the core computer vision, face detection, face recognition backbones, multi-object tracking, frame capture, and edge inference pipeline orchestrator under `src/`.
> See `src_folder_map_2.md` for core edge infrastructure, Redis event delivery, sync client, decision evidence engines, and Docker OTA update scripts.

---

## 📂 Pipeline Entrypoint & Orchestration

### 📍 `src/__init__.py`
* **Functionality:** Package initialization file marking `src` as a Python package.
* **Key Dependencies:** None
* **Functions:** None

### 📍 `src/main_pipeline.py`
* **Functionality:** Edge inference pipeline orchestrator for SmartClass edge nodes. Manages multi-camera video stream ingestion (`MultiCameraCapture`), face detection (`SCRFDDetector`), tracking (`ByteTracker`), 5-point alignment (`align_face`), Retinex enhancement, quality scoring (`FaceQualityScorer`), MobileFaceNet recognition, FAISS similarity search, identity evidence aggregation (`IdentityEvidenceEngine`), borderline review queuing, Prometheus metrics reporting, and graceful shutdown signal handling.
* **Key Dependencies:** `cv2`, `numpy`, `yaml`, `src.tracking.capture`, `src.vision.detector`, `src.core.metrics`, `src.core.event_sender`, `src.vision.alignment`, `src.vision.enhancement`, `src.vision.quality`, `src.vision.faiss_search`, `src.decision.evidence`, `src.vision.liveness`, `src.recognition.recognizer`, `src.decision.review_queue`, `src.tracking.tracker`
* **Classes / Functions:**
  * `TimetableSession`: Manages active class session state based on edge timetable configuration or fallback `FREE_RUN` mode with stable daily session IDs.
  * `_day_in_range(day: str, day_range: str) -> bool`: Helper evaluating if current weekday falls within a scheduled day range (e.g. "Mon-Fri").
  * `CameraPipeline`: Per-camera thread processor running detector → tracker → quality filter → recognizer → FAISS search → event sender pipeline.
  * `main()`: Entrypoint loading `edge_config.yaml`, initializing shared models and FAISS index, starting Prometheus metrics server and sync threads, and executing the camera event loops.

### 📍 `src/benchmark.py`
* **Functionality:** Minimal edge benchmark stub used in Docker integration test environments. Simulates edge pipeline FPS, face detection counts, and recognition latencies so Prometheus monitoring dashboards remain functional without hardware cameras or model runtimes.
* **Key Dependencies:** `argparse`, `logging`, `time`, `src.core.metrics`
* **Functions:**
  * `main()`: Parses CLI args, starts Prometheus metrics server on port 9100, and loops simulating frame processing metrics.

---

## 📂 Vision Pipeline (`src/vision/`)

### 📍 `src/vision/__init__.py`
* **Functionality:** Package initialization file marking `src/vision` as a Python package.
* **Key Dependencies:** None
* **Functions:** None

### 📍 `src/vision/alignment.py`
* **Functionality:** Implements 5-point similarity affine face alignment. Warps detected face crops using 5 facial keypoints (left eye, right eye, nose, left mouth corner, right mouth corner) to ArcFace canonical 112×112 reference landmarks. Ensures condition-number stability checks during affine matrix estimation.
* **Key Dependencies:** `cv2`, `numpy`, `src.vision.detector.DetectedFace`
* **Functions:**
  * `align_face(image: np.ndarray, face: DetectedFace, output_size=(112, 112)) -> np.ndarray`: Computes affine warp mapping detected keypoints to ArcFace reference positions and returns 112×112 float32 BGR crop.
  * `_estimate_norm(src: np.ndarray, dst: np.ndarray) -> np.ndarray`: Least-squares similarity transform estimator with condition number checks to prevent singular matrix solves.

### 📍 `src/vision/detector.py`
* **Functionality:** High-performance SCRFD (Sample-Driven Face Detector) face detector implemented in pure ONNX Runtime. Pre-computes multi-stride feature map anchor centers (strides 8, 16, 32), decodes bounding box distance offsets and 5 facial keypoints, and applies Non-Maximum Suppression (NMS). Includes startup dummy inference warm-up pass and vectorized keypoint decoding.
* **Key Dependencies:** `onnxruntime`, `cv2`, `numpy`, `dataclasses`, `logging`
* **Classes / Functions:**
  * `DetectedFace`: Dataclass storing bounding box (`[x1, y1, x2, y2]`), confidence score, and 5 facial keypoints.
  * `SCRFDDetector`: ONNX Runtime session wrapper supporting INT8 quantized SCRFD models (e.g. SCRFD-2.5GF / SCRFD-500M) with automatic startup session warm-up.
  * `detect(image, conf_threshold=0.45, nms_threshold=0.4) -> list[DetectedFace]`: Resizes input image, runs inference, decodes anchor offsets via vectorized computations, and filters overlapping detections via NMS.

### 📍 `src/vision/enhancement.py`
* **Functionality:** Surveillance-grade facial illumination normalization pipeline. Implements Retinex algorithms (Single-Scale Retinex, Multi-Scale Retinex, MSRCR with Color Restoration), Gray World White Balance, and Unsharp Masking (USM) to recover facial features under dark, backlit, or severe shadow conditions. Cleaned up to avoid duplicate CLAHE operations.
* **Key Dependencies:** `cv2`, `numpy`
* **Functions:**
  * `single_scale_retinex(img, sigma) -> np.ndarray`: Computes SSR in logarithmic domain.
  * `multi_scale_retinex(img, sigma_list) -> np.ndarray`: Computes multi-scale Retinex average across different Gaussian sigmas.
  * `msrcr(img, sigma_list, G, b, alpha, beta) -> np.ndarray`: Multi-Scale Retinex with Color Restoration.
  * `simplest_color_balance(img, low_clip, high_clip) -> np.ndarray`: Normalizes Retinex pixel intensities to valid 0–255 range.
  * `gray_world_white_balance(img) -> np.ndarray`: Normalizes color temperature.
  * `unsharp_mask(img, sigma, strength) -> np.ndarray`: Identity-preserving sharpening filter.
  * `enhance_face(crop: np.ndarray) -> np.ndarray`: Complete 4-stage sequential restoration chain (White Balance → Retinex → Denoise → USM).

### 📍 `src/vision/faiss_search.py`
* **Functionality:** Thread-safe FAISS vector similarity search engine over 512-dimensional L2-normalized face embeddings. Loads encrypted index artifacts (`faiss_index.bin` + `student_map.json`) in memory via AES-256-GCM decryption keys. Supports single-candidate queries and Top-K batch candidate searches with threshold-based confidence calculation.
* **Key Dependencies:** `faiss`, `numpy`, `json`, `threading`, `src.core.crypto.decrypt_to_memory`
* **Classes / Functions:**
  * `SearchResult`: Dataclass storing student identity details, cosine similarity, confidence score, and match status.
  * `SearchCandidate` / `BatchSearchResult`: Dataclasses for Top-K multi-candidate search returns.
  * `FAISSIndex`: Main thread-safe index wrapper with `search()`, `search_top_k()`, `update()`, and in-memory key decryption helpers.

### 📍 `src/vision/liveness.py`
* **Functionality:** Temporal motion-based anti-spoofing module. Evaluates bounding box center variance and area scaling variance (`var_area` < `max_rigid_variance`) across consecutive track frames to detect micro-movements (breathing, natural head motion) and reject static spoofing (tripod iPads/prints) or rigid hand-held paper/screen replay attacks.
* **Key Dependencies:** `numpy`, `dataclasses`, `logging`
* **Classes / Functions:**
  * `LivenessResult`: Dataclass returning `is_live` boolean, confidence score, and diagnostic status string.
  * `TemporalLivenessChecker`: Evaluates track history bounding box variance over `min_frames` (default 5); rejects zero-variance static spoofs and rigid motion spoofs.

### 📍 `src/vision/engagement.py`
* **Functionality:** RTMPose classroom engagement analytics engine. Processes 17 COCO body keypoints per student to estimate head pose orientation angles (pitch, yaw, roll) and classify attentiveness state (ATTENTIVE vs DISTRACTED).
* **Key Dependencies:** `numpy`, `logging`
* **Classes / Functions:**
  * `ClassroomEngagementAnalyzer`: Main engagement analyzer; exposes `compute_attentiveness(pose_landmarks) -> dict` returning verdict, angles, and confidence score.

### 📍 `src/vision/quality.py`
* **Functionality:** Composite face quality assessment scorer. Computes a normalized quality score `[0, 1]` based on Laplacian blur variance, face pixel resolution, pose symmetry (eye level + nose position), and HSV lighting exposure. Used to reject unsuitable face crops before embedding extraction.
* **Key Dependencies:** `cv2`, `numpy`, `dataclasses`, `logging`
* **Classes / Functions:**
  * `FaceQualityResult`: Dataclass storing composite score, individual metric breakdown, rejection flag, and failure reason.
  * `FaceQualityScorer`: Main quality evaluator; exposes `score(crop, bbox, kps) -> FaceQualityResult`.

---

## 📂 Face Recognition Backbones (`src/recognition/`)

### 📍 `src/recognition/__init__.py`
* **Functionality:** Package initialization file marking `src/recognition` as a Python package.
* **Key Dependencies:** None
* **Functions:** None

### 📍 `src/recognition/recognizer.py`
* **Functionality:** MobileFaceNet and InsightFace face recognition backbone wrapper built on ONNX Runtime. Converts aligned 112×112 BGR face crops into 512-dimensional L2-normalized feature embeddings. Supports batch inference with automatic startup session warm-up.
* **Key Dependencies:** `onnxruntime`, `numpy`, `logging`
* **Classes / Functions:**
  * `InsightFaceRecognizer`: Base class loading ONNX models (e.g. `w600k_mbf.onnx`), configuring session execution providers, performing session warm-up, and extracting embeddings.
  * `get_embedding(aligned_face, normalize=True) -> np.ndarray`: Preprocesses crop and executes ONNX session to return unit-normalized 512-D float32 vector.
  * `get_embeddings_batch(aligned_faces) -> np.ndarray`: Batch embedding inference.

### 📍 `src/recognition/ensemble.py`
* **Functionality:** Dual/Triple Model Ensemble Recognition System (`EnsembleFaceSystem`). Integrates AdaFace/ArcFace PyTorch models, MobileFaceNet ONNX models, and FaRL ViT backbones into a unified decision engine. Supports Test-Time Augmentation (TTA with horizontal flips), Retinex enhancement blending, dual FAISS index queries, and majority-vote candidate scoring.
* **Key Dependencies:** `torch`, `torchvision`, `cv2`, `faiss`, `numpy`, `PIL`, `src.vision.enhancement`, `src.recognition.recognizer`, `src.vision.faiss_search`
* **Classes / Functions:**
  * `MatchResult`: Dataclass storing ensemble match outcome, student info, confidence score, and error margin.
  * `EnsembleFaceSystem`: Main ensemble engine loading multiple backbones and dual FAISS indices, executing TTA inference, and calculating weighted candidate consensus.

### 📍 `src/recognition/farl.py`
* **Functionality:** FaRL (Face Representation Learning) ViT-Base ONNX backbone module. Uses a CLIP-style Vision Transformer pre-trained on 20M face images (`LAIONFace-20M`) to extract 512-D embeddings capturing semantic appearance landmarks. Provides graceful fallback returning zero vectors when the model file is absent.
* **Key Dependencies:** `onnxruntime`, `cv2`, `numpy`, `logging`
* **Classes / Functions:**
  * `_build_ort_session(model_path, session_opts)`: Helper constructing ONNX Runtime session with graph optimizations.
  * `FaRLRecognizer`: Class managing FaRL model inference with fallback safety.

---

## 📂 Multi-Object Tracking (`src/tracking/`)

### 📍 `src/tracking/__init__.py`
* **Functionality:** Package initialization file marking `src/tracking` as a Python package.
* **Key Dependencies:** `None`
* **Functions:** None

### 📍 `src/tracking/capture.py`
* **Functionality:** Threaded multi-camera video stream ingestion module. Manages dedicated `RTSPCameraThread` instances per RTSP/USB camera stream with bounded frame queues and silent auto-reconnection logic on stream disruption.
* **Key Dependencies:** `cv2`, `numpy`, `queue`, `threading`, `time`, `dataclasses`
* **Classes / Functions:**
  * `Frame`: Dataclass storing camera ID, frame number, timestamp, and BGR image array.
  * `RTSPCameraThread`: Threaded reader reading frames from OpenCV `VideoCapture` into a queue, dropping stale frames on backpressure.
  * `MultiCameraCapture`: Orchestrator starting and stopping multiple camera threads.

### 📍 `src/tracking/multi_cam_fusion.py`
* **Functionality:** Cross-Camera Re-ID & Spatial Track Fusion Engine (`CrossCameraTrackFusionEngine`). Consolidates track IDs across overlapping camera streams by computing cosine similarity between feature vectors, merging trajectories into a unified global track ID to eliminate duplicate evidence logging.
* **Key Dependencies:** `math`, `logging`
* **Classes:** `CrossCameraTrackFusionEngine`

### 📍 `src/tracking/tracker.py`
* **Functionality:** ByteTrack multi-object tracking implementation using Kalman filtering and Hungarian linear assignment algorithm. Tracks face bounding boxes across consecutive frames, maintaining identity persistence, track age, candidate recognition votes, quality history, and frame skipping ("track coasting"). Includes robust NaN/negative area drift protection during Kalman predict steps.
* **Key Dependencies:** `numpy`, `scipy.optimize.linear_sum_assignment`, `src.vision.detector.DetectedFace`, `dataclasses`
* **Classes / Functions:**
  * `Track`: Dataclass storing track state (`tentative`, `confirmed`, `lost`), bounding box, keypoints, associated student identity, recognition status, and temporal vote history. Includes Kalman state and covariance matrices with negative-value guards.
  * `ByteTracker`: Multi-object tracker maintaining active tracks, predicting Kalman states, matching high-confidence and low-confidence detections via IoU matrices, and updating track identities.

