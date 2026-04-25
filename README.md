# SmartClass Attendance System v3.0

A production-grade, surveillance-level face recognition pipeline designed to handle severe real-world constraints: long-distance group photos, motion blur, partial occlusion, and poor lighting.

## 🚀 Target Architecture (Real-World Ready)

Unlike standard frame-inference models, V3 tracks and fuses identities globally, processing evidence *across time and cameras* to achieve maximum recognition recall. 

```text
Camera / Image Input
        ↓
Multi-Scale Face Detection (Tiny-face optimized SCRFD/RetinaFace)
        ↓
Face Tracking (ByteTrack temporal aggregation)
        ↓
Face Quality Assessment (blur, pose, occlusion)
        ↓
Face Alignment (112x112 warping)
        ↓
Adaptive Enhancement Pipeline
   ├─ Real-ESRGAN (if tiny face)
   ├─ MSRCR Retinex (if deep shadows)
   └─ CLAHE (if low contrast)
        ↓
Dual-Model Embedding Engine (AdaFace + MobileFaceNet + TTA)
        ↓
FAISS Search (Top-K KNN Voting)
        ↓
Global Identity Evidence Engine (Track + Global Fusion)
        ↓
Adaptive Threshold Decision Engine
        ↓
Redis / SQLite Event Bus
```

## 🧠 High-Impact Capabilities (The V3 Engine)

### 1. Global Identity Evidence Engine
Moves away from frame-first inference to identity-first inference. Pools detection evidence across ALL tracks and frames for a single identity. Decisions are made using statistical consensus rather than a single perfect frame.

### 2. Face Quality Weighted Recognition
Final similarity scores are dynamically weighted by the face size and quality (`quality_score ∈ [0,1]`). Tiny faces (<60px) and blurry crops have reduced voting power to prevent false positives.

### 3. Dynamic Enhancement Routing
Faces are routed through specialized enhancement blocks based on image quality:
* **Dark/Shadowed?** Apply Multi-Scale Retinex with Color Restoration (MSRCR)
* **Low Contrast?** Apply Per-face CLAHE
* **Tiny/Blurry?** Apply Identity-preserving Super Resolution
* **Clear?** Process raw image directly

### 4. KNN Identity Voting
Instead of trusting the single Top-1 FAISS hit, embeddings are evaluated across the **Top-5 candidates** (k=5). Identity is established by accumulating similarity weight across multiple variants.

### 5. Temporal Aggregation
Aggregates similarity scores across a sliding window per track. Faces must be consistently verified across 3-5 stable frames without identity switching before Attendance is marked.

### 6. Adaptive Thresholds
Thresholds dynamically adjust based on accrued evidence stringency:
* 1 frame evidence: `0.60` threshold
* 2 frames evidence: `0.50` threshold
* 4+ frames evidence: `0.40` threshold

### 7. Offline Resilience Engine
If network conditions fail, `event_sender.py` buffers encrypted records within a local `SQLite Offline Queue`. Ensures zero biometric data drops for Edge Nodes operating in inconsistent 5G/Wi-Fi environments.

---

## 🛠 Tech Stack

| Component | Technology | Purpose |
| --- | --- | --- |
| **Edge Hardware** | RPi5 (8GB) / Intel NUC | Runs local inference pipeline in each room. |
| **Detection Model** | `SCRFD-2.5G` (Multi-scale) | Tiny-face detection optimized for heavy crowds. |
| **Recognition Model** | `AdaFace ViT-Base` + `MobileFaceNet` | State-of-the-art dual ensemble handling wild variations. |
| **Tracking Model** | `ByteTrack` | Persistent spatial bounding box tracking. |
| **Vector DB** | `FAISS` | Handles local multi-variant embedding indices. |
| **Message Broker** | `Redis Streams` | Guarantees central delivery of attendance events. |

---

## 🚀 Running the Pipeline

**1. Install Dependencies**
```bash
conda env create -f environment.yml
conda activate attendance
```

**2. Deploy Local Master Bundle**
```bash
powershell -ExecutionPolicy Bypass -File scripts/apply_deploy_bundle.ps1 -BundleZip data/deploy/latest_bundle.zip -SectionKey AIML_Y3_D -DataDir data
```

**3. Start the Inference Pipeline (Live / Webcam)**
```bash
python src/main_pipeline.py --config config/edge_config.yaml
```

**4. Run Automated Batch Testing**
```bash
python scripts/test_event_attendance.py --config config/edge_config.yaml
```

## Section Scanner Workflow

The web application now supports section-scoped face attendance from the attendance page.

1. Open the attendance screen and choose the target branch, year, and section.
2. Launch the scanner from the camera shortcut.
3. Allow location access so the client can validate the campus geofence.
4. Capture a live frame or upload a group photo for section-aware attendance marking.

If a section-specific FAISS index is missing, the API can fall back to the master index and faculty can trigger an index sync from the scanner UI.

## 🔐 Compliance & Security
**DPDP Act 2023 Compliant:**
* **No Video Retention:** Raw frames are processed in `<15ms` and immediately purged from RAM.
* **Biometric Irreversibility:** Extracts unidirectional 512-dimensional float arrays.
* **Network Isolation:** mTLS + VLAN boundary to Central Server.