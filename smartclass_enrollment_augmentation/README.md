# SmartClass Enrollment Augmentation Pipeline (EAP)

**Build production-ready face recognition bundles for classroom attendance systems**

The Enrollment Augmentation Pipeline transforms a single photo per student into a robust face recognition database. It generates identity-preserving image variants, validates them for quality, computes embeddings, and packages everything into a FAISS vector search bundle ready for real-time attendance tracking.

---

## 🎯 What Does This Do?

**Input:** One clear photo per student + a CSV with student details  
**Output:** A FAISS bundle (vector database) that can recognize students in classroom conditions

The pipeline handles:
- ✅ Poor lighting conditions (bright/dark classrooms)
- ✅ Different angles and head poses
- ✅ Glasses, partial occlusions
- ✅ Distance variations (front row vs back row)
- ✅ Real classroom backgrounds
- ✅ Temporal face changes (6-month updates without losing old appearance)

---

## 🚀 Quick Start (5 Minutes)

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

**Requirements:**
- Python 3.11 or higher
- Windows/Linux/macOS
- 4GB RAM minimum
- Optional: NVIDIA GPU for Tier-3 (not required for basic use)

### 2. Download Required Models

```bash
python download_models.py
```

This downloads face detection and recognition models (~200MB total).

### 3. Prepare Your Student Data

Create a CSV file like this:

```csv
student_id,name,roll_number,photo_path
CS2026001,Anjali Kumar,R001,photos/anjali.jpg
CS2026002,Ravi Sharma,R002,photos/ravi.jpg
CS2026003,Priya Singh,R003,photos/priya.jpg
```

**Photo Requirements:**
- Clear front-facing photo
- Good lighting
- Face clearly visible
- JPG or PNG format
- Minimum 112x112 pixels (higher resolution recommended)

### 4. Run Enrollment

```bash
python enroll.py --input students.csv --output ./faiss_bundle/
```

**That's it!** Your FAISS bundle is ready in `./faiss_bundle/`

The bundle contains:
- `faiss_index.bin` - Vector search index
- `student_map.json` - Student metadata
- `enrollment_report.html` - Visual quality report
- `audit_log.jsonl` - Complete audit trail

---

## 📊 How It Works (3-Tier Augmentation)

The pipeline uses a 3-tier approach to create robust face recognition:

### **Tier 1: Classical Augmentations** (Always Active ✓)
Fast, CPU-friendly transformations:
- Brightness adjustments (bright/dark classrooms)
- Rotation (head tilt)
- Gaussian noise (camera sensor noise)
- JPEG compression artifacts
- Histogram equalization (CLAHE)
- Gaussian blur

**Speed:** ~2 seconds per student  
**Variants:** 8-10 per student

### **Tier 2: Pose & Geometry Synthesis** (Active by Default ✓)
Advanced transformations using MediaPipe face mesh:
- Yaw rotation (left/right head turn)
- Pitch rotation (looking up/down)
- Illumination gradients (window light, shadows)
- Partial occlusions (hand, book, hair)
- Distance simulation (front row vs back row)
- Glasses overlay (from library)

**Speed:** ~8 seconds per student  
**Variants:** 12-15 per student

### **Tier 3: Generative Augmentation** (Optional, Disabled by Default)
AI-powered classroom context generation using NVIDIA FLUX API:
- Places student face in realistic classroom scenes
- Preserves identity while adding environmental context
- Requires NVIDIA API key (free tier available)

**Speed:** ~30 seconds per student  
**Variants:** 8 additional per student  
**Enable with:** `--tier3` flag

### **Background Compositor** (Always Active ✓)
Composites student faces onto real classroom photos from your institution:
- Uses photos from `assets/classroom_refs/`
- Simulates actual classroom conditions
- No GPU required

**Variants:** 12 per student (configurable in `config/eap_config.yaml`)

### **Identity Validation**
Every generated variant is validated:
- Computes cosine similarity with original photo
- Rejects variants below threshold (default: 0.35)
- Ensures all variants represent the same person
- Uses dual validation (primary + CVLFace secondary)

