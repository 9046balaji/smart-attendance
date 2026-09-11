# Comprehensive End-to-End Architectural Report: Section-Scoped Multi-Photo Attendance Recognition

> **Status**: Diagnostic Complete · Implementation Pending Approval  
> **Target Scope**: Frontend UI (`frontend/src/`), Backend APIs (`services/app/`), Edge Vision Pipeline (`src/`), Database (`services/postgres/`), and Vector Search (`smartclass_common/` & `services/app/services/faiss/`).

---

## Executive Overview & Problem Statement

The **SmartClass Attendance Platform** automates student attendance marking using computer vision and biometric vector matching. While the core vision modules (SCRFD detector, AdaFace/MobileFaceNet feature extractors) and database schemas are production-grade, an end-to-end audit reveals **two major structural vulnerabilities and design limitations** when processing classroom attendance from the frontend:

1. **Vulnerability 1: Section Index Isolation Vulnerability (Cross-Section False Matches)**:
   - When faculty open a section (e.g., `AIML-3-D`) and run face recognition, the current API searches a per-section FAISS index containing **only** students of that section.
   - **Failure Mode**: If a student from `CSE-2-A` or an un-enrolled guest appears in the photo, FAISS forces a vector match against the closest student in `AIML-3-D`. If cosine similarity exceeds `0.50`, an innocent student in `AIML-3-D` is **falsely marked present**.
   - **Required Fix**: The backend must execute **Global Master Vector Recognition** across all enrolled students first to accurately resolve the face's true identity (`TRUE_STUDENT_ID`). The system must then verify if `TRUE_STUDENT_ID.section == OPEN_SECTION`. If it matches, mark attendance; if it belongs to another section, flag `wrong_section` and reject insertion.

2. **Limitation 2: Single-Photo Endpoint vs. Multi-Photo Classroom Reality**:
   - The API endpoint `/api/v1/sections/{section_id}/attendance/recognize` and request model `RecognizeRequest` currently accept only a single base64 image string (`image: str`).
   - **Failure Mode**: Faculty cannot capture or upload 3–5 multi-angle classroom photos in one step, leading to incomplete student coverage and manual repetition.
   - **Required Fix**: Upgrade the API schema to accept `images: list[str]`, implement a multi-photo batch recognition engine with cross-image student identity deduplication (retaining peak confidence), and upgrade `SectionAttendanceScanner.tsx` to handle multi-file selection and camera burst captures.

---

## Complete End-to-End System Flow Architecture

```mermaid
sequenceDiagram
    autonumber
    participant FE as Frontend (React / Vite)
    participant API as FastAPI Router (section_attendance_routes)
    participant Model as AI Models (SCRFD + AdaFace)
    participant FAISS as Master FAISS Index (Global Vector DB)
    participant DB as PostgreSQL Database

    FE->>API: POST /api/v1/sections/AIML-3-D/attendance/recognize<br/>{ images: [base64_1, base64_2, ...], session_id, lat, lon }
    API->>API: 1. Verify Geofence (Campus bounds check)<br/>2. Resolve Active Section Session
    
    loop For each image in images list
        API->>Model: SCRFD detect(image) -> Bounding boxes & Keypoints
        API->>Model: align_face() -> 112x112 facial crop
        API->>Model: get_embedding() -> 512-D L2-normed vector
        API->>FAISS: search_master_faiss(embedding, top_k=1)
        FAISS-->>API: Returns Global Matches (student_id, global_confidence)
    end

    API->>API: Cross-Image Aggregation & Identity Deduplication<br/>(Keep highest confidence match per student)

    loop For each recognized student
        API->>DB: SELECT id, name, department, year, section FROM students WHERE id = student_id
        DB-->>API: Student Record
        alt Student Section == AIML-3-D
            API->>DB: UPSERT INTO attendance_records (student_id, session_id, status='present')
            API->>API: Append to Scan Results: status = 'marked'
        else Student Section != AIML-3-D
            API->>API: Append to Scan Results: status = 'wrong_section' (DO NOT MARK DB)
        end
    end

    API-->>FE: 200 OK Response<br/>{ status: 'marked', marked_count, scan_count, photos_processed, results: [...] }
    FE->>FE: Render Multi-Photo Summary & Face Bounding Box Overlays
```

---

## Detailed File-by-File Diagnostic

### 1. Edge Node & Vision Core (`src/`)

