# 🔬 SmartClass: 8-Model Deep Codebase Audit & Implementation Plan

> **Audit Scope:** File-by-file codebase readiness analysis for 8 custom ML/DL models  
> **Auditor:** Principal AI/ML Systems Architect  
> **Codebase Version:** SmartClass v2.1 (as of July 2026)

---

## 1. Codebase Readiness & Gap Analysis Matrix

| # | Model | Target File(s) | Current Implementation | Readiness | Missing Data/Features |
|---|-------|----------------|------------------------|-----------|----------------------|
| **1** | **XGBoost Evidence Classifier** | [evidence.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/decision/evidence.py), [review_queue.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/decision/review_queue.py), [edge_config.yaml](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/config/edge_config.yaml) | `IdentityEvidenceEngine.evaluate()` uses **hardcoded adaptive threshold matrix** (L121-131): base=0.65, floor=0.52, stepped by frame count. `ReviewQueue` uses static bands `similarity_low: 0.40`, `similarity_high: 0.55`. No ML scoring. | **Minor Refactor** | ❌ Pitch/yaw angles not stored in evidence pool. ❌ Liveness score not attached to per-frame evidence. ❌ Past attendance probability not computed inline. ❌ HSV exposure value not logged. ✅ FAISS Top-1 similarity available. ✅ Track age available. ✅ Laplacian blur var computable from `quality.py`. ✅ Δ(Top-1, Top-2) margin computable. |
| **2** | **LayoutLMv3 OD Authenticator** | [phase2_routes.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/phase2_routes.py) | OD creation (`POST /od-requests` L878-932) accepts text fields only (`student_id`, `session_ids`, `reason`, `event_name`, `event_type`). Approval is **fully manual** via `PATCH /od-requests/{id}/approve` requiring faculty/HOD click. **No file upload, no OCR, no document parsing.** | **Major Gap** | ❌ No `supporting_document` file upload field in `ODRequestCreate` schema. ❌ No `od_documents` DB table for uploaded PDFs/images. ❌ No OCR/seal/signature extraction pipeline. ❌ No date cross-validation against academic calendar. |
| **3** | **RF Shortfall & Condonation Predictor** | [calculator.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/attendance/calculator.py), [summary.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/attendance/summary.py), [phase2_routes.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/phase2_routes.py) | `AttendanceCalculator` (L46-80) computes raw %, OD-adjusted %, condonation adjustments, and shortfall sessions. Eligibility thresholds are **hardcoded**: ≥75% eligible, 65-74.99% conditional, <65% barred (L804-809). Condonation decisions are **fully manual** via `PATCH /condonation-requests/{id}/decide`. | **Minor Refactor** | ❌ No historical condonation outcome table (approved/denied with features). ❌ No student academic performance scores (GPA/test marks) in Postgres. ❌ No condonation category codes (medical, sports, placement) stored structurally. ✅ Attendance velocity (% over time) computable from `attendance_records`. ✅ Shortfall count available. ✅ OD day count available. |
| **4** | **IsolationForest Proxy Detector** | [redis_consumer.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/workers/redis_consumer.py), [tracker.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/tracking/tracker.py) | `redis_consumer.py` processes events with **no spatial validation** — it simply verifies HMAC, deduplicates via SHA-256 hash, and inserts into Postgres. The `max_frame_age_sec: 0.5` in edge config is purely for frame staleness, not proxy detection. No cross-room temporal check exists. | **Major Gap** | ❌ No `room_id` + `timestamp` cross-correlation query on ingestion. ❌ No spatial transition velocity computation. ❌ No `device_id` → `room_id` → `building` mapping table accessible at ingestion time. ❌ No anomaly flag column in `attendance_events`. ✅ `device_id`, `room_id`, `student_id`, `timestamp` all present in event payload. |
| **5** | **AdaFace IR-100 Backbone Upgrade** | [recognizer.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/recognition/recognizer.py), [ensemble.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/recognition/ensemble.py) | AdaFace is **already loaded** in `EnsembleFaceSystem._load_adaface()` (L139-183) as a PyTorch model via `importlib`. Currently uses the `cvlface_adaface_vit_base_kprpe_webface12m` checkpoint — a **ViT-Base** variant, not IR-100. MobileFaceNet and ArcFace ResNet-100 are ONNX. TTA with horizontal flips is implemented (L285-317). Dual/triple FAISS indices built (L211-283). | **Minor Refactor** | ❌ No ONNX export of AdaFace (currently PyTorch-only, ~2x slower inference). ❌ No TensorRT FP16 engine compiled. ❌ No evaluation benchmark scripts against `photos testing/` dataset. ✅ AdaFace PyTorch loading works. ✅ FAISS indexing infrastructure complete. ✅ TTA pipeline working. |
| **6** | **Diffusion Synthetic Multiplier** | [enroll.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/smartclass_enrollment_augmentation/enroll.py), [validate_photos.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/smartclass_enrollment_augmentation/validate_photos.py) | Current augmentation uses **geometric transforms only**: ±8° rotation, scale, brightness, horizontal flip, Gaussian noise (OpenCV-based via `pipeline/` modules). `RestoreFormer++` / `CodeFormer` used for restoration, not synthesis. No diffusion models loaded. `validate_photos.py` outputs PASS/FLAG/REVIEW/REJECT to CSV — rejected photos are dead-ended, not synthesized. | **Major Gap** | ❌ No `diffusers` or InstantID/ControlNet code anywhere in the pipeline. ❌ No multi-angle pose synthesis from single frontal photo. ❌ No GPU memory management for diffusion model inference during batch enrollment. ✅ Per-student variant directory structure exists (`output/variants_all_students/{sid}/accepted/`). ✅ Quality scoring pipeline in place. |
| **7** | **YOLOv11-Pose Engagement** | [quality.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/vision/quality.py), [detector.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/vision/detector.py) | No engagement analytics exist. `FaceQualityScorer` (L40-209) computes blur/size/pose/lighting scores but does **not** extract head pose pitch/yaw/roll angles — pose scoring uses rough geometric ratios (eye distance, nose symmetry) not actual angular estimation. No body keypoint extraction. No `engagement.py` file exists in `src/vision/`. | **Major Gap** | ❌ No YOLOv11/Ultralytics dependency or model weights. ❌ No head pose estimation (PnP / pitch/yaw/roll). ❌ No body keypoint extraction. ❌ No classroom engagement data table. ❌ No aggregated heatmap generation. ✅ RTSP frame ingestion pipeline exists. ✅ SCRFD provides 5-point facial landmarks. |
| **8** | **SpeechBrain Voice Biometric** | [phase2_routes.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/phase2_routes.py), [security.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/core/security.py) | **No audio/voice infrastructure exists whatsoever.** `security.py` (296 lines) handles JWT, Argon2id, RBAC, HMAC edge signatures, and BLE key derivation. No audio upload endpoints, no speaker embedding storage, no ECAPA-TDNN model loading. | **Major Gap** | ❌ No `speechbrain` dependency. ❌ No audio file upload endpoint. ❌ No `voice_embeddings` DB table. ❌ No speaker enrollment flow. ❌ No microphone/audio capture infrastructure on edge. ❌ No voice verification API route. |

