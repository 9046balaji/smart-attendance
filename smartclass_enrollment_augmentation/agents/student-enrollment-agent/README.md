---
title: Smart Attendance - Student Enrollment Agent
emoji: 📝
colorFrom: green
colorTo: blue
sdk: gradio
sdk_version: 5.34.2
app_file: app.py
pinned: false
license: mit
tags:
- student-enrollment
- face-recognition
- attendance
- faiss
- embedding
- smolagents
---

# 📝 Smart Attendance System - Student Enrollment Agent

An AI-powered agent that handles the complete student enrollment workflow for the SmartClass Attendance System, from CSV import to FAISS index update.

## 🎯 Purpose

This agent manages the end-to-end process of enrolling students into the face recognition attendance system:

1. **Bulk CSV Import** - Import thousands of students from CSV files
2. **Photo Upload** - Handle student photo uploads
3. **Face Detection** - Detect and validate faces in enrollment photos
4. **Quality Assessment** - Ensure photos meet quality standards
5. **Face Alignment** - Align faces to canonical pose
6. **Embedding Extraction** - Generate 512-dim embeddings using MobileFaceNet
7. **Face Augmentation** - Create lighting/pose variants for robustness
8. **FAISS Index Update** - Add embeddings to the search index
9. **Enrollment Verification** - Verify recognition works correctly

## 🏫 Deployment Context

Part of SmartClass Attendance System v3.0 for VFSTR (Deemed University):
- **4,000-5,000 students** across 18+ branches
- **15,000+ face embeddings** in production index
- **Section-scoped indices** for faster, more accurate recognition
- **DPDP Act 2023 compliant** data handling

## 🏗️ Architecture

### Core Components

1. **EnrollmentPipeline** (`enrollment_pipeline.py`) - High-level orchestration
   - Coordinates complete enrollment workflow
   - Manages single and batch enrollment
   - Handles CSV import with photo mapping
   - Provides enrollment statistics

2. **FaceProcessor** (`face_processor.py`) - Computer vision operations
   - Face detection (SCRFD/Haar cascades)
   - Quality assessment (FIQA metrics)
   - Face alignment (112x112 canonical pose)
   - Embedding extraction (MobileFaceNet ONNX)
   - Augmentation generation

3. **CSVImporter** (`csv_importer.py`) - Data import
   - CSV parsing and validation
   - Duplicate detection
   - Field mapping

4. **Tools** (`tools.py`) - smolagents integration
   - 12 tools exposing pipeline capabilities to LLM agents

## 🛠️ Tools (12)

| Tool | Description |
|------|-------------|
| `import_csv` | Bulk import students from CSV files |
| `validate_csv_format` | Validate CSV has required columns |
| `upload_photo` | Handle student photo upload |
| `detect_enrollment_face` | Detect face in enrollment photo |
| `assess_photo_quality` | FIQA quality assessment |
| `align_face` | Align face to 112x112 canonical pose |
| `extract_embedding` | Extract 512-dim embedding |
| `generate_augmentations` | Create lighting/pose variants |
| `update_faiss_index` | Add embedding to FAISS index |
| `verify_enrollment` | Test recognition returns correct ID |
| `batch_enroll_students` | Process multiple students |
| `get_enrollment_status` | Check enrollment progress |

## 📊 Enrollment Pipeline

### Workflow Stages

The `EnrollmentPipeline` class orchestrates 8 sequential stages:

```
1. Photo Validation ──► 2. Face Detection ──► 3. Quality Assessment
                                                        │
                                                        ▼
8. Verification ◄── 7. FAISS Update ◄── 6. Augmentation (optional)
                                                        │
                                                        ▼
                                        5. Embedding ◄── 4. Face Alignment
```

### Stage Details

