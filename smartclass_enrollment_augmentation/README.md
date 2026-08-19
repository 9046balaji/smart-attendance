# SmartClass AI Enrollment Augmentation Pipeline (EAP)

## Overview
The SmartClass Enrollment Augmentation Pipeline (EAP) handles student face enrollment for the SmartClass distributed face recognition system. Given a single source photograph per student, the pipeline evaluates image quality, verifies liveness, and generates a synthetic cohort of photometric, geometric, pose, and background variations. This augmentation expands representation in the face embedding space, compensating for classroom environment factors such as variable illumination, head rotations up to 60 degrees, distance scale changes, and minor occlusions to maintain recognition accuracy at the edge nodes.

## Architecture

```
                                  [ Raw Student Photo ]
                                            │
                                            ▼
                              [ Face Detection (SCRFD 2.5G) ]
                                            │
                                  ┌─────────┴─────────┐
                        (Fail)    │                   │   (Pass)
                        ┌─────────┘                   └─────────┐
                        │                                       │
            [ CLAHE Equalization ]                              ▼
                        │                            [ MediaPipe Guardrails ]
             (Retry)    │                       (closed eyes, yawn, occlusion)
            ┌───────────┴───────────┐                           │
            │                       │                           ▼
         (Fail)                  (Pass)              [ MiniFASNet Liveness ]
            │                       │                   (spoof verification)
            ▼                       ▼                           │
        [ REJECT ]        [ ArcFace Alignment ]                 ▼
                              (112x112 BGR)           [ ArcFace Alignment ]
                                    │                     (112x112 BGR)
                                    └─────────┬─────────┘
                                              │
                                              ▼
                              [ Tier-1 Photometric/Noise ]
                                     (17 Variants)
                                              │
                                              ▼
                              [ Tier-2 Pose/Geometric/Shadow ]
                                     (15 Variants)
                                              │
                                              ▼
                              [ Classroom Background Compositor ]
                                  (Seats & Occlusions)
                                              │
                                              ▼
                              [ Identity Preservation Check ]
                             (MobileFaceNet + CVLFace ViT-B)
                                              │
                                              ▼
                              [ Centroid & Sub-Center Clustering ]
                                     (Spherical K-Means)
                                              │
                                              ▼
                                   [ Indexing & Persistence ]
                             (PostgreSQL Hub DB + FAISS HNSW)
                                              │
                                              ▼
                                     [ Compiled Bundle ]
```

## 🗺️ System Overview & Architecture

The EAP transforms a single high-quality student photo into a robust FAISS search bundle. This bundle runs on classroom edge nodes to detect faces under varying conditions (such as low lighting, extreme seating angles, occlusion, and distance).

```mermaid
graph TD
    A[Raw Student Photo & CSV] --> B[Face Preprocessor & Detector - SCRFD]
    B --> C{Quality Gates Check}
    C -- Reject (Status: REJECT) --> D[Enrollment Failed / Logged]
    C -- Ambiguous Spoof (Class 2) --> D2[Manual Review Queue]
    C -- Flagged/Blurry (Status: FLAG) --> E[CodeFormer/RestoreFormer++ Restoration]
    C -- Pass (Status: PASS) --> F[Tier-1: Classical Augmentations]
    E --> F
    F --> G[Tier-2: Pose & Occlusion Synthesis]
    G --> H[Classroom Background Compositor]
    F --> I[Identity Similarity Validator]
    G --> I
    H --> I
    I -- Similarity >= 0.48 --> J[Weighted Centroid Aggregator]
    I -- Similarity < 0.48 --> K[Rejected Variants Logged]
    J --> L[PostgreSQL Hub Database Sync]
    L --> M[Edge Bundle Compiler]
```
## Components

### preprocessor (`pipeline/preprocessor.py`)
- **Purpose:** Detects faces using the SCRFD 2.5G model, applies 5-point landmark affine alignment to a canonical 112x112 ArcFace crop, and runs input quality, liveness, and facial configuration guardrails.
- **Key Classes:** `FacePreprocessor`, `QualityAssessment`, `PreprocessResult`
- **Key Config Keys:** `pipeline.use_gpu`, `pipeline.detector`, `detector.mode`

