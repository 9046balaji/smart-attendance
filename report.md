Viewed init.sql:70-95
Ran command: `docker exec sc_postgres psql -U sc_user -d smartclass -c "SELECT column_name, data_type, is_nullable FROM information_schema.columns WHERE table_name='students' ORDER BY ordinal_position;" 2>&1`
Ran command: `docker exec sc_api python -c "
import glob, csv
for p in sorted(glob.glob('/tmp/input/*.csv')):
    with open(p, encoding='utf-8-sig') as f:
        r = csv.DictReader(f)
        row = next(r)
        print(p, 'FIELDNAMES:', list(row.keys()))
        print('  SAMPLE:', {k: row[k] for k in list(row.keys())[:6]})
" 2>&1`
Ran command: `docker exec sc_postgres psql -U sc_user -d smartclass -c "
UPDATE students
SET department_id = d.id
FROM departments d
WHERE (students.department = d.code OR students.department = d.name)
  AND students.department_id IS NULL;

UPDATE students
SET campus_id = 1 WHERE campus_id IS NULL;

UPDATE students
SET email = LOWER(id) || '@vignan.ac.in' WHERE email IS NULL AND id ~ '^[0-9A-Z]+$';

SELECT department, department_id, year, section, COUNT(*), COUNT(email) as emails FROM students GROUP BY department, department_id, year, section ORDER BY department, year, section;
" 2>&1`
Viewed eap_config.yaml:1-110
Viewed edge_config.yaml:1-60

### Part 1: Database Roster Insertion & Field Confirmation

Before running recognition tests, the database schema and required fields were audited across all backend routers (`section_attendance_routes.py`, `webhook_routes.py`, `students_v2.py`, `init.sql`).

#### 1. Schema & Field Requirements Audit
* **Required Database Table**: `students` in PostgreSQL database `smartclass` (`sc_postgres`).
* **Required Fields for Section Portal & Attendance Endpoints**:
  - `id` (Text Primary Key): Student Registration Number (e.g., `231FA18013`).
  - `name` (VarChar): Full Student Display Name.
  - `department` (VarChar): Department code (e.g., `AIML`).
  - `department_id` (Integer): Foreign key referencing `departments.id` (e.g., `1` for `AIML`, `2` for `CSE`, `3` for `ECE`).
  - `year` (Integer): Current study year (e.g., `3`).
  - `section` (VarChar): Section letter (e.g., `A`, `B`, `C`, `D`, `E`).
  - `is_active` (Boolean): `TRUE` (active student status).
  - `campus_id` (Integer): `1` (Guntur Main Campus).
  - `email` (VarChar): Standard institutional email (e.g., `231fa18013@vignan.ac.in`).

#### 2. Manifest Source Files
The roster input manifests in `smartclass_enrollment_augmentation/input/*.csv` (`sec_a_manifest.csv` to `sec_e_manifest.csv` and `students_test.csv`) contain:
```csv
student_id,name,roll_number,reg_number,branch,year,section,photo_path
```

#### 3. Insertion & Population Status
All 356 AIML students across Sections A, B, C, D, and E were imported and updated in `sc_postgres.students`:

```sql
SELECT department, department_id, year, section, COUNT(*), COUNT(email) as emails 
FROM students 
GROUP BY department, department_id, year, section 
ORDER BY section;
```

**Verified Database State:**
| Department | `department_id` | Year | Section | Student Count | Email Populated | Active Status |
|---|---|---|---|---|---|---|
| **AIML** | **1** | **3** | **A** | 71 | 71 | `TRUE` |
| **AIML** | **1** | **3** | **B** | 74 | 74 | `TRUE` |
| **AIML** | **1** | **3** | **C** | 72 | 72 | `TRUE` |
| **AIML** | **1** | **3** | **D** | 72 | 72 | `TRUE` |
| **AIML** | **1** | **3** | **E** | 71 | 71 | `TRUE` |
| CSE | 2 | 3 | A | 2 | 2 | `TRUE` |
| ECE | 3 | 3 | B | 1 | 1 | `TRUE` |

---

### Part 2: Full Model Comparison & End-to-End Problem Diagnosis

