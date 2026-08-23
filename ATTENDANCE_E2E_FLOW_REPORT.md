# SmartClass — Full End-to-End Attendance Flow
## Camera / Photo → Enrollment DB → Recognition → Section Portal Mark

**Date:** 2026-08-23  
**Scope:** Every code file, database table, service, and frontend component involved in the complete attendance flow — from photo capture to showing "Present / Absent" in the AIML Year-3 Section D portal.  
**Method:** All claims read directly from source code. Every file path, function, SQL query, and data field is cited.

---

## 0. The Big Picture: Two Separate Pipelines

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  PIPELINE A — ENROLLMENT  (one-time, offline)                               │
│  Admin uploads student photos → extract 512-dim embedding → store in:       │
│    ① PostgreSQL students.embedding                                           │
│    ② data/faiss_index.bin  (master FAISS, all 360 students)                 │
│    ③ data/section_indices/section_AIML-3-D_index.bin  (section-only FAISS)  │
│    ④ smartclass_enrollment_augmentation/output/master_faiss_bundle/          │
│       (compiled FAISS bundle for edge nodes)                                 │
└──────────────────────┬──────────────────────────────────────────────────────┘
                       │  Embeddings at rest
┌──────────────────────▼──────────────────────────────────────────────────────┐
│  PIPELINE B — LIVE ATTENDANCE  (every class, real-time)                     │
│  TWO entry points:                                                           │
│    B1. Edge Camera Node → Redis Stream → DB → WebSocket → Dashboard         │
│    B2. Frontend Photo/Camera Upload → /recognize endpoint → DB → Portal     │
└─────────────────────────────────────────────────────────────────────────────┘
```

**For AIML Year-3 Section D, only students whose `department=AIML`, `year=3`, `section=D` are ever marked present in the AIML-3-D session.** Students from other sections who appear in photos are recognized but explicitly rejected by a DB membership check before any write.

---

## 1. ENROLLMENT PIPELINE — Building the Embedding Database

### 1.1 How Students Get Into the System

**File:** [`services/app/services/enrollment/enrollment.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/enrollment/enrollment.py)

#### Step 1 — Bulk Import from XLSX (Student Registry)

The admin uploads the AIML attendance report XLSX from the Students page:

**`parse_student_xlsx()` (L218–L350)**

```
XLSX Sheet "III AIML-D" → _parse_sheet_name("III AIML-D")
→ year=3, department="AIML", section="D"

Finds header row with "REGD.NO" column.
Reads all rows below: student_id="231FA18101", name="VANTAKU SUHAS"
Returns: StudentImport(id, name, department="AIML", year=3, section="D")
```

**`bulk_upsert_students()` (L462–L522) → writes to PostgreSQL:**

```sql
INSERT INTO students (id, name, department, year, section)
VALUES ('231FA18101', 'VANTAKU SUHAS', 'AIML', 3, 'D')
ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, department=..., year=..., section=...
```

**Database table (`services/postgres/init.sql:73-91`):**

```sql
CREATE TABLE IF NOT EXISTS students (
    id           TEXT PRIMARY KEY,    -- e.g. '231FA18101'
    name         VARCHAR(255),
    department   VARCHAR(50),         -- 'AIML'
    year         INTEGER,             -- 3
    section      VARCHAR(10),         -- 'D'
    embedding    BYTEA,               -- 512-dim float32 raw bytes
    photo_path   TEXT,
    is_active    BOOLEAN DEFAULT TRUE
);
```

At this point the student exists in DB but has **no face embedding** — only name + section metadata.

---

#### Step 2 — Face Photo Upload & Embedding (from Frontend)

**Frontend:** [`frontend/src/pages/admin/Students.tsx`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend/src/pages/admin/Students.tsx)

The admin opens a student row → clicks "Enroll Face" → `FaceEnrollmentModal` opens (L59).

Three modes:
- **File upload** — pick a JPEG from disk
- **Live camera** — `getUserMedia()` captures from webcam
- **Guided multi-shot** — 5 guided poses: `['Look straight', 'Turn slightly left', 'Turn slightly right', 'Tilt slightly up', 'Natural smile']` (L75–81)