### **Embedding Aggregation**
Creates robust final embedding:
1. Computes centroid of all accepted variants
2. Weights each variant by quality (similarity to centroid)
3. Creates quality-weighted mean embedding
4. L2-normalizes for cosine similarity search

---

## 📁 Project Structure

```
smartclass_enrollment_augmentation/
├── enroll.py                    # Main CLI entry point
├── config/
│   └── eap_config.yaml         # All tunable parameters
├── pipeline/
│   ├── orchestrator.py         # Pipeline coordinator
│   ├── preprocessor.py         # Face detection & alignment
│   ├── tier1_classical.py      # Classical augmentations
│   ├── tier2_pose.py           # Pose synthesis
│   ├── tier3_generative.py     # Generative augmentation
│   ├── background_compositor.py # Classroom compositing
│   ├── identity_validator.py   # Similarity validation
│   ├── embedding_aggregator.py # FAISS index builder
│   └── checkpoint_manager.py   # Resume support
├── hub/
│   ├── database_manager.py     # SQLite Hub database
│   ├── cvlface_validator.py    # Secondary validator
│   └── models.py               # Database schema
├── edge/
│   └── edge_compiler.py        # Section-specific bundle compiler
├── models/                      # ONNX models (downloaded)
├── assets/
│   ├── classroom_refs/         # Your classroom photos
│   └── glasses_library/        # Glasses overlays
├── utils/
│   ├── report_generator.py     # HTML enrollment report
│   ├── audit_logger.py         # JSONL audit trail
│   └── io_helpers.py           # File utilities
└── tests/                       # Unit & integration tests
```

---

## 💡 Common Use Cases

### 1. Standard Full Enrollment (Recommended)

Enroll all students with Tier 1 + Tier 2 (Tier 3 stays off):

```bash
python enroll.py --input students.csv --output ./faiss_bundle/
```

### 2. Fast Enrollment (Tier 1 Only)

For quick testing or when time is limited:

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --no-tier2 --no-tier3
```

### 3. Maximum Quality (All Tiers)

When you need the best possible recognition:

```bash
export NVIDIA_API_KEY="nvapi-your-key-here"
python enroll.py --input students.csv --output ./faiss_bundle/ --tier3
```

### 4. Save Variant Images for Quality Check

Inspect generated variants visually:

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ \
  --save-variants ./variants_output/
```

This creates folders like `variants_output/R001_Anjali-Kumar/accepted/` with all variant images.

### 5. Resume Interrupted Enrollment

If enrollment was interrupted (power loss, crash):

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --resume
```

The pipeline automatically resumes from the last checkpoint.

### 6. Incremental Enrollment (Add New Students)

Only enroll students not already in the database:

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --mode incremental
```

### 7. Update Student Photo (Temporal Face Update)

When a student's appearance changes (haircut, glasses, 6 months later):

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ \
  --mode update_student --student-id CS2026001 --session-version 2
```

This keeps both old and new appearance active (multi-session tracking).

### 8. Compile Section-Specific Edge Bundle

Create a lightweight bundle for a specific classroom:

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ \
  --compile-edge --target 2026/CSE/A --edge-output ./bundles/room_101/
```

### 9. Multi-Section Compilation

Compile bundles for multiple sections in one command:

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ \
  --compile-edge --target 2026/CSE/A,2026/CSE/B,2026/CSE/C \
  --edge-output ./bundles/
```

### 10. Bulk Operations (Add/Update/Move/Delete Many Students)

Process multiple operations from a single CSV:

```bash
python enroll.py --mode bulk_actions --changes-csv changes.csv \
  --output ./faiss_bundle/ --compile-edge