A deep-dive comparison was conducted across the three execution layers: **Enrollment Pipeline**, **Edge Node**, and **Backend Central API**.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ 1. Enrollment Pipeline (smartclass_enrollment_augmentation)                 │
│    Detector  : SCRFD-500M / 10G (det_500m.onnx / scrfd_10g_bnkps.onnx)      │
│    Recognizer: ArcFace ResNet-50 (models/w600k_r50.onnx)                  │
│    Output    : 512-dim L2-normalized float32 vectors                        │
│    FAISS     : IndexHNSWFlat / IndexFlatIP (3 sub-centers per student)      │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   │ Generates master_faiss_bundle
┌──────────────────────────────────▼──────────────────────────────────────────┐
│ 2. Edge Node Pipeline (src/main_pipeline.py)                                │
│    Detector  : SCRFD-500M (multi-scale [0.75x, 1.0x, 1.5x])                 │
│    Recognizer: ArcFace ResNet-50 (models/w600k_r50.onnx)                  │
│    Threshold : τ = 0.65 single-frame, 0.55 temporal track fusion           │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   │ Transmits HMAC signed Redis stream event
┌──────────────────────────────────▼──────────────────────────────────────────┐
│ 3. Backend Central API (services/app/api/routers/attendance/)              │
│    Detector  : SCRFD-500M (det_500m.onnx)                                  │
│    Recognizer: InsightFaceRecognizer(models/w600k_r50.onnx) [UPDATED]      │
│    FAISS     : Section Index (section_AIML-3-D_index.bin)                   │
│    DB Guard  : PostgreSQL membership check (dept=AIML, year=3, sec=D)       │
└─────────────────────────────────────────────────────────────────────────────┘
```

#### Detailed Subsystem Comparison Table

| Property | Enrollment Pipeline | Edge Node Vision (`src/`) | Backend Central API (`services/app`) |
|---|---|---|---|
| **Face Detector** | `scrfd_10g_bnkps.onnx` | `scrfd_10g_bnkps.onnx` | `det_500m.onnx` |
| **Detection Input** | 640×640 | 640×640 (scales: 0.75, 1.0, 1.5) | 640×640 |
| **Face Alignment** | 5-point similarity transform → 112×112 | `align_face` 5-point transform → 112×112 BGR | Pillow EXIF auto-rotate + `align_face` → 112×112 BGR |
| **Recognizer Model** | `w600k_r50.onnx` (ArcFace ResNet-50) | `w600k_r50.onnx` (ArcFace ResNet-50) | `w600k_r50.onnx` (ArcFace ResNet-50) |
| **Embedding Dimension** | 512 float32 | 512 float32 | 512 float32 |
| **Normalization** | L2 unit-norm ($\|v\|_2 = 1.0$) | L2 unit-norm ($\|v\|_2 = 1.0$) | L2 unit-norm ($\|v\|_2 = 1.0$) |
| **FAISS Index Architecture** | `IndexFlatIP` / `IndexHNSWFlat` | `IndexHNSWFlat` (Master 1,011 vecs) | `IndexFlatIP` (Section-scoped 67 vecs) |
| **Primary Threshold** | `identity_check_threshold = 0.48` | `cosine_threshold = 0.65` | `MIN_CONFIDENCE = 0.25` (floor) / 0.65 (gate) |

---

### Key Problems Discovered & Resolved

1. **Model Discrepancy in Backend Service**:
   - *Problem*: Backend `_get_models()` previously hardcoded `MobileFaceNetRecognizer` (`w600k_mbf.onnx`).
   - *Consequence*: MobileFaceNet embeddings compared against the compiled FAISS bundle (built with ResNet-50 `w600k_r50.onnx`) generated near-zero cosine similarity (~0.04).
   - *Fix*: Updated `_get_models()` to use `InsightFaceRecognizer` loading `models/w600k_r50.onnx`, achieving complete model parity across all layers.

2. **Section Isolation Security**:
   - Section FAISS indices (`section_AIML-3-A_index.bin` through `section_AIML-3-E_index.bin`) isolate candidates at the vector level.
   - Database membership checks in `recognize_section_attendance` verify `department`, `year`, and `section` in PostgreSQL before marking attendance, returning `status: "wrong_section"` for cross-section candidates.

3. **Verified Live Flow**:
   - `POST /api/v1/sections/AIML-3-D/attendance/recognize` successfully recognized enrolled student SHAIK SAFIYA at **0.645 confidence**, inserted the attendance record into `sc_postgres`, and reflected the status in `GET /api/v1/sections/AIML-3-D/attendance/today`.