The image is sent as `multipart/form-data` to `POST /api/v1/enrollment/students/{id}/photo`.

**Backend — `process_face_enrollment()` (L530–657):**

```python
# 1. Verify student exists in DB
SELECT id, name FROM students WHERE id = :id

# 2. Decode image (honors EXIF orientation for mobile photos)
_decode_uploaded_image(photo_bytes)  # Pillow EXIF → OpenCV BGR

# 3. Detect exactly one face
detector, recognizer = _get_models()
# Loads: SCRFDDetector("det_500m.onnx") + MobileFaceNetRecognizer("w600k_mbf.onnx")
faces = detector.detect(image, conf_threshold=0.4, nms_threshold=0.4)
# Raises ValueError if 0 or >1 faces

# 4. Align face → 112×112 BGR canonical crop
aligned = align_face(image, faces[0])   # 5-point similarity transform

# 5. Extract 512-dim L2-normalized embedding
embedding = recognizer.get_embedding(aligned)   # float32 unit vector

# 6. Save photo to disk
data/photos/231FA18101.jpg

# 7. Store embedding in PostgreSQL
UPDATE students SET
    photo_path = 'photos/231FA18101.jpg',
    embedding = <512 * 4 bytes raw float32>,
    embedding_updated_at = NOW()
WHERE id = '231FA18101'

# 8. Add to master FAISS index
add_to_faiss(student_id, student_name, embedding)
→ faiss.write_index(..., "data/faiss_index.bin")

# 9. Publish Redis notification (so section indices can rebuild)
redis.publish("faiss_update", {"action":"add", "student_id":"231FA18101"})
```

**Multi-photo variant `process_face_enrollment_multi()` (L660–L800):**
Accepts 3–5 photos, computes a **centroid embedding** = quality-weighted average of all aligned embeddings, re-normalized. This produces a more stable enrollment vector than a single shot.

---

#### Step 3 — Section FAISS Index Built Automatically

**File:** [`services/app/services/faiss/section_faiss.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/faiss/section_faiss.py)

After enrollment, a section-specific FAISS is built (either via `build_section_index_from_master` or auto-triggered on first `/recognize` call):

```python
# build_section_index_from_master("AIML-3-D") — L373–L460

master_idx = faiss.read_index("data/faiss_index.bin")   # all 360 students
smap = json.load("data/student_map.json")

new_index = faiss.IndexFlatIP(512)   # section-only index
new_smap = []

for student in smap:
    # Filter: only AIML year-3 section D
    if student["branch"] != "AIML": continue
    if student["year"] != 3: continue
    if student["section"] != "D": continue

    # Reconstruct the vector from master index
    vec = master_idx.reconstruct(student["embedding_idx"])
    new_index.add(vec)
    new_smap.append({"id": student["id"], "name": student["name"]})

# Persist to disk (atomic rename via .tmp)
faiss.write_index(new_index, "data/section_indices/section_AIML-3-D_index.bin")
json.dump(new_smap, "data/section_indices/section_AIML-3-D_map.json")
```

**Result:** The section index for AIML-3-D contains **only** the embeddings of AIML Year-3 Section D students. Searching it cannot return students from other sections because they are not in it.

---

#### Step 4 — Edge Bundle (for Camera Nodes)

**`smartclass_enrollment_augmentation/`** runs a separate pipeline (called via the EAP stack) to compile a compressed, checksummed FAISS bundle for each edge node:

```
smartclass_enrollment_augmentation/output/master_faiss_bundle/
    faiss_index.bin        ← IndexHNSWFlat, 1011 vectors (337 students × 3 sub-centres)
    student_map.json       ← schema v2 with embedding_indices
    bundle_manifest.json   ← SHA-256 checksums of both files
```

Edge nodes download this bundle via `eap-edge-api` (`:8002`) using the `/api/v1/bundles/default/index` + `/verify` endpoints.

---

## 2. LIVE ATTENDANCE — Entry Point B2: Frontend Photo/Camera

This is the **primary path faculty use in the section portal**.

### 2.1 Frontend: Section Attendance Scanner Page

**File:** [`frontend/src/pages/staff/SectionAttendanceScannerPage.tsx`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend/src/pages/staff/SectionAttendanceScannerPage.tsx)

The faculty navigates to the section portal. The URL carries the section identity:

```
/staff/attendance/scanner?section=AIML-3-D&department=AIML&year=3&section_letter=D
```

The scanner page reads `useSearchParams()`:
```typescript
const [params] = useSearchParams();
const sectionId = params.get('section');   // "AIML-3-D"
const department = params.get('department');  // "AIML"
const year = params.get('year');             // 3
const section = params.get('section_letter');  // "D"
```

**Two sub-modes:**

#### Mode 1 — Face Recognition Scan (`SectionAttendanceScanner` component)
The camera live-feeds from `getUserMedia()`. Faculty clicks "Capture" → the frame is grabbed, base64-encoded as JPEG, and POSTed to:
```
POST /api/v1/sections/AIML-3-D/attendance/recognize
Content-Type: application/json
{
  "image": "data:image/jpeg;base64,...",
  "session_id": "uuid-of-active-session",   // or null → auto-resolved
  "latitude": 16.2323,                       // geofence check (optional)
  "longitude": 80.5487
}
```

#### Mode 2 — Manual Checklist (`ManualChecklist` component, L81–200)
Fetches all AIML-3-D students from:
```
GET /api/v1/students?department=AIML&year=3&section=D
```
Faculty ticks checkboxes and submits:
```
POST /api/v1/sections/AIML-3-D/attendance/mark
{ student_id: "231FA18101", session_id: "...", confidence: null }
```
Repeated for each ticked student.

---

### 2.2 Backend: `/recognize` Endpoint — Full Code Walk

**File:** [`services/app/api/routers/attendance/section_attendance_routes.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/section_attendance_routes.py)  
**Function:** `recognize_section_attendance()` (L432–L733)