| Stage | Function | Success Criteria | Failure Handling |
|-------|----------|------------------|------------------|
| 1. Validation | Check photo file exists | File readable | Return error immediately |
| 2. Detection | Detect face using SCRFD/Haar | Exactly 1 face found | Return "no face" or "multiple faces" |
| 3. Quality | Assess blur, lighting, pose | Pass FIQA thresholds | Return quality scores (optional skip) |
| 4. Alignment | Align to 112x112 canonical | Aligned face saved | Return alignment error |
| 5. Embedding | Extract 512-dim vector | Embedding .npy saved | Return extraction error |
| 6. Augmentation | Generate variants (optional) | Variants created | Continue without variants |
| 7. FAISS Update | Add to index + student map | Index updated atomically | Return FAISS error |
| 8. Verification | Test recognition | Top match = student_id | Log warning, continue |

### Batch Processing

```python
from enrollment_pipeline import EnrollmentPipeline

pipeline = EnrollmentPipeline(
    data_dir="data",
    model_path="models/w600k_mbf.onnx",
    faiss_index_path="data/faiss_index.bin"
)

# Single enrollment
result = pipeline.enroll_student(
    student_id="2024AIML015",
    photo_path="photos/2024AIML015.jpg",
    student_name="Jane Smith",
    section="AIML-3-A",
    branch="AIML",
    skip_quality_check=False,
    generate_variants=True
)

# Batch enrollment
students = [
    {"student_id": "2024CS001", "photo_path": "photos/001.jpg", "name": "John Doe", ...},
    {"student_id": "2024CS002", "photo_path": "photos/002.jpg", "name": "Jane Doe", ...}
]
results = pipeline.batch_enroll(students, continue_on_error=True)

# CSV import
results = pipeline.import_from_csv(
    csv_path="data/collage data/B. Tech.. Details - 2024-28.csv",
    photo_dir="photos/2024-batch",
    dry_run=False
)
```

## 📁 CSV Format

Expected columns in `data/collage data/` CSV files:

```csv
Student_ID,Roll_Number,Name,Branch,Section,Email,Phone
2024CS001,21B01A0501,John Doe,CSE,A,john@vfstr.edu,9876543210
2024AIML015,21B01A0515,Jane Smith,AIML,B,jane@vfstr.edu,9876543211
```

Required fields: `Student_ID`, `Name`, `Branch`, `Section`

## 📸 Photo Requirements

| Requirement | Specification |
|-------------|---------------|
| Format | JPEG, PNG |
| Min Resolution | 640x480 pixels |
| Face Size | Minimum 80x80 pixels |
| Position | Front-facing, centered |
| Lighting | Even, no harsh shadows |
| Expression | Neutral, mouth closed |

## 🔗 Integration

This agent integrates with:
- **FAISS Index Management Agent** - For index updates
- **Face Quality Agent** - For photo quality verification
- **Central Server API** - `/api/v1/students/bulk` endpoint

## 🚀 Usage

### Python API (Direct)

```python
from enrollment_pipeline import EnrollmentPipeline

# Initialize pipeline
pipeline = EnrollmentPipeline(
    data_dir="data",
    model_path="models/w600k_mbf.onnx",
    faiss_index_path="data/faiss_index.bin",
    student_map_path="data/student_map.json"
)

# Enroll single student
result = pipeline.enroll_student(
    student_id="2024AIML015",
    photo_path="photos/student.jpg",
    student_name="Jane Smith",
    section="AIML-3-A",
    branch="AIML"
)

if result.success:
    print(f"✓ Enrolled: {result.message}")
    print(f"  Embedding: {result.embedding_path}")
    print(f"  Quality: {result.quality_scores}")
else:
    print(f"✗ Failed at {result.stage}: {result.error}")

# Get enrollment statistics
stats = pipeline.get_enrollment_stats(section="AIML-3-A")
print(f"Total enrolled: {stats['total']}")
print(f"By section: {stats['by_section']}")
```

### Standalone Mode (No LLM)
```bash
python app.py
# Open http://localhost:7860
```

### With smolagents (LLM-powered)
```bash
HF_TOKEN=your_token python app.py
# Agent provides natural language guidance
```

## 📦 Dependencies

- `smolagents` - Agent framework
- `gradio` - Web UI
- `onnxruntime` - Model inference
- `faiss-cpu` - Vector similarity search
- `opencv-python-headless` - Image processing
- `pandas` - CSV handling

## 🪪 License

MIT - Free for educational use.