| File Path | Component Purpose | Current State & Findings | Required Modifications |
| :--- | :--- | :--- | :--- |
| [`src/main_pipeline.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/main_pipeline.py) | Edge node camera stream orchestrator | Real-time RTSP/USB video stream processor running SCRFD → ByteTracker → Quality → MobileFaceNet → FAISS. | Serves edge cameras; central frontend photo uploads bypass this and hit FastAPI directly. |
| [`src/vision/detector.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/vision/detector.py) | SCRFD Face Detector (ONNX) | INT8 SCRFD model extracting bounding boxes and 5 facial keypoints (`[left_eye, right_eye, nose, left_mouth, right_mouth]`). | Shared detector loaded in backend via `_get_models()`. Functioning as designed. |
| [`src/vision/alignment.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/vision/alignment.py) | 5-Point Affine Face Alignment | Warps face crops to 112×112 ArcFace reference landmarks with condition-number matrix stability. | Works cleanly in central backend. |
| [`src/recognition/recognizer.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/recognition/recognizer.py) | MobileFaceNet / AdaFace ONNX Recognizer | Generates 512-dimensional L2-normalized float32 embedding vectors. | Used by both edge nodes and central FastAPI router. |
| [`src/core/mobile_bridge.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/core/mobile_bridge.py) | Mobile Selfie Bridge Server | HTTP server on port 8080 handling direct student selfie submissions. | Independent path for mobile app; handles single selfie. |

---

### 2. Central Backend Services (`services/app/`)

| File Path | Component Purpose | Current State & Findings | Required Modifications |
| :--- | :--- | :--- | :--- |
| [`services/app/api/routers/attendance/section_attendance_routes.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/section_attendance_routes.py) | Section attendance endpoints | `@router.post("/api/v1/sections/{section_id}/attendance/recognize")` handles frontend photo scans.<br/>**Defect 1**: Accepts only single `image: str`.<br/>**Defect 2**: Calls `search_in_section` which queries section-only index, introducing cross-section false positives. | **CRITICAL UPDATE NEEDED**: Accept `images: list[str]`, switch to Global Master FAISS search, enforce DB section authorization, aggregate across images, and bulk upsert. |
| [`services/app/services/faiss/section_faiss.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/faiss/section_faiss.py) | FAISS Section & Master Index search helpers | Contains `search_in_section()` and `_search_master_with_section_filter()`. | Expose `search_master_faiss()` directly so global identity resolution can be executed cleanly. |
| [`services/app/services/enrollment/enrollment.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/enrollment/enrollment.py) | Model loader singleton registry | Provides `_get_models()` loading SCRFD detector + AdaFace/MobileFaceNet recognizer ONNX sessions. | Operational and thread-safe. |

---

### 3. Database Layer (`services/postgres/` & `services/app/models/`)