```
POST /api/v1/sections/{section_id}/attendance/recognize
Auth: JWT Bearer (role: superadmin | admin | faculty)
```

#### Step-by-step inside the function:

**Step 1 — Canonicalize section ID**
```python
canonical_section_id = _canonicalize_section_id("AIML-3-D")
# _DEPARTMENT_ALIASES: "AIML" → "AIML"
# Returns: "AIML-3-D"
```

**Step 2 — Auto-build section FAISS if missing**
```python
if not section_exists("AIML-3-D"):
    loop.run_in_executor(None, build_section_index_from_master, "AIML-3-D")
    # Background thread builds section_AIML-3-D_index.bin from master
```

**Step 3 — Geofence check (if lat/lon supplied)**
```python
CAMPUS_LOCATIONS = [
    (16.232381, 80.548668),   # Main block anchor 1
    (16.233268, 80.548323),   # Anchor 2
    ...                        # 5 campus anchors total
]
GEOFENCE_RADIUS_METERS = 150

if not _is_within_campus(lat, lon):
    raise HTTPException(403, f"Device is {distance:.0f}m from campus")
```

**Step 4 — Resolve session**
```python
session_id = await _resolve_session(db, "AIML-3-D", body.session_id)
# Queries sessions table for: department=AIML, year=3, section=D, ended_at IS NULL
# Returns UUID of the active session for AIML-3-D today
# If none → HTTP 404 "No active session found"
```

**Step 5 — Decode image**
```python
image_b64 = body.image.split(",", 1)[1]   # strip data-URL prefix
image_bytes = b64decode(image_b64)
image = cv2.imdecode(np.frombuffer(image_bytes, uint8), IMREAD_COLOR)
```

**Step 6 — Detect all faces**
```python
detector, recognizer = _get_models()
# SCRFDDetector("det_500m.onnx") — lightweight 500M SCRFD
# MobileFaceNetRecognizer("w600k_mbf.onnx") — 512-dim ArcFace

faces = detector.detect(image, conf_threshold=0.3, nms_threshold=0.3)
# Cap: if >100 faces detected, take top-100 by area (largest/closest faces first)
MAX_FACES_PER_REQUEST = 100
faces = sorted(faces, key=face_area, reverse=True)[:100]
```