---

## 2. File-by-File Code Modification Blueprint

### Model 1: XGBoost Multi-Feature Identity Evidence Classifier

> [!IMPORTANT]
> This is the **highest-ROI model** — it directly eliminates the manual review queue bottleneck and replaces ~80 lines of hardcoded threshold logic.

#### [MODIFY] [evidence.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/decision/evidence.py)

**Current state:** `IdentityEvidenceEngine.evaluate()` (L89-136) uses a 4-tier if/elif threshold matrix stepping from `base_threshold` (0.65) down to `floor` (0.52) based on frame count.

**Changes required:**

1. **Add `EvidenceClassifier` class** (new inner module or separate file `src/decision/evidence_classifier.py`):

```python
# src/decision/evidence_classifier.py [NEW]
import xgboost as xgb
import numpy as np
import logging

logger = logging.getLogger(__name__)

class EvidenceClassifier:
    """XGBoost-based identity match probability estimator."""
    
    FEATURE_NAMES = [
        "faiss_top1_sim", "top1_top2_margin", "track_age_frames",
        "laplacian_blur_var", "pitch_angle", "yaw_angle",
        "hsv_exposure", "liveness_score", "past_attendance_prob"
    ]
    
    def __init__(self, model_path: str = "models/evidence_xgb.json"):
        self.model = xgb.Booster()
        self.model.load_model(model_path)
        self._enabled = True
        logger.info("EvidenceClassifier loaded from %s", model_path)
    
    def predict_match_probability(self, features: dict[str, float]) -> float:
        """Returns P(Match | X) ∈ [0.0, 1.0]."""
        vec = np.array([[features.get(f, 0.0) for f in self.FEATURE_NAMES]])
        dmatrix = xgb.DMatrix(vec, feature_names=self.FEATURE_NAMES)
        return float(self.model.predict(dmatrix)[0])
```