| File Path / Schema | Key Columns & Constraints | Current Behavior & Findings |
| :--- | :--- | :--- |
| **`students` Table** ([`init.sql`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/postgres/init.sql#L20-L40)) | `id` (PK, TEXT), `name`, `department`, `year`, `section`, `is_active` | Stores student roster. Used by backend to verify `(department, year, section)` membership against open section. |
| **`sessions` Table** ([`init.sql`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/postgres/init.sql#L140-L165)) | `id` (UUID PK), `section_id`, `status` ('live'/'completed'), `subject_id`, `created_at` | Represents active class session. Attendance records must be attached to an active `session_id`. |
| **`attendance_records` Table** ([`init.sql`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/postgres/init.sql#L178-L195)) | `id` (SERIAL), `session_id` (UUID), `student_id` (TEXT), `status` ('present'/'absent'), `marked_via` ('face_recognition'), `face_confidence` (REAL)<br/>**Constraint**: `UNIQUE(session_id, student_id)` | Enforces atomic unique attendance per session per student. Supports `ON CONFLICT (student_id, session_id) DO UPDATE SET marked_at = NOW(), face_confidence = GREATEST(...)`. |

---

### 4. Frontend Web Dashboard (`frontend/src/`)

| File Path | Component Purpose | Current State & Findings | Required Modifications |
| :--- | :--- | :--- | :--- |
| [`frontend/src/pages/staff/SectionAttendanceScannerPage.tsx`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend/src/pages/staff/SectionAttendanceScannerPage.tsx) | Page view for section biometric scanner | Fetches active session for section, renders `SectionAttendanceScanner`, displays fallback manual checklist. | Pass active section details to scanner component. |
| [`frontend/src/components/camera/SectionAttendanceScanner.tsx`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend/src/components/camera/SectionAttendanceScanner.tsx) | Face scanning & photo upload console | Handles single file upload (`e.target.files[0]`) and live camera frame capture. Calls `/attendance/recognize`. | **CRITICAL UPDATE NEEDED**: Enable multi-file upload (`multiple`), multi-photo payload dispatch, thumbnail preview grid, and multi-photo scan metrics. |
| [`frontend/src/components/camera/CameraCapture.tsx`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend/src/components/camera/CameraCapture.tsx) | Camera view modal | Provides camera stream feed and single snapshot button. | Add burst mode option for rapid frame accumulation. |

---

## Detailed Implementation Roadmap

### Step 1: Refactor Backend API (`section_attendance_routes.py`)

1. **Schema Expansion**:
   ```python
   class RecognizeRequest(BaseModel):
       image: str | None = None          # Legacy single base64 string
       images: list[str] = Field(default_factory=list)  # Multi-photo base64 list
       latitude: float | None = None
       longitude: float | None = None
       session_id: str | None = None
   ```

2. **Global Identity Resolution & Section Scoping**:
   - Collect input images: `raw_images = body.images if body.images else ([body.image] if body.image else [])`.
   - Process images in a batch loop:
     ```python
     all_detected_faces = []
     for img_idx, img_b64 in enumerate(raw_images):
         img = decode_base64_to_cv2(img_b64)
         faces = detector.detect(img, conf_threshold=0.3)
         for f in faces:
             aligned = align_face(img, f)
             emb = recognizer.get_embedding(aligned)
             # Search GLOBAL MASTER INDEX (all enrolled students)
             global_matches = search_master_faiss(emb, top_k=1)
             all_detected_faces.append({
                 "photo_index": img_idx,
                 "bbox": _face_bbox_xywh(f),
                 "embedding": emb,
                 "top_match": global_matches[0] if global_matches else None
             })
     ```

3. **Cross-Photo Identity Aggregation & Section Verification**:
   - Deduplicate matches by `student_id`, keeping peak confidence score across all photos.
   - Query DB for each unique `student_id`:
     ```python
     is_member = (student.department == expected_dept and 
                  student.section == expected_sec and 
                  (expected_year is None or student.year == expected_year))
     ```
   - If `is_member` AND `confidence >= MIN_CONFIDENCE`:
     - Add to `students_to_mark_present`.
     - Output result status: `"marked"`.
   - If `not is_member`:
     - DO NOT mark attendance.
     - Output result status: `"wrong_section"`, `student_name`, `message: f"Belongs to {student.section}"`.

4. **Atomic DB Batch Upsert**:
   - Execute bulk SQL upsert into `attendance_records` for all `students_to_mark_present`.

---

### Step 2: Refactor Frontend UI (`SectionAttendanceScanner.tsx`)

1. **Multi-File Selection**:
   ```tsx
   <input
     type="file"
     ref={fileInputRef}
     onChange={handleMultiImageUpload}
     accept="image/*"
     multiple
     className="hidden"
   />
   ```
2. **Multi-Photo Selection & Progress State**:
   - Track `uploadingImage`, `uploadProgress` ("Processing photo 2 of 4..."), and `scanResult`.
3. **Multi-Photo Results Summary Card**:
   - Render stats: Photos Processed, Total Faces Detected, Section Students Marked Present, Wrong Section Alerts.
   - Render face overlay bounding boxes on the selected primary photo preview.

---

### Step 3: Comprehensive Pytest End-to-End Test Suite

Create `tests/test_section_attendance_e2e.py` covering 4 key test cases:

```python
import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_single_photo_section_attendance_success(client: AsyncClient, section_session_fixture):
    """Test 1: Valid section student photo -> marked present."""
    response = await client.post(
        f"/api/v1/sections/AIML-3-D/attendance/recognize",
        json={"image": valid_student_b64, "session_id": session_id}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "marked"
    assert response.json()["marked_count"] == 1

@pytest.mark.asyncio
async def test_out_of_section_student_rejection(client: AsyncClient, section_session_fixture):
    """Test 2: Out-of-section student photo -> flagged wrong_section, NOT marked present in DB."""
    response = await client.post(
        f"/api/v1/sections/AIML-3-D/attendance/recognize",
        json={"image": cse_student_b64, "session_id": session_id}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "wrong_section"
    assert response.json()["marked_count"] == 0

@pytest.mark.asyncio
async def test_multi_photo_batch_upload(client: AsyncClient, section_session_fixture):
    """Test 3: 3 photos uploaded at once with overlapping section students -> deduplicated & marked."""
    response = await client.post(
        f"/api/v1/sections/AIML-3-D/attendance/recognize",
        json={"images": [photo1_b64, photo2_b64, photo3_b64], "session_id": session_id}
    )
    assert response.status_code == 200
    assert response.json()["marked_count"] > 0
    assert response.json()["photos_processed"] == 3
```

---

## Action Plan & Next Steps

1. **Awaiting User Confirmation**: Please review this technical report.
2. Upon your approval, I will proceed to edit the backend and frontend source files, build the end-to-end Pytest suite, and run full test verification!