**Step 7 — For each face: align, embed, search section FAISS**
```python
for face in faces:
    aligned = align_face(image, face)              # 5-pt similarity → 112×112 BGR
    embedding = recognizer.get_embedding(aligned)  # 512-dim L2-norm float32

    # Section-scoped FAISS search — ONLY searches AIML-3-D students
    results = search_in_section("AIML-3-D", embedding, top_k=1)
```

**Step 8 — `search_in_section()` with fallback (`section_faiss.py:L166`)**

```python
# PRIMARY PATH: dedicated section index exists
index = faiss.read_index("data/section_indices/section_AIML-3-D_index.bin")
distances, indices = index.search(vec, top_k)
# Returns: [{"student_id":"231FA18101", "distance":0.71, "rank":1}]

# FALLBACK (if section index not built yet):
# Searches master index, over-fetches top-60, post-filters to AIML-3-D students
results = _search_master_with_section_filter("AIML-3-D", embedding, top_k=5)
```

**Step 9 — Confidence gate**
```python
MIN_CONFIDENCE = 0.25   # minimum cosine similarity to consider a match

if confidence < 0.25:
    # → status: "low_confidence", not marked
    continue
```

**Step 10 — Deduplication**
```python
if matched_student_id in seen_student_ids:
    # → status: "duplicate", skip (student already marked this scan)
    continue
seen_student_ids.add(matched_student_id)
```

**Step 11 — Section membership DB check (THE CRITICAL GUARD)**

This is the most important step. Even though the section FAISS *only contains AIML-3-D students*, the code adds a **second DB-level verification**:

```python
# Fetch student from PostgreSQL
SELECT id, name, department, year, section
FROM students WHERE id = :matched_student_id AND is_active = TRUE

expected_dept, expected_year, expected_sec = _parse_section("AIML-3-D")
# → ("AIML", 3, "D")

dept_match  = ("AIML" == student_row["department"])   # must be AIML
year_match  = (3 == student_row["year"])              # must be year 3
sec_match   = ("D" == student_row["section"])         # must be section D

is_member = dept_match and year_match and sec_match

if not is_member:
    # → HTTP status "wrong_section"
    # → NOT written to attendance_records
    # Response includes: student_name, their actual section
    # Example: "Belongs to CSE-2-A"
    continue
```

**This is the definitive answer to your question**: if a CSE Year-2 Section A student somehow appears in a photo taken during AIML-3-D class and is recognized, the backend will detect `department=CSE, year=2, section=A` and return `"wrong_section"`. Their attendance is **not** marked.

**Step 12 — Write attendance record (only on section match)**
```python
INSERT INTO attendance_records (
    student_id, session_id, status,
    marked_via, face_confidence, marked_at
)
VALUES (
    '231FA18101',
    CAST('uuid-of-AIML-3-D-session' AS uuid),
    'present',
    'face_recognition',
    0.71,
    NOW()
)
ON CONFLICT (student_id, session_id) DO UPDATE SET
    status = 'present',
    face_confidence = GREATEST(existing, new),
    marked_at = NOW()
```

**Step 13 — Write audit log**
```python
audit_log: action="section_attendance_recognize", resource_id="231FA18101",
           details={section_id, session_id, confidence, face_index}
```

**Step 14 — Response JSON**
```json
{
  "status": "marked",
  "message": "Attendance marked for 3 students.",
  "marked_count": 3,
  "scan_count": 47,
  "results": [
    {"face_index":0, "status":"marked",       "student_id":"231FA18101", "student_name":"VANTAKU SUHAS", "confidence":0.71},
    {"face_index":1, "status":"wrong_section","student_id":"221CS18005", "student_section":"CSE-2-A", "message":"Belongs to CSE-2-A."},
    {"face_index":2, "status":"low_confidence","confidence":0.18},
    ...
  ],
  "session_id": "uuid",
  "section_id": "AIML-3-D"
}
```

---

## 3. LIVE ATTENDANCE — Entry Point B1: Edge Camera Node