### tier1_classical (`pipeline/tier1_classical.py`)
- **Purpose:** Generates 17 photometric, blur, noise, and basic geometric alterations using OpenCV and NumPy, executing operations concurrently via a thread pool.
- **Key Classes:** `Tier1Augmentor`, `Tier1Config`
- **Key Config Keys:** `tier1` parameters (`brightness_up_gamma`, `brightness_down_gamma`, `rotate_left_deg`, `rotate_right_deg`, `gaussian_noise_sigma`, `jpeg_compress_quality`, `clahe_clip_limit`, `clahe_grid_size`, `blur_kernel_size`, `blur_sigma`, `flip_similarity_min`, `random_erase_fraction`, `color_jitter_hue_max`, `cutout_fraction`, `downscale_factor`, `webp_quality`)

### tier2_pose (`pipeline/tier2_pose.py`)
- **Purpose:** Synthesizes head poses (yaw, pitch, roll), synthetic directional lighting shadows, distance scale changes, glasses overlays, and facial occlusions using a 468-point MediaPipe face mesh and 2D perspective warps.
- **Key Classes:** `Tier2PoseSynthesizer`, `Tier2Config`
- **Key Config Keys:** `tier2` parameters (`yaw_soft_deg`, `yaw_hard_deg`, `pitch_deg`, `roll_deg`, `illum_bright`, `illum_dark`, `occlusion_top_ratio`, `occlusion_side_ratio`, `distance_far_scale`, `distance_close_scale`, `glasses_library`, `use_3ddfa`)

### background_compositor (`pipeline/background_compositor.py`)
- **Purpose:** Scales and blends aligned student face crops onto specific physical seats within classroom reference images, matching local illumination and applying a face-radius-proportional 2D Gaussian falloff mask.
- **Key Classes:** `BackgroundCompositor`, `ClassroomRef`, `SeatZone`
- **Key Config Keys:** `compositor.enabled`, `compositor.refs_dir`, `compositor.seat_config`, `compositor.max_variants`

### identity_validator (`pipeline/identity_validator.py`)
- **Purpose:** Extracts 512-dimensional embeddings of augmented variants using an ONNX runtime recognizer backend and filters out any variant whose cosine similarity drops below the preservation threshold.
- **Key Classes:** `IdentityValidator`, `MobileFaceNetBackend`, `AdaFaceBackend`, `FaceNetBackend`, `MagFaceBackend` (stub)
- **Key Config Keys:** `pipeline.identity_check_threshold`, `models.recognizer`, `embedding.backend`

### embedding_aggregator (`pipeline/embedding_aggregator.py`)
- **Purpose:** Integrates valid candidate embeddings into a single L2-normalized vector using weighted averaging anchored to the source image's similarity and compiles a standard FAISS IndexFlatIP vector store.
- **Key Classes:** `EmbeddingAggregator`, `StudentEntry`
- **Key Config Keys:** `output.bundle_dir`, `aggregation.weight_mode`

### orchestrator (`pipeline/orchestrator.py`)
- **Purpose:** Coordinates the EAP execution lifecycle, managing batch partitioning, file directory structures, checkpoint writes, database operations, and reporting.
- **Key Classes:** `EnrollmentOrchestrator`
- **Key Config Keys:** `pipeline.checkpoint_every`, `pipeline.min_valid_variants`, `pipeline.random_seed`

### database_manager (`hub/database_manager.py`)
- **Purpose:** Manages relational connections, schema definitions, and CRUD transactions against the PostgreSQL database containing enrolled student records, node structures, and temporal embedding versions.
- **Key Classes:** `DatabaseManager`
- **Key Config Keys:** Env-configured `DATABASE_URL`

### drift_healer (`hub/drift_healer.py`)
- **Purpose:** Performs DBSCAN clustering on historical student embeddings stored in the Hub database to identify and deactivate vectors that have drifted from the authentic manifold.
- **Key Classes:** `DriftHealer`, `DriftHealerConfig`
- **Key Config Keys:** `drift_healing` parameters (`eps`, `min_samples`, `max_drift_ratio`, `auto_heal`, `min_embeddings`, `report_dir`)