```

**changes.csv format:**

```csv
operation,student_id,name,roll_number,branch,year,section,photo_path,target_path,hard_delete
enroll,CS2026010,New Student,R010,CSE,2026,A,photos/new.jpg,,,
update,CS2026002,Ravi Sharma,R002,CSE,2026,A,photos/ravi_new.jpg,,,
move,CS2026003,,,,,,,,2026/CSE/B,
delete,CS2026004,,,,,,,,,false
reactivate,CS2026005,,,,,,,,,
```

**Operations:**
- `enroll` - Add new student
- `update` - Update student photo (new session)
- `move` - Move student to different section
- `delete` - Deactivate student (soft delete) or permanently remove (hard delete)
- `reactivate` - Reactivate previously deleted student

---

## ⚙️ Configuration

Main config file: `config/eap_config.yaml`

### Key Settings

```yaml
pipeline:
  enable_tier2: true              # Tier-2 pose synthesis
  enable_tier3: false             # Tier-3 generative (disabled by default)
  min_valid_variants: 10          # Alert if fewer variants accepted
  identity_check_threshold: 0.35  # Similarity threshold (lower = more strict)
  use_gpu: false                  # Enable GPU acceleration
  random_seed: 42                 # For reproducible results

tier1:
  brightness_up_gamma: 1.4        # Bright classroom simulation
  brightness_down_gamma: 0.7      # Dark classroom simulation
  rotate_left_deg: -15.0          # Head tilt left
  rotate_right_deg: 15.0          # Head tilt right

tier2:
  yaw_soft_deg: 20.0              # Soft head turn
  yaw_hard_deg: 28.0              # Hard head turn
  pitch_deg: 15.0                 # Looking up/down
  glasses_library: "assets/glasses_library/"

tier3:
  api_key: ""                     # Leave blank to use NVIDIA_API_KEY env var
  num_variants: 8                 # Number of generative variants
  mode: "img2img"                 # CRITICAL: Always use img2img
  strength: 0.60                  # Noise strength (0.55-0.65 recommended)

# Optional face quality enhancement for low-quality source photos
# Uses CodeFormer — do NOT use GFPGAN (hallucinates facial features)
restoration:
  enabled: false                  # Enable once codeformer.pth is downloaded
  model_path: "models/codeformer.pth"  # Path to CodeFormer weights (~375 MB)
  apply_on_status: "FLAG"         # Trigger on: "FLAG", "REJECT", or "PASS"
  max_similarity_drop: 0.03       # Roll back if identity similarity drops more than this
  fidelity_weight: 0.7            # CodeFormer w parameter — controls identity vs quality
                                  # Range: 0.0 (max enhancement) to 1.0 (max identity)
                                  # Minimum recommended: 0.7 to preserve identity
  device: "cpu"                   # Inference device: "cpu" or "cuda"

compositor:
  enabled: true
  refs_dir: "assets/classroom_refs/"
  max_variants: 12                # Classroom background variants
```

### CLI Overrides

CLI flags override config file settings:

```bash
# Disable Tier-2
python enroll.py --input students.csv --no-tier2

# Enable Tier-3
python enroll.py --input students.csv --tier3

# Enable GPU
python enroll.py --input students.csv --gpu

# Change random seed
python enroll.py --input students.csv --seed 123

# Change log level
python enroll.py --input students.csv --log-level DEBUG
```

---

## 🔧 Advanced Features

### Hub Database (Multi-Session Tracking)

The Hub database (`eap_hub.db`) stores:
- Student records with section hierarchy
- Multiple embedding sessions per student
- Temporal face versioning
- Audit trail

**Benefits:**
- Track student appearance changes over time
- Support section transfers
- Incremental enrollment
- Soft delete with reactivation

**Enable Hub:**

Set `DATABASE_URL` environment variable or in config:

```yaml
database:
  url: "sqlite:///eap_hub.db"
```

### Edge Compilation

Compile section-specific bundles for edge devices:

```bash
# Single section
python edge/edge_compiler.py --target 2026/CSE/A --output ./bundles/room_101/

# Multiple sections
python edge/edge_compiler.py --targets 2026/CSE/A,2026/CSE/B --output ./bundles/

# All sections
python edge/edge_compiler.py --target ALL --output ./bundles/university/
```

**Aggregation modes:**

```bash
# Session-centroid (recommended, smaller bundles)
python edge/edge_compiler.py --target ALL --aggregation session-centroid

