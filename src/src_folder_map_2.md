# Repository Map — Core Edge Infrastructure, Decision Engine, & Docker Utilities

> **Part 2 of 2** — This file documents core edge node infrastructure (`src/core/`), decision & verification engines (`src/decision/`), and container deployment scripts (`src/Docker/`).
> See `src_folder_map.md` for vision detectors, face recognizers, multi-camera capture, ByteTrack multi-object tracking, and the main pipeline orchestrator (`src/main_pipeline.py`).

---

## 📂 Core Edge Infrastructure (`src/core/`)

### 📍 `src/core/__init__.py`
* **Functionality:** Package initialization file marking `src/core` as a Python package.
* **Key Dependencies:** None
* **Functions:** None

### 📍 `src/core/crypto.py`
* **Functionality:** AES-256-GCM encryption and decryption utilities for securing FAISS vector index files (`faiss_index.bin`) and master encryption key artifacts both in memory (`/dev/shm`) and on disk.
* **Key Dependencies:** `cryptography.hazmat.primitives.ciphers.aead.AESGCM`, `os`
* **Functions:**
  * `encrypt_bytes(plaintext: bytes, key: bytes) -> bytes`: Encrypts data with AES-256-GCM and prepends a 12-byte random nonce.
  * `decrypt_bytes(payload: bytes, key: bytes) -> bytes`: Decrypts nonce-prefixed AES-256-GCM ciphertext bytes.
  * `encrypt_file(input_path: str, output_path: str, key: bytes) -> None`: Reads file, encrypts contents, and writes ciphertext file.
  * `decrypt_to_memory(file_path: str, key: bytes) -> bytes`: Reads encrypted file and decrypts directly to an in-memory byte buffer.

### 📍 `src/core/event_sender.py`
* **Functionality:** Three-tier guaranteed delivery pipeline for edge attendance events (`AttendanceEvent`). Delivers events to central server via Redis Streams (`XADD` to `attendance_events`), falls back to mTLS HTTP POST API requests on Redis failure, and buffers offline events to an encrypted local SQLite database (`data/offline_queue.db`) for automatic retry upon reconnection.
* **Key Dependencies:** `redis`, `sqlite3`, `ssl`, `urllib.request`, `hashlib`, `hmac`, `json`, `threading`
* **Classes / Functions:**
  * `AttendanceEvent`: Dataclass defining event payload (device_id, room_id, student_id, confidence, timestamp, session_id, camera_id, processing_basis).
  * `EventSender`: Core three-tier sender managing Redis streams, HTTP POST requests with HMAC-SHA256 signature verification, local SQLite buffering, and background retry loops.

### 📍 `src/core/metrics.py`
* **Functionality:** Prometheus metrics exporter for edge node hardware and pipeline monitoring. Exposes an HTTP metrics server on port 9100 for Prometheus scraping. Tracks pipeline FPS, face detection latency, recognition latency, active track count, CPU temperature, memory usage, offline event queue size, and mobile bridge requests (success, failure count by reason, total).
* **Key Dependencies:** `prometheus_client`, `psutil`, `redis`, `http.server`
* **Functions:**
  * `start_metrics_server(port=9100)`: Starts Prometheus HTTP server thread on specified port.
  * `update_pipeline_metrics(fps, num_faces, num_recognized, detect_ms, recog_ms, active_tracks)`: Updates live pipeline Prometheus gauges.
  * `update_health_state(cpu_temp, memory_pct, offline_queue_size)`: Updates edge hardware health gauges.
  * `_counter(name, doc, labelnames)`: Generates custom counters supporting labels (e.g. for mobile failures breakdown).

### 📍 `src/core/mobile_bridge.py`
* **Functionality:** Lightweight HTTP bridge server for mobile selfie attendance submissions (`MobileBridge`). Runs a multi-threaded `ThreadingHTTPServer` on port 8080 (exposed on port 8090). Performs secure client JWT verification, WGS-84 campus geofence validation, face quality check filtering (`FaceQualityScorer`), and FAISS search, reporting events to `EventSender` and telemetry to Prometheus.
* **Key Dependencies:** `cv2`, `numpy`, `base64`, `json`, `math`, `socketserver`, `src.core.event_sender.AttendanceEvent`, `src.vision.alignment.align_face`, `src.vision.quality.FaceQualityScorer`, `src.core.metrics`
* **Classes / Functions:**
  * `MobileBridge`: Multi-threaded HTTP bridge server enforcing auth, geofencing, and selfie quality thresholds.
  * `ThreadingHTTPServer`: Multi-threaded socket-based HTTP server wrapper.
  * `_decode_and_verify_jwt(token, secret)`: Decodes and verifies HS256 JWTs using standard library only.
  * `_is_within_campus(lat, lon, radius)`: WGS-84 haversine coordinate check against authorized campus anchors.

### 📍 `src/core/attestation.py`
* **Functionality:** Ed25519 Cryptographic Hardware Device Attestation (`DeviceAttestationSigner`). Signs edge node event payloads using local hardware keys (TPM / Ed25519) to prove payload authenticity and prevent rogue device event spoofing.
* **Key Dependencies:** `cryptography.hazmat.primitives.asymmetric.ed25519`, `base64`, `json`
* **Classes:** `DeviceAttestationSigner`

### 📍 `src/core/ota_index_manager.py`
* **Functionality:** Atomic OTA FAISS Index Manager & Auto-Rollback Engine (`OTAIndexManager`). Manages vector index updates with SHA-256 checksum verification, stage loading, and automatic rollback to `index.bin.bak` if update validation fails.
* **Key Dependencies:** `hashlib`, `shutil`, `smartclass_common.faiss_search`
* **Classes:** `OTAIndexManager`