### edge_compiler (`edge/edge_compiler.py`)
- **Purpose:** Extracts active student embeddings from the central PostgreSQL database matching a path prefix and compiles local, deployable FAISS IndexHNSWFlat files.
- **Key Classes:** None (module-level compilation methods)
- **Key Config Keys:** `hnsw` parameters (`enabled`, `M`, `efConstruction`, `efSearch`)

### cvlface_validator (`hub/cvlface_validator.py`)
- **Purpose:** Provides a secondary identity gate using the HuggingFace CVLFace ViT-Base model, verifying preservation in a separate embedding space.
- **Key Classes:** `CVLFaceValidator`
- **Key Config Keys:** `cvlface` parameters (`model_cache_dir`, `threshold`, `required`)

### lru_subcenter_pool (`hub/lru_subcenter_pool.py`)
- **Purpose:** Implements active memory slot boundaries per student, locking the primary enrollment vector in slot 0 and managing 4 dynamic slots via Least Recently Used (LRU) eviction.
- **Key Classes:** `LRUSubCenterPool`, `PoolConfig`
- **Key Config Keys:** None (uses code-level configuration mappings)

---

## Augmentation Tiers

### Tier-1 Classical
Photometric and geometric variations generated sequentially or in parallel using only OpenCV and NumPy.
- `brightness_up`: Power-law gamma transformation ($I_{out} = I_{in}^{1/1.4}$) to simulate overhead lighting.
- `brightness_down`: Power-law gamma transformation ($I_{out} = I_{in}^{1/0.7}$) to simulate shadowed corners.
- `rotate_left`: Affine rotation of $-15$ degrees.
- `rotate_right`: Affine rotation of $+15$ degrees.
- `flip_horizontal`: Mirroring with a similarity guard validation.
- `gaussian_blur`: Blurring with a $3\times3$ kernel and $\sigma=1.0$ to model defocusing.
- `jpeg_compress`: JPEG encoding at quality $60$ to model compression.
- `grayscale`: Channel collapse to 3-channel monochrome.
- `clahe_contrast`: CLAHE contrast adjustment with a clip limit of $3.0$ and a grid tile of $8\times8$.
- `iso_noise`: Poisson noise simulation modeling camera sensor noise.
- `motion_blur`: Seeded directional motion blur simulating motion.
- `random_erasing`: Erasing $20\%$ of the face area to model foreground occlusions.
- `color_jitter`: Seeded hue shift up to $\pm10$ degrees.
- `cutout`: $22\%$ black square cutout to force feature dependency distribution.
- `downscale_upscale`: Upscaling a $28\times28$ downscaled image (factor of 4) to model resolution loss.
- `codec_cascade`: Cascaded compression (JPEG quality 60 $\rightarrow$ WebP quality 40 $\rightarrow$ JPEG) modeling lossy network loops.
- `histogram_stretch`: Contrast stretching modeling overexposed backlighting.

### Tier-2 Pose & Geometry
Warp transformations, illumination gradients, and occlusions utilizing estimated 3D face structure.
- `yaw_left_soft`: Simulated head turn left using $20$ degrees MediaPipe yaw warp.
- `yaw_right_soft`: Simulated head turn right using $20$ degrees yaw warp.
- `yaw_left_hard`: Simulated head turn left using $35$ degrees yaw warp.
- `yaw_right_hard`: Simulated head turn right using $35$ degrees yaw warp.
- `distance_far`: Scaling down face region to $50\%$ to simulate distance.
- `distance_close`: Scaling up face region to $130\%$ to simulate proximity.
- `illum_side_left`: Lighting gradient scaling from $1.35$ (left) down to $0.55$ (right).
- `illum_side_right`: Lighting gradient scaling from $1.35$ (right) down to $0.55$ (left).
- `illum_top`: Vertical lighting gradient scaling from $1.35$ (top) down to $0.55$ (bottom).
- `occlude_top`: $20\%$ height mask blocking the upper face.
- `occlude_left`: $30\%$ width mask blocking the left side of the face.
- `occlude_bottom`: $30\%$ height mask blocking the lower face.
- `glasses_overlay`: Transparent png eyewear overlays sourced from `assets/glasses_library/`.
- `roll_left`: Out-of-plane rotation of $-10$ degrees.
- `roll_right`: Out-of-plane rotation of $+10$ degrees.