# All embeddings (backward-compatible, larger bundles)
python edge/edge_compiler.py --target ALL --aggregation all
```

### Checkpoint & Resume

The pipeline automatically saves checkpoints every 500 students (configurable).

If interrupted, resume with:

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --resume
```

Checkpoints are stored in `<output>/.checkpoint/`

### Manifest Builder

Generate student CSV from section spreadsheets:

```bash
python build_manifests.py \
  --data-files "data/collage data/B. Tech.. Details - 2025-29.csv" \
  --photo-dir "photos" \
  --output all_students.csv
```

This scans photo directories and matches them with spreadsheet data.

---

## 🧪 Testing & Validation

### Run Tests

```bash
# All tests
pytest tests -v

# Specific test
pytest tests/test_tier1.py -v

# With coverage
pytest tests --cov=pipeline --cov-report=html
```

### Generate Test Data

Create synthetic test data:

```bash
python make_test_data.py --count 10
```

This creates `students_test.csv` with 10 synthetic students.

### Smoke Test

Quick validation of the entire pipeline:

```bash
python smoke_test.py
```

### Visual Quality Check

Always inspect the enrollment report:

```bash
# Open in browser
open faiss_bundle/enrollment_report.html
```

The report shows:
- Per-student variant counts
- Acceptance/rejection rates
- Quality scores
- Warnings and errors

---

## 🐛 Troubleshooting

### No Face Detected

**Problem:** `No face detected in source image`

**Solutions:**
- Use clearer front-facing photos
- Ensure good lighting
- Check minimum resolution (112x112)
- Verify photo file is not corrupted

### Very Low Accepted Variants

**Problem:** Most variants rejected by identity validator

**Solutions:**
- Lower `identity_check_threshold` in config (try 0.30)
- Check source photo quality
- Use `--save-variants` to inspect rejected images
- Verify face is clearly visible in source

### Tier-3 Not Running

**Problem:** Tier-3 variants not generated

**Solutions:**
- Ensure `--tier3` flag is present
- Set `NVIDIA_API_KEY` environment variable
- Check API key is valid
- Verify network connectivity
- Check logs for API errors

### Slow Performance

**Problem:** Enrollment takes too long

**Solutions:**
- Disable Tier-3 (default behavior)
- Use `--no-tier2` for fastest mode
- Reduce `compositor.max_variants` in config
- Enable GPU with `--gpu` (if available)
- Process smaller batches

### Out of Memory

**Problem:** Process crashes with memory error

**Solutions:**
- Reduce batch size (process fewer students at once)
- Disable Tier-3
- Reduce `compositor.max_variants`
- Close other applications
- Use machine with more RAM

### Windows Path Too Long

**Problem:** `FileNotFoundError` or path errors on Windows

**Solutions:**
- Use shorter output directory paths
- Set `CVLFACE_HF_CACHE=C:\hf_cache` environment variable
- Enable long path support in Windows

### Model Download Fails

**Problem:** `download_models.py` fails

**Solutions:**
- Check internet connectivity
- Verify firewall settings
- Try manual download from model URLs
- Check disk space

---

## 🔒 Security & Privacy

### Sensitive Data Handling

- Never commit `.env` files with API keys
- Use environment variables for secrets
- Rotate API keys if exposed
- Restrict access to FAISS bundles (contain biometric data)

### FAISS Encryption

The system supports encrypted FAISS artifacts:

```yaml
faiss_sync:
  encryption_enabled: true
  sync_url: "https://central-server/api/v1/system/faiss/index.enc"
```

Encryption uses AES-256 with keys stored in volatile memory.

### Audit Trail

All operations are logged to `audit_log.jsonl`:

```json
{"ts": 1714234567.89, "event": "student_enrolled", "student_id": "CS2026001", "variants_accepted": 28}
{"ts": 1714234568.12, "event": "student_updated", "student_id": "CS2026002", "session_version": 2}
```

### Data Retention