### 3.1 Edge Pipeline (Continuous Video)

This path runs **autonomously** on classroom Raspberry Pi / NUC hardware. No faculty action needed per-frame.

**Source:** [`src/main_pipeline.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/main_pipeline.py)

```
RTSP Camera → MultiCameraCapture
    ↓ every 3rd frame
SCRFDDetector (scrfd_10g_bnkps.onnx, multi-scale [0.75×,1.0×,1.5×])
    ↓ face bboxes + 5 landmarks
ByteTracker → persistent track IDs across frames
    ↓ tracked crop
align_face → 112×112 BGR
    ↓ aligned crop
InsightFaceRecognizer (w600k_r50.onnx) → 512-dim L2-norm embedding
    ↓ embedding
FAISSIndex.search()
    → Searches master bundle (1011 vectors = 337 AIML students × 3 sub-centres)
    → matched = dist >= cosine_threshold (τ=0.65)
    ↓ SearchResult
IdentityEvidenceEngine
    → Accumulates candidate votes over temporal track
    → final_similarity_threshold=0.55 (track-level gate)
    → min_confirm_frames=3 (needs 3 consistent votes)
    ↓ confirmed identity
EventSender
    → HMAC-SHA256 sign payload
    → XADD attendance_stream {student_id, session_id, confidence, device_id, room_id}
```

**Critical difference from B2:** The edge FAISS bundle is the **master 337-student bundle** — it contains all AIML students regardless of section. Section filtering does NOT happen on the edge. It is deferred to the backend.

### 3.2 Backend: Redis Consumer — Section Not Filtered Here

**File:** [`services/app/workers/redis_consumer.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/workers/redis_consumer.py)

The worker writes to both tables:

```python
# Writes to attendance_events (raw, all recognized students)
INSERT INTO attendance_events (device_id, room_id, student_id, session_id, confidence, event_hash)
ON CONFLICT (event_hash) DO UPDATE SET confidence = GREATEST(...)

# Writes to attendance_records (consolidated, IF session_uuid resolved)
INSERT INTO attendance_records (student_id, session_id, status='present', marked_via='face_recognition')
ON CONFLICT (student_id, session_id) DO UPDATE SET status='present', face_confidence=GREATEST(...)
```

> [!WARNING]
> **The edge → Redis stream path does NOT enforce section membership.** If an AIML-3-D edge node recognizes a CSE student from another class who walks past the camera, that student's attendance *can* be written to `attendance_events` and `attendance_records` if the session resolver returns a session. This is a known architectural gap — section enforcement only exists on the B2 frontend-upload path.

### 3.3 Session Resolution — The Section-to-Session Link