### Background Compositor
Blends the student's face crop directly into खाली (empty) Vignan classroom chairs. Reference configurations define individual `SeatZone` objects, which include coordinates (`cx`, `cy`) and a `face_radius` parameter based on row distance (approx. $35\text{--}50\text{px}$ for the front row, $22\text{--}34\text{px}$ for the middle, and $12\text{--}22\text{px}$ for the back row). The compositor scales the face, applies the local average brightness of the seat location, and blends it using an adaptive 2D Gaussian falloff mask. A maximum of $12$ seat variants can be generated.

---

## Quality Gates

Source images must clear five distinct quality gates prior to augmentation.

| Gate | Metric | PASS | FLAG | REJECT |
| :--- | :--- | :--- | :--- | :--- |
| **Resolution** | Minimum Dimension / Face Pixel Count | $\ge 640\times480$ / $\ge 112\times112\text{px}$ face | N/A | $< 320\times320$ / $< 112\times112\text{px}$ face |
| **Lighting** | Mean Gray-Level Intensity / Standard Dev | Mean $[80, 200]$ / Std $\ge 25$ | Mean $[50, 80)$ or $(200, 220]$ | Mean $< 50$ or $> 220$ |
| **Blur** | Laplacian Variance | $\ge 100.0$ | $[50.0, 100.0)$ | $< 50.0$ |
| **Occlusion** | Average Eye Aspect Ratio (EAR) | $\ge 0.25$ | $[0.20, 0.25)$ or winking ratio $< 0.5$ | $< 0.20$ |
| **Occlusion** | Lip spread ratio / ROI Std Dev | Spread $\ge 0.005$ / ROI Std $\ge 20$ | Spread $< 0.005$ or ROI Std $< 20$ | N/A |
| **Pose** | Yaw / Pitch / Roll (MediaPipe solvePnP) | Yaw $\le 15^\circ$, Roll $\le 10^\circ$ | Yaw $(15^\circ, 25^\circ]$, Pitch $\le 20^\circ$, Roll $(10^\circ, 15^\circ]$ | Yaw $> 35^\circ$, Pitch $> 30^\circ$, Roll $> 25^\circ$ |
| **Liveness** | MiniFASNet Spoof Classification | Class 1 (Real Face) | Class 2 (Screen/Glare) $\rightarrow$ Review Queue | Class 0 (Printed/Paper Spoof) |
| **Liveness** | MediaPipe Blink / Jaw Open | Blink Left/Right $\le 0.65$ / Jaw $\le 0.80$ | N/A | Blink Left/Right $> 0.65$ / Jaw $> 0.80$ |

---

## Configuration Reference

Parameters are configured in `config/eap_config.yaml`.