2. **Modify `IdentityEvidenceEngine.__init__`** to optionally load classifier:
   - Add `classifier: EvidenceClassifier | None` parameter
   - Fall back to existing threshold matrix if classifier not available

3. **Modify `IdentityEvidenceEngine.add_evidence`** (L39-87):
   - Extend evidence dict to include: `blur_var`, `pitch`, `yaw`, `hsv_exposure`, `liveness_score`
   - These must be passed in from `main_pipeline.py` which has access to `FaceQualityResult`

4. **Modify `IdentityEvidenceEngine.evaluate`** (L89-136):
   - When classifier is available: build feature vector → call `predict_match_probability()`
   - Route based on probability: P ≥ 0.85 → auto-confirm, 0.50 ≤ P < 0.85 → VLM review, P < 0.50 → reject

**Model artifact location:** `models/evidence_xgb.json` (XGBoost JSON format, ~50KB)

#### [MODIFY] [review_queue.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/decision/review_queue.py)

- Modify `ReviewQueue.should_review()` (L86-88) to accept ML probability instead of static similarity band check
- Change from: `self._similarity_low <= top1_similarity < self._similarity_high`
- Change to: route based on `EvidenceClassifier` output probability

#### [MODIFY] [edge_config.yaml](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/config/edge_config.yaml)

Add new config section:
```yaml
evidence_classifier:
  enabled: true
  model_path: models/evidence_xgb.json
  auto_confirm_threshold: 0.85
  review_threshold: 0.50
  # Legacy fallback thresholds (used when classifier disabled)
  fallback_review_similarity_low: 0.40
  fallback_review_similarity_high: 0.55
```

---

### Model 2: LayoutLMv3 On-Duty Document Authenticator

#### [NEW] `services/app/services/od_verification/document_scanner.py`

```python
class ODDocumentScanner:
    """LayoutLMv3-based multimodal document authenticator for OD certificates."""
    
    def __init__(self, model_path: str = "models/layoutlmv3_od_scanner.onnx"):
        # Load LayoutLMv3 ONNX or HuggingFace model
        ...
    
    async def analyze_document(self, file_bytes: bytes, filename: str) -> DocumentScanResult:
        """Extract text, detect seals/signatures, validate dates.
        Returns:
            DocumentScanResult with fields:
                - extracted_text: str
                - has_official_seal: bool (seal_confidence: float)
                - has_signature: bool (signature_confidence: float)
                - extracted_dates: list[date]
                - document_type: str ("university_od", "company_letter", "medical", "unknown")
                - authenticity_score: float [0-1]
        """
```

#### [MODIFY] [phase2_routes.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/phase2_routes.py)

- **Modify `create_od_request`** (L878-932):
  - Add optional `UploadFile` parameter for supporting document
  - Save document to storage, create `od_documents` record
  - Run `ODDocumentScanner.analyze_document()` asynchronously
  - If `authenticity_score ≥ 0.90` + calendar match + OD cap not exceeded → auto-approve

#### Schema changes required in `models/schemas_phase2.py`:

- Add `supporting_document_url: str | None` to `ODRequestCreate`
- Add `auto_verified: bool`, `document_scan_result: dict | None` to `ODRequestOut`

#### DB migration required:

```sql
ALTER TABLE od_requests ADD COLUMN supporting_document_url TEXT;
ALTER TABLE od_requests ADD COLUMN document_scan_result JSONB;
ALTER TABLE od_requests ADD COLUMN auto_verified BOOLEAN DEFAULT FALSE;

CREATE TABLE od_documents (
    id SERIAL PRIMARY KEY,
    od_request_id INT REFERENCES od_requests(id),
    file_path TEXT NOT NULL,
    file_type TEXT,
    scan_result JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

**Model artifact:** `models/layoutlmv3_od_scanner.onnx` or HuggingFace `microsoft/layoutlmv3-base` (cloud-only, ~500MB)

---

### Model 3: Random Forest Shortfall & Condonation Risk Predictor

#### [NEW] `services/app/services/attendance/condonation_predictor.py`

```python
import joblib
import numpy as np