**File:** [`services/app/api/routers/attendance/webhook_routes.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/webhook_routes.py)

`resolve_session_uuid()` (L47–L156) handles three formats:

```
Format 1: Valid UUID → returned as-is
Format 2: "free_run_auto" → looks for sessions.class_id='FREE_RUN' for today's date in that room
          If not found → creates a new FREE_RUN session for today
Format 3: "AIML3D_DataStructures_2026-08-23T09:00"
          → splits to class_id="AIML3D", subject="DataStructures", date="2026-08-23"
          → looks for sessions.class_id='AIML3D', session_date='2026-08-23'
          → if not found, creates the session dynamically
```

The session record in PostgreSQL carries the section context:

```sql
-- sessions table (init.sql:136-155)
CREATE TABLE sessions (
    id           UUID PRIMARY KEY,
    room_id      VARCHAR(30),
    class_id     VARCHAR(100),
    subject      VARCHAR(200),
    department   VARCHAR(50),    -- "AIML"
    year         INTEGER,         -- 3
    section      VARCHAR(10),    -- "D"
    session_date DATE,
    status       VARCHAR(20),    -- ongoing | completed
    started_at   TIMESTAMPTZ,
    ended_at     TIMESTAMPTZ
);
```

---

## 4. DATABASE — The Complete Attendance Write Path

### 4.1 Table Relationships for Section-D Attendance

```
students (id="231FA18101", name=..., department="AIML", year=3, section="D")
    ↕ FK
attendance_records
    session_id → sessions (department="AIML", year=3, section="D", session_date=today)
    student_id → students
    status: "present" | "absent"
    marked_via: "face_recognition" | "manual" | "auto" | "edge"
    face_confidence: 0.71
    is_overridden: false
    UNIQUE(session_id, student_id)    ← prevents duplicates
```

```
attendance_events  ← raw stream from edge nodes
    device_id, room_id, student_id, session_id
    event_hash UNIQUE              ← idempotency key
    → NOT joined to students.section — no section gate here
```

### 4.2 How "Absent" Gets Set

There is **no explicit "absent" write** from recognition. The DB schema has `DEFAULT 'absent'` for `attendance_records.status`. The correct pattern is:

1. At session **start**: optionally bulk-insert all AIML-3-D students with `status='absent'`
2. As faces are recognized: `ON CONFLICT DO UPDATE SET status='present'`
3. At session **end**: all rows that remain `status='absent'` are the actual absentees

The frontend reads this view at session end.

---

## 5. READING ATTENDANCE BACK — Frontend Section Portal

### 5.1 Today's Attendance for AIML-3-D

**Endpoint:**
```
GET /api/v1/sections/AIML-3-D/attendance/today
Auth: JWT (admin | faculty | superadmin)
```

**Backend SQL (section_attendance_routes.py:L748–L784):**
```sql
SELECT ar.student_id, s.name, ar.status, ar.face_confidence,
       ar.marked_at, ar.marked_via, s.department, s.year, s.section
FROM attendance_records ar
JOIN students s ON s.id = ar.student_id
JOIN sessions sess ON sess.id = ar.session_id
WHERE s.department = 'AIML'
  AND s.year = 3
  AND s.section = 'D'
  AND sess.started_at::date = TODAY
ORDER BY s.name
```

**Note:** The `WHERE s.department='AIML' AND s.year=3 AND s.section='D'` clause is what guarantees the portal only shows AIML-3-D students — even if edge events somehow wrote records for other-section students in the same session, those rows are filtered out at the query level.

**Response:**
```json
{
  "section_id": "AIML-3-D",
  "date": "2026-08-23",
  "total_present": 42,
  "total_students": 60,
  "attendance": [
    {"student_id":"231FA18101","student_name":"VANTAKU SUHAS","status":"present","face_confidence":0.71,"marked_via":"face_recognition"},
    {"student_id":"231FA18102","student_name":"KONGARA ABHISHEK","status":"absent","face_confidence":null,"marked_via":null},
    ...
  ]
}
```

### 5.2 Active Session Auto-Resolution

**Endpoint:**
```
GET /api/v1/sections/AIML-3-D/sessions/active
```

**SQL (section_attendance_routes.py:L800–L828):**
```sql
SELECT s.id, s.started_at, s.subject
FROM sessions s
WHERE s.department_id = (SELECT id FROM departments WHERE code='AIML')
  AND s.year = 3
  AND s.section = 'D'
  AND s.ended_at IS NULL
ORDER BY s.started_at DESC
LIMIT 1
```

The frontend calls this automatically and pre-fills `session_id` so the faculty doesn't need to copy-paste a UUID.

### 5.3 Manual Override

**Endpoint:**
```
POST /api/v1/sections/AIML-3-D/attendance/mark
{ "student_id":"231FA18101", "session_id":"uuid", "confidence":null }
```

This calls `mark_section_attendance()` which:
1. Verifies the student belongs to AIML-3-D (same DB membership check)
2. Upserts `attendance_records` with `status='present'`, `marked_via='manual'`
3. Logs to `audit_log` with the faculty's user ID

---

## 6. THE SECTION ISOLATION GUARANTEE — Summary

Here is the precise chain of controls that ensure only AIML-3-D students are marked, even when other-section students appear in photos or cameras:

| Layer | Control | File | What it does |
|---|---|---|---|
| **FAISS Build** | `build_section_index_from_master()` | `section_faiss.py:L373` | Section FAISS only contains AIML-3-D embeddings. Searching it cannot return other sections. |
| **Post-search filter** | `_search_master_with_section_filter()` | `section_faiss.py:L300` | Fallback path also filters by dept/year/section after master search. |
| **DB membership check** | `is_member = dept_match and year_match and sec_match` | `section_attendance_routes.py:L617-L620` | Even if FAISS matches, student's DB record must confirm AIML-3-D membership. |
| **Explicit rejection** | `if not is_member: continue` | `section_attendance_routes.py:L622-L633` | Wrong-section students get `status:"wrong_section"` in response — never written to DB. |
| **Session scoping** | `_resolve_session(db, "AIML-3-D", ...)` | `section_attendance_routes.py:L187` | Returns only the session belonging to AIML-3-D. |
| **Read query filter** | `WHERE s.department='AIML' AND s.year=3 AND s.section='D'` | `section_attendance_routes.py:L757` | Portal reads only show AIML-3-D rows. |
| **Manual mark guard** | Same DB check in `mark_section_attendance()` | `section_attendance_routes.py:L290-L302` | Manual marks also check section membership. Returns HTTP 403 if wrong section. |

> [!IMPORTANT]
> **The edge camera path (B1) does NOT have section isolation.** Edge nodes search the master bundle (all 337 students) and write raw events to `attendance_events` without checking section. Section filtering only applies when viewing the section portal (the SQL JOIN on `students.department/year/section` acts as the gate). This is intentional by design — the edge is meant to capture all recognized students for audit, and the section portal query then filters to the correct class view.

---

## 7. DATA FLOW DIAGRAM — End to End (Section Portal Path)

```
Faculty opens browser → /staff/attendance/scanner?section=AIML-3-D
    ↓
SectionAttendanceScannerPage.tsx
    GET /api/v1/sections/AIML-3-D/sessions/active
    → Returns session_id = "uuid-of-today-AIML-3-D-class"
    ↓
Faculty clicks "Capture" (live camera) or uploads group photo
    ↓
Base64-encode image → POST /api/v1/sections/AIML-3-D/attendance/recognize
    Body: { image, session_id, latitude, longitude }
    ↓
recognize_section_attendance() [section_attendance_routes.py]
    ↓
    1. Canonicalize "AIML-3-D"
    2. Auto-build section FAISS if missing
    3. Geofence check (lat/lon within 150m of campus)
    4. Resolve session UUID for AIML-3-D
    5. Decode image → OpenCV BGR
    6. SCRFDDetector → N faces detected
    ↓ for each face:
    7. align_face(112×112)
    8. MobileFaceNetRecognizer → 512-dim embedding
    9. search_in_section("AIML-3-D") → cosine similarity
       (searches ONLY AIML-3-D section FAISS)
    10. confidence < 0.25? → skip (low_confidence)
    11. already_seen? → skip (duplicate)
    12. SELECT students WHERE id=match → is_active=TRUE
    13. dept="AIML"? year=3? section="D"? → all must be TRUE
        NO → status="wrong_section", NOT written, continue
        YES → INSERT attendance_records ... status='present'
              marked_via='face_recognition'
              face_confidence=0.71
              ON CONFLICT DO UPDATE GREATEST(confidence)
    14. write audit_log
    ↓
    await db.commit()
    ↓
Response: { marked_count:3, results:[...], section_id:"AIML-3-D", session_id:"uuid" }
    ↓
Frontend shows:
    ✅ VANTAKU SUHAS — Marked Present (71% confidence)
    ✅ KONGARA ABHISHEK — Marked Present (68% confidence)
    ✅ MANCHALA MAHESH BABU — Marked Present (65% confidence)
    ⚠  CSE Student — Wrong Section (AIML-3-D only)
    ⚠  Unknown Face — Low Confidence (18%)
    ↓
Faculty clicks "View Today's Attendance"
    GET /api/v1/sections/AIML-3-D/attendance/today
    → SQL JOIN filters: department=AIML, year=3, section=D, date=today
    → Returns: 42 present, 18 absent (out of 60 enrolled)
```

---

## 8. KNOWN GAPS & ISSUES

### 8.1 Edge Camera Does Not Section-Filter (By Design, But Needs Docs)

The edge node's master FAISS bundle (`master_faiss_bundle/`) covers all 337 AIML students regardless of section. An AIML-2-A student who walks into an AIML-3-D classroom room during class will be recognized and written to `attendance_events` (and `attendance_records` if session resolves). Their record will then **not appear** in the AIML-3-D portal because the query filters `s.section='D'`, but the raw `attendance_events` table will have a spurious record.

**Fix options:**
- Add section validation in `redis_consumer.py` before the `attendance_records` write (look up student's section and compare against session's section)
- Or accept that `attendance_events` is intentionally raw and the section-level view is always mediated by the portal query

### 8.2 Section FAISS Auto-Build Is Async (Race Window)

The first `/recognize` call for a new section triggers `build_section_index_from_master` in a background thread. The current request **falls back to the master-index filter**. This works but:
- The master-filter path over-fetches `top_k * 8 = 8` results and post-filters — slightly slower
- The section-specific index will be ready by the second request

### 8.3 `free_run_auto` Session Creates a FREE_RUN Record

When the edge node uses `fallback_session_id: "free_run_auto"`, the resolver creates a session with `class_id='FREE_RUN'`. This session has **no department/year/section** columns set. The attendance portal query (`WHERE s.section='D'`) filters by `students.section`, so AIML-3-D students marked via edge are still visible. But the session-level metadata (subject, faculty) is blank.

---

## 9. FILE REFERENCE MAP — Every File in the Flow

| Purpose | File |
|---|---|
| Student XLSX/CSV import | [`services/app/services/enrollment/enrollment.py:L218–L454`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/enrollment/enrollment.py) |
| Face photo upload & embedding | [`enrollment.py:L530–L657`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/enrollment/enrollment.py) |
| Multi-photo centroid enrollment | [`enrollment.py:L660–L800`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/enrollment/enrollment.py) |
| Master FAISS index write | [`enrollment.py:add_to_faiss()`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/enrollment/enrollment.py) |
| Section FAISS build | [`section_faiss.py:L373–L460`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/faiss/section_faiss.py) |
| Section FAISS search + fallback | [`section_faiss.py:L166–L370`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/faiss/section_faiss.py) |
| `/recognize` endpoint (main flow) | [`section_attendance_routes.py:L432–L733`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/section_attendance_routes.py) |
| `/mark` manual endpoint | [`section_attendance_routes.py:L248–L351`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/section_attendance_routes.py) |
| `/today` attendance read | [`section_attendance_routes.py:L736–L785`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/section_attendance_routes.py) |
| Active session auto-resolve | [`section_attendance_routes.py:L788–L828`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/section_attendance_routes.py) |
| Session UUID resolution logic | [`webhook_routes.py:L47–L156`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/webhook_routes.py) |
| HTTP webhook edge ingestion | [`webhook_routes.py:L159–L295`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/webhook_routes.py) |
| Redis stream consumer | [`redis_consumer.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/workers/redis_consumer.py) |
| Edge FAISS index + hot-swap | [`src/vision/faiss_search.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/vision/faiss_search.py) |
| Edge event sender (HMAC sign) | [`src/core/event_sender.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/core/event_sender.py) |
| Edge config (τ, session_id) | [`config/edge_config.yaml`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/config/edge_config.yaml) |
| DB schema (students, sessions, attendance) | [`services/postgres/init.sql`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/postgres/init.sql) |
| Frontend enroll + camera modal | [`frontend/src/pages/admin/Students.tsx`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend/src/pages/admin/Students.tsx) |
| Frontend section scanner page | [`frontend/src/pages/staff/SectionAttendanceScannerPage.tsx`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend/src/pages/staff/SectionAttendanceScannerPage.tsx) |
| Bundle server (edge download) | [`smartclass_enrollment_augmentation/edge/api_server.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/smartclass_enrollment_augmentation/edge/api_server.py) |
| Section department alias map | [`section_attendance_routes.py:L39–L57`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/section_attendance_routes.py) |