| Section | Key | Default | Description |
| :--- | :--- | :--- | :--- |
| **pipeline** | `enable_tier2` | `true` | Enables Tier-2 pose and geometric synthesis. |
| **pipeline** | `min_valid_variants` | `10` | Minimum accepted variants required per student. |
| **pipeline** | `identity_check_threshold`| `0.48` | Cosine similarity threshold for identity checks. |
| **pipeline** | `random_seed` | `42` | Global random seed for reproducible augmentations. |
| **pipeline** | `checkpoint_every` | `10` | Student interval count for auto-saving checkpoints. |
| **pipeline** | `use_gpu` | `true` | Enables GPU execution for ONNX models. |
| **pipeline** | `batch_chunk_size` | `4` | Number of students processed per batch block. |
| **models** | `detector` | `"models/scrfd_2.5g_bnkps.onnx"` | Path to the SCRFD face detector model. |
| **models** | `recognizer` | `"models/w600k_mbf.onnx"` | Path to the recognizer model. |
| **tier1** | (all parameters) | (see Tier-1 list) | Individual limits, thresholds, and bounds for Tier-1. |
| **tier2** | (all parameters) | (see Tier-2 list) | Angles, scales, ratios, and dirs for Tier-2. |
| **output** | `bundle_dir` | `"./faiss_bundle/"` | Output directory for compiled FAISS bundles. |
| **logging** | `log_level` | `"INFO"` | Global logging output filter level. |
| **logging** | `audit_log_path` | `"./logs/audit_logs.jsonl"` | Target file path for JSONL audit logging. |
| **cvlface** | `model_cache_dir` | `"./models/cvlface_adaface_vit_base_kprpe_webface12m/"` | Directory path for CVLFace model parameters. |
| **cvlface** | `threshold` | `0.40` | Deployed CVLFace cosine similarity threshold. |
| **cvlface** | `required` | `false` | Enables/disables CVLFace validation gate checks. |
| **restoration**| `enabled` | `true` | Enables face quality restoration on flagged sources. |
| **restoration**| `model_path` | `"models/codeformer.pth"` | File path to the CodeFormer model parameters. |
| **restoration**| `apply_on_status` | `"FLAG"` | Quality status trigger for restoration. |
| **restoration**| `max_similarity_drop`| `0.03` | Maximum identity similarity drop allowed. |
| **restoration**| `fidelity_weight` | `0.7` | CodeFormer fidelity weighting factor. |
| **restoration**| `device` | `"cuda"` | Execution target device ("cpu" or "cuda"). |
| **detector** | `mode` | `"scrfd"` | Target face detection backend identifier. |
| **embedding** | `backend` | `"mobilefacenet"` | Target face recognition backend identifier. |
| **aggregation**| `weight_mode` | `"source_sim"` | Aggregation strategy weighting anchor. |
| **compositor** | `enabled` | `true` | Enables empty-chair background compositing. |
| **compositor** | `refs_dir` | `"assets/classroom_refs/"` | Directory containing empty classroom photos. |
| **compositor** | `seat_config` | `"assets/seat_configs.json"` | JSON coordinate mapping file for classroom seats. |
| **compositor** | `max_variants` | `12` | Upper limit of background compositor variants. |
| **sub_center** | `enabled` | `true` | Enables K-Means sub-center vector compilation. |
| **sub_center** | `k` | `3` | Number of sub-center clusters compiled per student. |
| **sub_center** | `kmeans_algorithm` | `"spherical"` | Distance measurement space metric. |
| **sub_center** | `max_iterations` | `20` | Maximum K-Means execution iterations. |
| **sub_center** | `random_state` | `42` | K-Means initialization random state seed. |
| **hnsw** | `enabled` | `true` | Enables IndexHNSWFlat graph index compilation. |
| **hnsw** | `M` | `32` | Max links per node in HNSW index graph. |
| **hnsw** | `efConstruction` | `200` | Depth evaluation search window during index build. |
| **hnsw** | `efSearch` | `64` | Depth evaluation search window during edge query. |
| **drift_healing**| `eps` | `0.30` | Cosine distance boundary for DBSCAN. |
| **drift_healing**| `min_samples` | `3` | Minimum sample count for DBSCAN clusters. |
| **drift_healing**| `max_drift_ratio` | `0.40` | Maximum allowed outlier fraction. |
| **drift_healing**| `auto_heal` | `false` | Disables auto-deactivation of outlier vectors. |
| **drift_healing**| `min_embeddings` | `5` | Minimum embeddings required to run healing. |
| **drift_healing**| `report_dir` | `"./faiss_bundle/healing_reports/"` | Directory path for healing reports. |

---

## CLI Reference

### Core Flags
- `--config FILE`: Path to YAML configuration (default: `config/eap_config.yaml`).
- `--input FILE`: Path to students manifest CSV file.
- `--output DIR`: Directory path for compiled FAISS bundle (default: `./faiss_bundle/`).
- `--save-variants DIR`: Directory path to write variant images for QA.
- `--no-tier2`: Skips Tier-2 pose/geometric synthesis.
- `--resume`: Resumes processing from the last saved checkpoint.
- `--gpu`: Enables ONNX CUDA execution provider.
- `--seed N`: Overrides random seed.
- `--log-level LEVEL`: Overrides logging level (choices: `DEBUG`, `INFO`, `WARNING`, `ERROR`).