Use `dpdp_purge.py` to remove old audit logs:

```bash
python dpdp_purge.py --days 90 --audit-log faiss_bundle/audit_log.jsonl
```

---

## 📚 Additional Resources

### Documentation

- `docs/00_PROJECT_OVERVIEW.md` - System architecture
- `docs/01_ARCHITECTURE_CURRENT.md` - Current implementation
- `docs/03_MODEL_ANALYSIS.md` - Model selection rationale
- `docs/07_SCALE_ANALYSIS_15K.md` - Performance at scale

### Model Information

- Face Detector: SCRFD 2.5G (ONNX)
- Face Recognizer: ArcFace W600K (ONNX)
- Face Mesh: MediaPipe Face Landmarker
- Secondary Validator: CVLFace AdaFace ViT

### Support

For issues or questions:
1. Check this README
2. Review documentation in `docs/`
3. Check test files for examples
4. Review audit logs for errors

---

## 🎓 Example Workflows

### Workflow 1: New Academic Year Setup

```bash
# 1. Prepare student data
python build_manifests.py \
  --data-files "data/2026_admissions.csv" \
  --photo-dir "photos/2026" \
  --output students_2026.csv

# 2. Run full enrollment
python enroll.py --input students_2026.csv --output ./faiss_bundle/

# 3. Compile section bundles
python enroll.py --input students_2026.csv --output ./faiss_bundle/ \
  --compile-edge --target 2026/CSE/A,2026/CSE/B,2026/CSE/C \
  --edge-output ./bundles/

# 4. Deploy bundles to edge devices
# Copy bundles/ to each classroom device
```

### Workflow 2: Mid-Year Updates

```bash
# 1. Prepare changes CSV
# changes.csv contains new students, transfers, photo updates

# 2. Apply all changes
python enroll.py --mode bulk_actions --changes-csv changes.csv \
  --output ./faiss_bundle/ --compile-edge --continue-on-error

# 3. Review report
open faiss_bundle/enrollment_report.html
```

### Workflow 3: Quality Assurance

```bash
# 1. Enroll with variant saving
python enroll.py --input students.csv --output ./faiss_bundle/ \
  --save-variants ./variants_qa/

# 2. Review variants visually
# Check variants_qa/R001_Student-Name/accepted/
# Check variants_qa/R001_Student-Name/variants_manifest.txt

# 3. Adjust threshold if needed
# Edit config/eap_config.yaml: identity_check_threshold

# 4. Re-run if necessary
python enroll.py --input students.csv --output ./faiss_bundle/
```

---

## 📊 Performance Benchmarks

**Test System:** Intel i7-10700K, 32GB RAM, No GPU

| Mode | Students | Time | Speed |
|------|----------|------|-------|
| Tier 1 Only | 100 | 3.5 min | ~2 sec/student |
| Tier 1 + 2 (Default) | 100 | 13 min | ~8 sec/student |
| Tier 1 + 2 + 3 | 100 | 52 min | ~31 sec/student |

**With GPU (NVIDIA RTX 3060):**

| Mode | Students | Time | Speed |
|------|----------|------|-------|
| Tier 1 + 2 | 100 | 8 min | ~5 sec/student |
| Tier 1 + 2 + 3 | 100 | 35 min | ~21 sec/student |

**Scaling:**
- 1,000 students (Tier 1+2): ~2.2 hours
- 5,000 students (Tier 1+2): ~11 hours
- 15,000 students (Tier 1+2): ~33 hours

Use checkpointing for large batches.

---

## 🤝 Contributing

This is an internal project for SmartClass attendance system. For modifications:

1. Run tests before committing
2. Update documentation
3. Follow existing code style
4. Add tests for new features

---

## 📄 License

See `LICENSE.md` for details.

---

## 🙏 Acknowledgments

- InsightFace for face detection and recognition models
- MediaPipe for face mesh and pose estimation
- FAISS for efficient vector search
- NVIDIA for FLUX generative models
- CVLFace for secondary validation

---

**Ready to enroll your students? Start with the Quick Start section above!**