### 📍 `src/core/sync.py`

* **Functionality:** Background edge node synchronization client (`SyncClient`). Periodically polls central server API for timetable schedule updates and FAISS index/key updates over mTLS. Listens on Redis pub/sub (`faiss_update`) for real-time enrollment updates and performs thread-safe in-memory hot-swapping of FAISS index references (`FaissIndexRef`).
* **Key Dependencies:** `urllib.request`, `hashlib`, `json`, `threading`, `src.core.crypto`
* **Classes / Functions:**
  * `FaissIndexRef`: Thread-safe mutable wrapper around active FAISS index and student map objects.
  * `SyncClient`: Manages background polling loops for timetable configs and FAISS index bundles, hot-swapping memory references.

---

## 📂 Decision & Verification Engines (`src/decision/`)

### 📍 `src/decision/__init__.py`
* **Functionality:** Package initialization file marking `src/decision` as a Python package.
* **Key Dependencies:** None
* **Functions:** None

### 📍 `src/decision/evidence.py`
* **Functionality:** Global identity evidence fusion engine (`IdentityEvidenceEngine`). Aggregates Top-K FAISS similarity scores and candidate votes across multiple tracks and video frames over time, preventing single-frame decision failures on blurry, distant, or backlit faces. Uses face size quality weighting and a memory-bounded pool cap (500 student IDs) with LRU eviction.
* **Key Dependencies:** `time`, `collections.defaultdict`, `logging`
* **Classes / Functions:**
### 📍 `src/decision/evidence_logger.py`
* **Functionality:** Non-blocking thread-safe evidence dataset log emitter (`EvidenceLogger`). Appends structured 9-feature evaluation records (`faiss_top1_sim`, `top1_top2_margin`, `track_age_frames`, `laplacian_blur_var`, `pitch_angle`, `yaw_angle`, `hsv_exposure`, `liveness_score`, `past_attendance_prob`) to `data/evidence_training.jsonl` via background daemon queue.
* **Key Dependencies:** `queue`, `threading`, `json`, `pathlib`
* **Classes / Functions:**
  * `EvidenceLogger`: Non-blocking daemon worker queue writer logging features for GBDT training under <0.5ms per-frame overhead.

### 📍 `services/app/src/decision/review_queue.py` -> `src/decision/review_queue.py`

* **Functionality:** Borderline recognition candidate review queue (`ReviewQueue`). When a face recognition confidence score falls in the uncertain band (e.g. 0.40–0.55), appends candidate details to a persistent JSONL log (`data/review_queue.jsonl`) and saves JPEG face crops to disk for manual operator review or VLM verification.
* **Key Dependencies:** `cv2`, `numpy`, `json`, `pathlib`, `dataclasses`
* **Classes / Functions:**
  * `ReviewCandidate` / `ReviewEntry`: Dataclass representations of queued borderline recognition candidates.
  * `ReviewQueue`: Manages JSONL appending and JPEG face crop saving to disk.

### 📍 `src/decision/vlm_reviewer.py`
* **Functionality:** Async Vision-Language Model (VLM) face verification judge (`VLMReviewer`). Uses InternVL2-2B (INT4-quantized) running in a background worker thread to resolve borderline recognition cases by comparing live 112×112 face crops against enrolled student photos ("Are these two face images the same person?"). Injects confidence boosts/penalties into `IdentityEvidenceEngine`.
* **Key Dependencies:** `threading`, `queue`, `dataclasses`, `transformers` (optional)
* **Classes / Functions:**
  * `VLMReviewer`: Async background worker managing InternVL2-2B model loading, image pair preprocessing, VLM chat inference, and callback dispatching. Falls back gracefully if VLM model is unavailable.

---

## 📂 Deployment Utilities (`src/Docker/`)

### 📍 `src/Docker/ota_update.sh`
* **Functionality:** Over-the-Air (OTA) container update bash script for edge nodes. Fetches target container image from GHCR registry, compares image digests, executes zero-downtime container replacement (`docker compose down && docker compose up -d`), monitors edge metrics health endpoint (`http://localhost:9100/metrics`), performs automatic rollback to previous container image tag if health checks fail within 30 seconds, and publishes update events to Redis stream (`ota_events`).
* **Key Dependencies:** `bash`, `docker`, `docker compose`, `curl`, `redis-cli`
* **Functions:**
  * `log()`: Writes timestamped logs to `/var/log/smartclass_ota.log`.
  * `redis_emit()`: Emits OTA execution status events to Redis stream `ota_events`.
  * `rollback()`: Restores previous image tag and verifies service health.
  * `main()`: Script entrypoint inspecting digests, pulling images, triggering restart, and checking health status.

---

## 📂 Core Edge Autonomous Monitoring & Healing (`src/core/`)

### 📍 `src/core/edge_daemon.py`
* **Functionality:** Agent 6 — Autonomous Self-Healing Edge Agent Daemon. Monitors edge camera stream connectivity, local SQLite WAL database queue health, and synchronizes FAISS vector deltas dynamically via Redis.
* **Key Dependencies:** `langgraph`, `src.core.edge_tools`
* **Functions:**
  * `run_edge_daemon_loop(...)`: Standalone edge daemon loop executing health checks and self-healing actions.

### 📍 `src/core/edge_tools.py`
* **Functionality:** Diagnostics tools for the edge daemon. RTSP connection checkers and SQLite queue index recovery tools.
* **Tool Classes:** `RTSPStreamHealthCheckTool`, `SQLiteQueueRepairTool`