### Hub-and-Spoke Lifecycle Modes (`--mode`)
- `--mode full`: Runs complete batch enrollment (default).
- `--mode incremental`: Runs batch enrollment, skipping student IDs already present in the database.
- `--mode update_student`: Re-enrolls a single student with a new photo. Requires `--student-id`.
- `--mode move_student`: Moves a student record and updates target section pathing. Requires `--student-id` and `--move-to`.
- `--mode delete_student`: Deactivates or permanently removes student records. Requires `--student-id`.
- `--mode reactivate_student`: Reactivates a soft-deleted student. Requires `--student-id`.
- `--mode bulk_actions`: Processes multiple update, move, delete, or enroll instructions. Requires `--changes-csv`.

### Mode-Specific Options
- `--student-id ID`: Unique institutional student ID (required for update/move/delete/reactivate modes).
- `--move-to PATH`: Target section hierarchy path for move mode (e.g. `2026/CSE/B`).
- `--hard-delete`: Permanently deletes records and embeddings from DB during delete mode.
- `--keep-embeddings-active`: Keeps vectors active during soft delete.
- `--reactivate-embeddings`: Reactivates all associated vectors during reactivation.
- `--changes-csv FILE`: Input instruction CSV file for bulk actions.
- `--continue-on-error`: Continues processing remaining instructions on bulk error.
- `--session-version N`: Increments temporal appearance session version (default: 1).
- `--compile-edge`: Triggers edge bundle compilation from PostgreSQL DB after enrollment.
- `--edge-output DIR`: Target output folder for compiled edge bundles.

---

## Usage Examples

### Batch Enrollment
```bash
python enroll.py --input students.csv --output ./faiss_bundle/
```

### Incremental Enrollment (skip already-enrolled students)
```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --mode incremental
```

### Update a Student's Appearance Session
```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --mode update_student --student-id CS2026001 --session-version 2
```

### Save Augmented Variants for Visual QA
```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --save-variants ./variants_output/
```

### Tier-1 Only (Fast, no MediaPipe model required)
```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --no-tier2
```

### Resume After Crash
```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --resume
```

### Pre-Flight Photo Validation Check
```bash
python validate_photos.py --input students.csv --output-dir validation_output
```

### Compile Edge Bundle for Section
```bash
python edge/edge_compiler.py --target 2026/CSE/A --output ./bundles/room_101/
```

### Run Drift Healer (Dry Run)
```bash
python -m hub.drift_healer --target 2026/CSE/A --dry-run
```

---

## Input CSV Format

The expected columns for manifest input files are defined in `utils/io_helpers.py`.

| Column | Required | Description |
| :--- | :--- | :--- |
| `student_id` | **Yes** | Unique alphanumeric institutional identifier (e.g. `CS2026001`). |
| `photo_path` | **Yes** | Local file system path to the student's enrollment photo. |
| `year` | **Yes** | Cohort enrollment year (integer, e.g. `2026`). |
| `section` | **Yes** | Group section identifier (e.g. `A`, `B`). |
| `branch` | **Yes** (or `department`) | Academic department (e.g. `CSE`, `ECE`). |
| `department` | **Yes** (if `branch` missing) | Alias for department code. |
| `name` | No | Student's full name (defaults to empty string). |
| `roll_number` | No | Institutional registration number (defaults to empty string). |
| `dob` | No | Date of birth string (defaults to empty string). |

---

## Output Files

| File | Location | Description |
| :--- | :--- | :--- |
| `faiss_index.bin` | `<output>/` | FAISS index binary containing L2-normalized 512-dim vectors. |
| `student_map.json` | `<output>/` | Mapping index envelope detailing student metadata and vector indices. |
| `bundle_manifest.json`| `<output>/` | Build checksum manifest file containing version and hashes. |
| `enrollment_report.html`| `<output>/` | Visual HTML summary report detailing cohort yield and stats. |
| `audit_logs.jsonl` | `<logging.audit_log_path>`| Append-only log file with SHA-256 pseudonymized student IDs. |
| `validation_results.csv`| `<validation_output>/` | Full log details compiled during pre-flight checks. |
| `rejected_photos.csv` | `<validation_output>/` | Filtered list containing only rejected pre-flight photos. |
| `review_queue.csv` | `<validation_output>/` or `<output>/` | Output file for manual validation (suspicious liveness). |
| `photo_quality_report.html`| `<validation_output>/` | HTML representation of quality gate check reports. |
| `checkpoint.json` | `<output>/checkpoints/` | Metadata tracking last student processing states. |
| `checkpoint_index.bin`| `<output>/checkpoints/` | Mid-process FAISS index checkpoint. |
| `checkpoint_student_map.json`| `<output>/checkpoints/` | Mid-process partial student map checkpoint. |
| `variants_manifest.txt`| `<save-variants>/<student_folder>/` | Similarity mapping tracking generated variants. |
| `healing_reports/*.jsonl` | `<drift_healing.report_dir>`| JSONL files logging drift deactivation actions. |