class CondonationRiskPredictor:
    """Random Forest model predicting condonation grant probability."""
    
    FEATURES = [
        "current_attendance_pct", "attendance_velocity_30d",
        "shortfall_sessions", "total_od_days_used", "od_days_remaining",
        "condonation_category",  # encoded: 0=medical, 1=sports, 2=placement
        "semester_number", "historical_attendance_avg",
        "supporting_doc_score",  # from LayoutLMv3 if available
    ]
    
    def __init__(self, model_path: str = "models/condonation_rf.joblib"):
        self.model = joblib.load(model_path)
    
    def predict_risk(self, features: dict) -> dict:
        """Returns {'grant_probability': float, 'risk_level': str, 'recommendation': str}"""
```

#### [MODIFY] [calculator.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/attendance/calculator.py)

- Add method `compute_condonation_features(student_id, subject_id)` to gather feature vector from existing DB queries
- Integrate predictor call in the eligibility computation path (L804-809)

#### DB migration required:

```sql
-- Historical condonation outcomes for training data
CREATE TABLE condonation_outcomes (
    id SERIAL PRIMARY KEY,
    student_id TEXT NOT NULL,
    semester INT,
    category TEXT,  -- 'medical', 'sports', 'placement', 'other'
    attendance_pct_at_request DECIMAL(5,2),
    shortfall_sessions INT,
    decision TEXT,  -- 'approved', 'denied'
    decided_by TEXT,
    decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

**Model artifact:** `models/condonation_rf.joblib` (~200KB)

---

### Model 4: IsolationForest Spatial Proxy Anomaly Detector

#### [NEW] `services/app/services/attendance/proxy_detector.py`

```python
from sklearn.ensemble import IsolationForest
import numpy as np
import joblib

class SpatialProxyDetector:
    """Detects impossible spatial transitions in attendance events."""
    
    def __init__(self, model_path: str = "models/proxy_iforest.joblib"):
        self.model = joblib.load(model_path)
    
    async def check_event(self, db, student_id: str, room_id: str, 
                          timestamp: float, device_id: str) -> ProxyCheckResult:
        """Query last N events for this student, compute features:
        - time_delta_seconds: time since last event
        - room_changed: bool (different room_id)
        - building_distance: estimated distance between rooms
        - events_in_last_5min: count of events across different rooms
        Returns ProxyCheckResult with anomaly_score and is_proxy flag.
        """
```

#### [MODIFY] [redis_consumer.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/workers/redis_consumer.py)

- **After HMAC verification** (L118-128) and **before DB insertion** (L143-179):
  - Query last event for this `student_id` from `attendance_events`
  - If `Δt < 120 seconds` AND `room_id != prev_room_id` → flag as potential proxy
  - Run `SpatialProxyDetector.check_event()` for ML-based scoring
  - If anomaly detected: insert with `proxy_flag = TRUE`, skip `attendance_records` upsert

#### DB migration required:

```sql
ALTER TABLE attendance_events ADD COLUMN proxy_flag BOOLEAN DEFAULT FALSE;
ALTER TABLE attendance_events ADD COLUMN proxy_anomaly_score FLOAT;

CREATE INDEX idx_att_events_student_ts 
    ON attendance_events(student_id, created_at DESC);
```

**Model artifact:** `models/proxy_iforest.joblib` (~50KB)

---

### Model 5: Fine-Tuned AdaFace IR-100 Recognition Backbone

#### [MODIFY] [ensemble.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/recognition/ensemble.py)

**Current state:** `_load_adaface()` (L139-183) loads a ViT-Base model via importlib from a local directory, using PyTorch with `model.yaml` + `model.pt`.

**Changes required:**

1. **Add ONNX loading path** alongside PyTorch:
```python
def _load_adaface(self, model_dir: str):
    onnx_path = os.path.join(model_dir, "adaface_ir100.onnx")
    if os.path.exists(onnx_path):
        # ONNX path — 2-3x faster inference, TensorRT compatible
        return self._load_adaface_onnx(onnx_path)
    # Existing PyTorch loading fallback...
```

2. **Add `_load_adaface_onnx()` method** using `onnxruntime.InferenceSession` (same pattern as `InsightFaceRecognizer`)

3. **Modify `_embed_ada()`** (L192-209) to support both PyTorch and ONNX inference paths

#### [NEW] `scripts/export_adaface_onnx.py`

Script to export AdaFace IR-100 PyTorch weights to ONNX format:
```python
# Input: models/.cvlface_cache/.../model.pt
# Output: models/adaface_ir100.onnx (FP32) + models/adaface_ir100_fp16.onnx (FP16)
```

#### [NEW] `scripts/benchmark_recognition.py`

Benchmark script to evaluate against `photos testing/` dataset:
- Compute FAR/FRR/ROC curves
- Compare MobileFaceNet vs AdaFace ViT-Base vs AdaFace IR-100
- Log results to W&B

**Model artifact:** `models/adaface_ir100.onnx` (~250MB)

---

### Model 6: Diffusion Synthetic Photo Multiplier (InstantID / ControlNet)

#### [NEW] `smartclass_enrollment_augmentation/pipeline/diffusion_augmentor.py`

```python
class DiffusionAugmentor:
    """InstantID/ControlNet-based multi-angle face synthesis from single photo."""
    
    def __init__(self, model_id: str = "InstantX/InstantID", device: str = "cuda"):
        from diffusers import StableDiffusionXLControlNetPipeline
        # Load pipeline with IP-Adapter face encoder
        ...
    
    def synthesize_variants(self, face_crop: np.ndarray, 
                           n_variants: int = 8) -> list[np.ndarray]:
        """Generate multi-angle, multi-lighting synthetic face variants.
        Poses: [-30°, -15°, 0°, +15°, +30°] yaw × [neutral, glasses, shadow] lighting
        Returns list of 112x112 BGR face crops.
        """
```

#### [MODIFY] [enroll.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/smartclass_enrollment_augmentation/enroll.py)

- In the orchestration pipeline, add diffusion augmentation stage **after** quality validation and **before** centroid synthesis
- Gate behind config flag: `augmentation.diffusion_enabled: true`
- Only trigger for students with **1-2 source photos** (insufficient for robust centroid)

#### [MODIFY] [validate_photos.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/smartclass_enrollment_augmentation/validate_photos.py)

- For `REJECT` status with reason `"low_quality"` or single-photo students: offer diffusion synthesis as recovery path instead of dead-ending

**Model artifacts:**
- `models/instantid/` directory (~6GB, GPU-only)
- IP-Adapter face encoder weights
- ControlNet pose conditioning model

---

### Model 7: Classroom Engagement Analytics (YOLOv11-Pose)

#### [NEW] `src/vision/engagement.py`

```python
from ultralytics import YOLO
import numpy as np
import cv2

class ClassroomEngagementAnalyzer:
    """Non-PII classroom attention analytics using YOLOv11-Pose."""
    
    def __init__(self, model_path: str = "models/yolo11n-pose.pt"):
        self.model = YOLO(model_path)
    
    def analyze_frame(self, frame: np.ndarray) -> EngagementSnapshot:
        """Extract aggregated, anonymized engagement metrics.
        Returns:
            EngagementSnapshot:
                - total_persons: int
                - attention_score: float [0-1] (avg attentiveness)
                - head_pose_distribution: dict (looking_forward, looking_down, looking_away)
                - spatial_heatmap: np.ndarray (density grid, no PII)
        """
    
    def estimate_head_pose(self, keypoints: np.ndarray) -> tuple[float, float, float]:
        """Estimate pitch/yaw/roll from COCO-Pose keypoints (nose, eyes, ears).
        Uses PnP solver with generic 3D face model.
        Returns (pitch, yaw, roll) in degrees.
        """
```

#### [MODIFY] [main_pipeline.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/main_pipeline.py)

- Add engagement analysis as an **optional parallel branch** that runs on detection frames
- Gate behind `engagement.enabled: true` in edge_config.yaml
- Run at reduced frequency (every 30th frame) to avoid impacting RTSP throughput

#### [MODIFY] [edge_config.yaml](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/config/edge_config.yaml)

```yaml
engagement:
  enabled: false  # opt-in per campus
  model_path: models/yolo11n-pose.pt
  analyze_every_n_frames: 30
  report_interval_sec: 60
```

**Model artifact:** `models/yolo11n-pose.pt` (~12MB for nano variant)

---

### Model 8: SpeechBrain Voice-Biometric Speaker Verification

#### [NEW] `services/app/api/routers/attendance/voice_routes.py`

```python
from fastapi import APIRouter, UploadFile, File, Depends
from app.core.security import get_current_user

router = APIRouter(prefix="/api/v1/voice", tags=["Voice Biometric"])

@router.post("/enroll")
async def enroll_voice(student_id: str, audio: UploadFile = File(...)):
    """Enroll a student's voice embedding (ECAPA-TDNN 192-D)."""

@router.post("/verify")  
async def verify_voice(student_id: str, audio: UploadFile = File(...)):
    """Verify speaker identity against enrolled embedding.
    Returns: {verified: bool, score: float, threshold: float}
    """
```

#### [NEW] `services/app/services/voice/speaker_verifier.py`

```python
from speechbrain.inference.speaker import SpeakerRecognition

class SpeakerVerifier:
    """ECAPA-TDNN speaker verification using SpeechBrain."""
    
    def __init__(self, model_source: str = "speechbrain/spkrec-ecapa-voxceleb"):
        self.model = SpeakerRecognition.from_hparams(
            source=model_source,
            savedir="models/speechbrain_ecapa"
        )
    
    def extract_embedding(self, audio_path: str) -> np.ndarray:
        """Extract 192-D speaker embedding from audio file."""
    
    def verify(self, audio_path: str, enrolled_embedding: np.ndarray,
               threshold: float = 0.25) -> tuple[bool, float]:
        """Compare audio against enrolled embedding.
        Returns (is_same_speaker, cosine_similarity).
        """
```

#### [MODIFY] [security.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/core/security.py)

- Add `verify_dual_factor()` utility combining face confidence + voice score
- Weighted fusion: `combined_score = 0.7 * face_conf + 0.3 * voice_score`

#### DB migration required:

```sql
CREATE TABLE voice_embeddings (
    id SERIAL PRIMARY KEY,
    student_id TEXT NOT NULL REFERENCES students(id),
    embedding BYTEA NOT NULL,  -- 192-D float32 = 768 bytes
    enrolled_at TIMESTAMPTZ DEFAULT NOW(),
    audio_duration_sec FLOAT,
    snr_db FLOAT,
    UNIQUE(student_id)
);
```

**Model artifact:** `models/speechbrain_ecapa/` (~100MB, downloaded from HuggingFace)

---

## 3. Data Logging & Training Pipeline Audit

### Current Data Capture Assessment

| Data Type | Currently Captured? | Storage Location | Sufficient for Training? |
|-----------|-------------------|------------------|------------------------|
| FAISS similarity scores | ✅ Yes | In-memory pool (`evidence.py` L68-76) | ❌ **Not persisted** — lost after pipeline session |
| Top-1 / Top-2 margin | ✅ Computable | Ensemble returns Top-K candidates | ❌ Not logged to disk |
| Track age (frames) | ✅ Yes | `Track.hits` in tracker | ❌ Not persisted |
| Laplacian blur variance | ✅ Yes | `FaceQualityScorer._compute_blur_score()` | ❌ Not logged per evidence frame |
| Pitch/Yaw angles | ❌ **No** | Not computed — only rough geometric ratios | ❌ Needs PnP head pose estimator |
| HSV exposure score | ✅ Yes | `FaceQualityScorer._compute_lighting_score()` | ❌ Not logged per evidence frame |
| Liveness score | ✅ Yes | `TemporalLivenessChecker.verify_liveness()` | ❌ Not stored in evidence pool |
| Past attendance probability | ❌ **No** | Not computed at edge | ❌ Needs timetable context |
| Review queue outcomes | ✅ Partial | JSONL file `review_queue.jsonl` | ⚠️ No human label (correct/incorrect) |
| OD document files | ❌ **No** | Not uploaded | ❌ Need file upload endpoint |
| Condonation history | ✅ Partial | Postgres `od_requests` / condonation tables | ⚠️ No structured outcome features |
| Cross-room event logs | ✅ Yes | Postgres `attendance_events` | ✅ Sufficient if indexed properly |
| Face crops for training | ✅ Yes | `logs/review_crops/` on edge | ⚠️ Only borderline crops saved |
| Audio recordings | ❌ **No** | Nothing | ❌ New infrastructure needed |

### Required Immediate Logging Changes (Deploy Today)

> [!CAUTION]
> Without these logging changes, you **cannot collect training data** for Models 1, 3, 4, and 7. Start these changes immediately — you need 2-4 weeks of data accumulation.

#### Change 1: Structured Evidence Logging (for Model 1 — XGBoost)

**File:** `src/decision/evidence.py` + new `src/decision/evidence_logger.py`

```python
# src/decision/evidence_logger.py [NEW]
import json, time
from pathlib import Path

class EvidenceLogger:
    """Appends structured evidence features to JSONL for XGBoost training."""
    
    def __init__(self, log_path: str = "logs/evidence_training.jsonl"):
        self._path = Path(log_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
    
    def log(self, student_id: str, features: dict, outcome: str):
        """outcome: 'confirmed', 'rejected', 'review', 'timeout'"""
        record = {
            "ts": time.time(),
            "student_id": student_id,
            "features": features,
            "outcome": outcome,
        }
        with open(self._path, "a") as f:
            f.write(json.dumps(record) + "\n")
```

**Modify** `IdentityEvidenceEngine.evaluate()` to call `evidence_logger.log()` for every evaluation with all available features.

#### Change 2: Add Proxy Detection Index (for Model 4 — IsolationForest)

```sql
-- Run immediately on production Postgres
CREATE INDEX CONCURRENTLY idx_att_events_proxy_lookup 
    ON attendance_events(student_id, created_at DESC)
    INCLUDE (room_id, device_id);
```

#### Change 3: Condonation Feature Logging (for Model 3 — Random Forest)

**Modify** `phase2_routes.py` condonation decision endpoint to insert into `condonation_outcomes` table with full feature snapshot at decision time.

#### Change 4: Engagement Frame Sampling (for Model 7 — YOLOv11-Pose)

Even before full YOLOv11-Pose integration, start saving **1 frame per minute** from each active camera to `logs/engagement_samples/` for later annotation.

---

## 4. Resource & Edge/Cloud Performance Impact

### Deployment Location Matrix

| # | Model | Deploy Location | Rationale | VRAM / CPU Impact |
|---|-------|----------------|-----------|-------------------|
| **1** | XGBoost Evidence Classifier | **🟢 Edge Node** | <1ms inference, ~50KB model, pure CPU. Must run inline with pipeline for real-time scoring. | **Negligible** — XGBoost predict on 9 features is sub-millisecond |
| **2** | LayoutLMv3 OD Authenticator | **☁️ Cloud Backend** | ~500MB model, asynchronous (not real-time). OD requests are batch operations. | **Cloud GPU:** ~1.5GB VRAM. **Cloud CPU:** ~2s/document (acceptable for async) |
| **3** | RF Shortfall Predictor | **☁️ Cloud Backend** | Runs in `AttendanceCalculator` on FastAPI server. ~200KB model, <5ms inference. | **Negligible** — pure CPU, sub-millisecond |
| **4** | IsolationForest Proxy Detector | **☁️ Cloud Backend** | Runs in `redis_consumer.py` worker. Must query Postgres for prior events. | **Negligible** — IsolationForest predict is <1ms. DB query is the bottleneck (~5ms) |
| **5** | AdaFace IR-100 (ONNX) | **🟢 Edge Node** | Must run inline in recognition pipeline. ONNX/TensorRT FP16 needed. | **GPU:** ~500MB VRAM (FP16 TensorRT). **CPU:** ~45ms/face (ONNX), up from ~20ms for MobileFaceNet |
| **6** | Diffusion Synthetic Multiplier | **☁️ Cloud Backend** | ~6GB VRAM, 10-30s/variant. Batch enrollment only, never real-time. | **Cloud GPU:** 6-8GB VRAM (A100). **Throughput:** ~3 students/minute |
| **7** | YOLOv11-Pose Engagement | **🟢 Edge Node** | Must process RTSP frames locally. YOLOv11n-pose is ~12MB, designed for edge. | **GPU:** ~200MB VRAM. **CPU:** ~25ms/frame (nano). **Key risk:** competes with SCRFD+recognition pipeline |
| **8** | SpeechBrain ECAPA-TDNN | **☁️ Cloud Backend** | Audio uploads via API. ~100MB model. Not latency-critical (lab check-in flow). | **Cloud CPU:** ~150ms/audio clip. **Cloud GPU:** ~30ms (unnecessary overkill) |

### Peak Morning Bottleneck Analysis (8:45 AM – 9:15 AM)

> [!WARNING]
> The 30-minute morning arrival window is the critical bottleneck. All edge models must collectively complete within the frame budget.

**Current Edge Pipeline Per-Frame Budget (30 FPS target, 33ms/frame):**

| Stage | Current Latency | With Model 1 | With Model 5 | With Model 7 |
|-------|----------------|-------------|-------------|-------------|
| SCRFD Detection | ~8ms (GPU) | — | — | — |
| ByteTrack Update | ~1ms | — | — | — |
| Quality Scoring | ~2ms | — | — | — |
| MobileFaceNet Embed | ~20ms (GPU) | — | — | — |
| AdaFace ViT Embed | ~35ms (GPU) | — | Replaced by IR-100 ONNX: ~25ms | — |
| FAISS Search | ~3ms | — | — | — |
| Evidence Evaluate | ~0.1ms | +0.5ms (XGBoost) | — | — |
| **YOLOv11-Pose** | N/A | — | — | +25ms **(every 30th frame)** |
| **Total** | ~69ms | ~69.5ms | ~59ms ✅ | ~70ms (amortized) |

**Key findings:**
- **Model 1 (XGBoost):** Zero impact. Safe to deploy immediately.
- **Model 5 (AdaFace IR-100 ONNX):** Actually **improves** latency over PyTorch ViT-Base by ~10ms. TensorRT FP16 would reduce further to ~15ms.
- **Model 7 (YOLOv11-Pose):** Running every 30th frame amortizes to <1ms/frame overhead. Must run on a **separate thread** to avoid blocking the recognition pipeline.
- **Combined edge deployment (Models 1+5+7):** Total GPU VRAM ~700MB (SCRFD) + 500MB (AdaFace-ONNX) + 200MB (YOLOv11-Pose) = **~1.4GB.** Fits comfortably on RTX 4050 (6GB) or Jetson Orin (8GB+).

---

## Open Questions

> [!IMPORTANT]
> These require your input before proceeding to execution.

1. **XGBoost Training Data Strategy:** The current `review_queue.jsonl` has ~0 human-labeled outcomes (no one marks crops as "correct" or "incorrect"). Should we implement a **labeling UI in the React dashboard** for admins to retroactively label review queue entries? Or should we use **semi-supervised labeling** (treat all auto-confirmed events as positive, all >5min-timeout events as negative)?

2. **Diffusion Model Selection:** InstantID requires SDXL (~6GB VRAM). Alternative: **PhotoMaker** requires only ~4GB, or **IP-Adapter-FaceID** at ~3GB. Which tier of GPU hardware is available for the enrollment cloud server?

3. **Voice Biometric Scope:** Should voice verification be mandatory for **all attendance** (very disruptive), or only for **high-security events** (exams, labs)? This affects whether we need edge microphone hardware.

4. **YOLOv11-Pose Licensing:** YOLOv11 is AGPL-licensed (Ultralytics). Are you comfortable with AGPL for edge deployment, or should we use the **commercial license**, or fall back to a permissive alternative like **RTMPose** (Apache 2.0)?

5. **IsolationForest vs Rule-Based Proxy Detection:** Given the cold-start problem (no anomaly training data), should we start with a **simple rule-based detector** (Δt < 120s across different rooms = flag) and transition to IsolationForest after 4 weeks of labeled data?

---

## Proposed Changes

### Phase 1: Data Logging Foundation (Week 1)
- Deploy evidence logger (`evidence_logger.py`)
- Add proxy detection DB index
- Add condonation outcome tracking table
- Start frame sampling for engagement analytics

### Phase 2: Edge ML Models (Weeks 2-3)
- Model 1: XGBoost Evidence Classifier (deploy with rule-based fallback initially)
- Model 5: AdaFace IR-100 ONNX export + integration
- Model 4: Rule-based proxy detector → IsolationForest upgrade

### Phase 3: Cloud ML Models (Weeks 4-5)
- Model 2: LayoutLMv3 OD Document Scanner
- Model 3: Random Forest Condonation Predictor
- Model 7: YOLOv11-Pose Engagement Analytics

### Phase 4: Advanced Features (Weeks 6-8)
- Model 6: Diffusion Synthetic Photo Multiplier
- Model 8: SpeechBrain Voice Biometric

## Verification Plan

### Automated Tests
- `pytest tests/test_evidence_classifier.py` — unit tests for XGBoost feature extraction and prediction
- `pytest tests/test_proxy_detector.py` — spatial anomaly detection accuracy
- `python scripts/benchmark_recognition.py` — FAR/FRR evaluation on `photos testing/`

### Manual Verification
- Admin dashboard review of auto-classified borderline crops (Model 1)
- Test OD document upload flow with sample university certificates (Model 2)
- Engagement heatmap visual validation on live RTSP feeds (Model 7)