---

## Models Required

All model files must be placed within the `models/` directory.

| Model | File Path | Purpose | Source |
| :--- | :--- | :--- | :--- |
| **SCRFD 2.5G** | `models/scrfd_2.5g_bnkps.onnx` | Core face detection and landmark extraction. | HF: `OwlMaster/AllFilesRope` |
| **MobileFaceNet** | `models/w600k_mbf.onnx` | Standard recognizer feature extractor. | HF: `deepghs/insightface` (buffalo_s) |
| **MiniFASNet V2** | `models/minifasnet_v2.onnx` | Anti-spoofing liveness classifier checks. | HF: `garciafido/minifasnet-v2-anti-spoofing-onnx` |
| **MediaPipe Mesh** | `models/face_landmarker.task` | MediaPipe FaceMesh landmark detection model. | Google MediaPipe Storage Bucket |
| **CodeFormer** | `models/codeformer.pth` | Enhancement restoration for flagged photos. | GitHub: `sczhou/CodeFormer` |
| **GhostFaceNetV2** | `models/ghostfacenet_v2_p22.onnx` | Alternate edge-optimized backbone (P2-2). | GitHub: `nicbarker/ghostfacenet` |
| **CVLFace ViT-B** | `models/cvlface_adaface_vit_base_kprpe_webface12m/` | Secondary validator model weights directory. | HF: `minchul/cvlface_adaface_vit_base_kprpe_webface12m` |

---

## Installation

### Environment Setup
Python 3.11+ is required. We recommend deploying inside a dedicated Conda virtual environment named `attendance`.

### Core Dependencies
Ensure all dependencies from `requirements.txt` are installed:
```bash
pip install -r requirements.txt
```

### Installation Groups
- **Core (Always Needed):** `opencv-python-headless`, `numpy`, `Pillow`, `PyYAML`, `tqdm`.
- **GPU Acceleration (Recommended):** `onnxruntime-gpu==1.19.0`, `faiss-cpu==1.7.4` (or `faiss-gpu==1.7.4`).
- **Face Quality Restoration (Optional):** `codeformer-pytorch==0.1.1`, `basicsr==1.4.2`, `facexlib==0.3.0`, and `torch==2.2.0`.
- **3DDFA_V2 Pose Synthesis (Research):** Requires manual installation from source:
  ```bash
  pip install -e git+https://github.com/cleardusk/3DDFA_V2.git
  ```

### Database Integration
Set the `DATABASE_URL` environment variable containing credentials:
```bash
export DATABASE_URL="postgresql+psycopg2://user:password@host:5432/dbname"
```
The central PostgreSQL database requires the `pgvector` extension to be enabled:
```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

### Pre-downloading Models
```bash
python download_models.py
```

---

## Docker

### Build the Image

**Production Image (GPU-Accelerated for Edge & Local Workstations):**
```bash
docker build -t eap-enrollment -f docker/Dockerfile.enrollment .
```

**CI/CD Validation Image (Lightweight CPU-Optimized for Automated Workflows):**
```bash
docker build -t eap-enrollment-ci -f docker/Dockerfile.enrollment.ci .
```

### Run the Container
Execute the container using the standard `enroll.py` script as entrypoint. Use `--gpus all` to enable CUDA execution:
```bash
docker run --rm -it --gpus all \
  -e DATABASE_URL="postgresql+psycopg2://user:password@host:5432/dbname" \
  -v "$(pwd)/data:/app/data" \
  -v "$(pwd)/faiss_bundle:/app/faiss_bundle" \
  eap-enrollment --input data/students.csv --output faiss_bundle/
```

---

## V&V Validation Results

*   **Test Campaign Run ID:** `20260719_005145`
*   **Total Executed Tests:** 24 scenarios / 179 unit/integration assertions.
*   **Success Rate:** $100\%$ ($178\text{ Passed}$, $1\text{ Skipped}$).
*   **Batch Throughput:** $6.87\text{ Students/second}$ (processing 17 Tier-1 variants + 15 Tier-2 variants per student).
*   **Peak Memory Footprint:** $1497\text{ MB RAM}$ (stress scenario testing).
*   **Audit Compliance:** Appendix logging conforms to DPDP Act 2023 pseudonymization checks.

---

## Known Limitations

- **3DDFA_V2 Integration:** The `Tier2ExtremePoseSynthesizer` implementation in `pipeline/tier2_3ddfa.py` exists but is disabled by default (`use_3ddfa: false` in config). Enabling it requires external compilation of the `3DDFA_V2` C++ extensions and model parameters.
- **Edge API Server:** `edge/api_server.py` is a simple backend stub exposing only `/api/v1/status` and `/health` endpoints. It does not handle automated runtime bundle updates.
- **RetinaFace Enrollment Detector:** The `detector.mode` config option `"retinaface_enrollment"` is a reserved placeholder hook. The system falls back to SCRFD detection.
- **CVLFace Dependency:** The CVLFace secondary validator relies on HuggingFace transformers. It is disabled by default (`cvlface.required: false`) to bypass local PyTorch import collisions.
- **FAISS Vector Deletion:** The IndexHNSWFlat vector index does not support real-time vector deletions. To remove a student vector, the index must be compiled again from the database.
- **MiniFASNet on GPU:** Running liveness checks on the GPU via `onnxruntime-gpu` requires the cuDNN library path to be explicitly appended to the Windows environment `PATH`.

---

## Project Structure

```
smartclass_enrollment_augmentation/
├── .dockerignore
├── .env
├── .env.example
├── .github/
│   └── workflows/
│       └── vv_campaign.yml
├── .gitignore
├── README.md
├── __init__.py
├── assets/
├── backup/
├── build_manifests.py
├── compile_edge.py
├── config/
│   ├── config_loader.py
│   └── eap_config.yaml
├── data/
├── deployment/
├── docker/
│   ├── .dockerignore
│   ├── Dockerfile.edge-bundle-server
│   ├── Dockerfile.enrollment
│   ├── Dockerfile.enrollment.ci
│   ├── Dockerfile.hub-db
│   ├── Dockerfile.model-cache
│   ├── Dockerfile.monitoring-dashboard
│   ├── README.md
│   ├── config/
│   └── init-db/
├── docs/
│   ├── comprehensive_audit_fixes_and_testing_report.md
│   ├── engineering_parameter_reference.md
│   └── old_code_audit_diff_report.md
├── download_models.py
├── edge/
│   ├── __init__.py
│   ├── api_server.py
│   ├── edge_compiler.py
│   ├── ghostfacenet_backbone.py
│   └── neural_adapter.py
├── edge_adapters/
├── enroll.py
├── faiss_bundle/
├── helm/
├── hub/
│   ├── __init__.py
│   ├── cvlface_validator.py
│   ├── database_manager.py
│   ├── drift_healer.py
│   ├── lru_subcenter_pool.py
│   └── models.py
├── input/
├── logs/
├── migrate_student_map.py
├── models/
├── monitoring/
├── photos/
├── pipeline/
│   ├── __init__.py
│   ├── background_compositor.py
│   ├── checkpoint_manager.py
│   ├── embedding_aggregator.py
│   ├── embedding_aggregator_v2_subcenter.py
│   ├── identity_validator.py
│   ├── orchestrator.py
│   ├── preprocessor.py
│   ├── restoration.py
│   ├── tier1_classical.py
│   ├── tier2_3ddfa.py
│   └── tier2_pose.py
├── pyrightconfig.json
├── pytest.ini
├── requirements.txt
├── run_vv_campaign.py
├── system_docs/
├── tests/
├── utils/
│   ├── __init__.py
│   ├── audit_logger.py
│   ├── io_helpers.py
│   └── quality_checks.py
└── validate_photos.py
```
