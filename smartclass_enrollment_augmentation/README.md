# SmartClass Enrollment Augmentation (EAP)

Enrollment Augmentation Pipeline (EAP) builds a production-ready face enrollment bundle for classroom attendance.

The pipeline takes one source image per student, generates identity-preserving variants, validates them, computes robust embeddings, and exports a FAISS bundle for fast recognition.

## What Changed (Tier Behavior)

The full run now behaves as follows:

- Tier 1: always runs in full mode.
- Tier 2: always runs in full mode (unless you explicitly disable it).
- Tier 3: disabled by default, runs only when you explicitly request it.

This keeps regular enrollment fast and stable while allowing on-demand generative expansion.

## Pipeline Architecture

```mermaid
flowchart TD
    A[students.csv] --> B[Load Student Rows]
    B --> C[Read Source Photo]
    C --> D[Preprocess Face<br/>detect + align 112x112]
    D --> E[Source Embedding]

    D --> F[Tier 1 Classical Augmentations]
    D --> G[Tier 2 Pose and Geometry Augmentations]

    D -. optional .-> H[Tier 3 Generative Augmentations<br/>requires --tier3 + NVIDIA API key]

    D --> I[Background Compositor Variants]
    F --> K[Candidate Variant Pool]
    G --> K
    H --> K
    I --> K

    E --> L[Identity Validator]
    K --> L

    L --> M[Accepted Variants]
    L --> N[Rejected Variants]

    M --> O[Embedding Aggregator<br/>quality weighted mean]
    O --> P[FAISS Index + student_map.json]
    P --> Q[Bundle Manifest + HTML Report + Audit Log]
```

## High-Level Components

- `enroll.py`: CLI entry point and config override handling.
- `pipeline/orchestrator.py`: end-to-end pipeline coordinator.
- `pipeline/preprocessor.py`: face detect, crop, align, quality checks.
- `pipeline/tier1_classical.py`: photometric and geometric classical augmentations.
- `pipeline/tier2_pose.py`: pose and occlusion synthesis.
- `pipeline/tier3_generative.py`: optional FLUX-based generative variants.
- `pipeline/background_compositor.py`: inserts aligned faces into classroom backgrounds.
- `pipeline/identity_validator.py`: cosine similarity filtering to preserve identity.
- `pipeline/embedding_aggregator.py`: robust enrollment embedding and FAISS build.
- `pipeline/checkpoint_manager.py`: resume-safe batching.
- `utils/report_generator.py`: HTML enrollment report.
- `utils/audit_logger.py`: JSONL audit trail.

## Folder Layout (Key Paths)

- `config/eap_config.yaml`: pipeline toggles and tier parameters.
- `assets/classroom_refs/`: classroom background references.
- `assets/glasses_library/`: overlays used by Tier 2.
- `models/`: ONNX and MediaPipe model files.
- `tests/`: unit and integration tests.

## Requirements

- Python 3.11+
- CPU path:
  - `onnxruntime`
  - `faiss-cpu`
- Optional GPU path:
  - `onnxruntime-gpu` and compatible CUDA
- Optional Tier 3:
  - NVIDIA API key (`NVIDIA_API_KEY`)

Install dependencies:

```bash
pip install -r requirements.txt
```

## Model Setup

Download required models:

```bash
python download_models.py
python verify_model_paths.py
```

Expected core files after setup:

- `models/scrfd_2.5g_bnkps.onnx`
- `models/w600k_mbf.onnx`
- `models/face_landmarker.task`

Optional secondary validator cache:

- `models/cvlface/` (downloaded on first CVLFace use)

## Colab GPU Quick Setup

For Google Colab runtimes, run:

```bash
python colab_gpu_setup.py
```

To automatically update `pipeline.use_gpu` in config based on runtime detection:

```bash
python colab_gpu_setup.py --write-config
```

If ONNX CUDA provider is missing in Colab, switch runtime deps:

```bash
pip uninstall -y onnxruntime
pip install onnxruntime-gpu==1.17.1
```

One-command Colab enrollment wrapper:

```bash
python run_colab.py --input students.csv
```

Speed-first mode (disables Tier-2 and Tier-3 unless explicitly enabled):

```bash
python run_colab.py --input students.csv --fast
```

## Input CSV Format

Create a CSV like this:

```csv
student_id,name,roll_number,photo_path
S001,Anjali,R001,photos/anjali.jpg
S002,Ravi,R002,photos/ravi.jpg
```

Required columns:

- `student_id`
- `name`
- `roll_number`
- `photo_path`

## Usage

### 1. Full Enrollment (Recommended Default)

Runs Tier 1 + Tier 2 automatically. Tier 3 stays off.

```bash
python enroll.py --input students.csv --output ./faiss_bundle/
```

### 2. Full Enrollment + Optional Tier 3

Use this only when needed.

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --tier3
```

### 3. Tier 1 Only (Fast Smoke Test)

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --no-tier2 --no-tier3
```

### 4. Resume Interrupted Batch

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --resume
```

### 5. Save Variant Images for Visual QA

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --save-variants ./variants_output/
```

### 6. Incremental New-Student Enrollment (Hub DB)

Enroll only students not already present in Hub:

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --mode incremental
```

### 7. Move / Delete / Reactivate a Student (No Full Rebuild)

Move student to another section path:

```bash
python enroll.py --mode move_student --student-id CS2026001 --move-to 2026/CSE/CSE/B
```

Soft delete (deactivate student and embeddings):

```bash
python enroll.py --mode delete_student --student-id CS2026001
```

Hard delete (permanent):

```bash
python enroll.py --mode delete_student --student-id CS2026001 --hard-delete
```

Reactivate student (optionally embeddings too):

```bash
python enroll.py --mode reactivate_student --student-id CS2026001 --reactivate-embeddings
```

### 8. Compile Multiple Targets in One Run

Single command multi-target edge compilation:

```bash
python enroll.py --input students.csv --output ./faiss_bundle/ --compile-edge --target 2026/CSE/CSE/A,2026/CSE/CSE/B --edge-output ./bundles/
```

Direct edge compiler multi-target mode:

```bash
python edge/edge_compiler.py --targets 2026/CSE/CSE/A,2026/CSE/CSE/B --output ./bundles/
```

Control vector aggregation during compile (recommended for large deployments):

```bash
# Default (scale-friendly): one centroid per session per student
python edge/edge_compiler.py --target ALL --aggregation session-centroid --output ./bundles/university/

# Backward-compatible mode: include every active embedding row
python edge/edge_compiler.py --target ALL --aggregation all --output ./bundles/university_full/
```

### 9. Batch Add / Move / Delete / Reactivate / Update in One Run

Run many operations from a single changes CSV:

```bash
python enroll.py --mode bulk_actions --changes-csv ./changes.csv --output ./faiss_bundle/ --compile-edge --edge-output ./bundles/
```

If you want to continue processing even when some rows fail:

```bash
python enroll.py --mode bulk_actions --changes-csv ./changes.csv --output ./faiss_bundle/ --compile-edge --continue-on-error
```

`changes.csv` format (operation values: `enroll`, `update`, `move`, `delete`, `reactivate`):

```csv
operation,student_id,name,roll_number,branch,department,year,section,dob,photo_path,target_path,hard_delete,keep_embeddings_active,reactivate_embeddings,session_version
enroll,CS2026001,Arun Kumar,CS2026001,CSE,CSE,2026,A,2007-06-01,photos/2026/CS2026001.jpg,,,,,
update,CS2026002,Anu Priya,CS2026002,CSE,CSE,2026,A,2007-08-12,photos/updates/CS2026002_new.jpg,,,,,2
move,CS2026003,,,,,,,,,2026/CSE/CSE/B,,,,
delete,CS2026004,,,,,,,,,,false,false,,
reactivate,CS2026004,,,,,,,,,,,,true,
```

Notes:

- `enroll` and `update` rows require: `student_id`, `branch` (or `department`), `year`, `section`, `photo_path`.
- `move` rows require: `student_id`, `target_path` (`YEAR/DEPT/BRANCH/SECTION`).
- `delete` rows require: `student_id`; optional `hard_delete=true`.
- `reactivate` rows require: `student_id`; optional `reactivate_embeddings=true`.
- Relative `photo_path` values are resolved relative to `changes.csv` location.
- When `--compile-edge` is set without `--target`, only impacted targets are compiled once at the end.

### 10. Portable Manifest Builder (No Hardcoded Paths)

Generate a students CSV manifest from section spreadsheets and photo folders:

```bash
python build_manifests.py \
  --year 3 \
  --branch AIML \
  --department CSE \
  --pair "photos/3AIML A Sec.xlsx::photos/sec-a::A" \
  --pair "photos/3AIML B Sec.xlsx::photos/sec-b::B" \
  --output photos/all_students.csv
```

Use `--relative-photo-paths` if you need portable paths in the generated CSV.

Optional flags:

- `--config <path>`: use a custom YAML config.
- `--gpu`: request GPU ONNX execution.
- `--seed <int>`: reproducibility override.
- `--log-level DEBUG|INFO|WARNING|ERROR`

## Tier Control Summary

Current CLI behavior:

- Default run: Tier 3 is disabled.
- `--tier3`: force-enable Tier 3 for this run.
- `--no-tier3`: force-disable Tier 3 for this run.

Config behavior:

- `config/eap_config.yaml` has `pipeline.enable_tier3: false` by default.

Precedence:

- CLI flags override config values for the current process.

## Outputs

Main output directory (`--output`, default from env/config):

- `faiss.index`: vector index.
- `student_map.json`: metadata map for student lookup.
- `bundle_manifest.json`: bundle metadata.
- `enrollment_report.html`: run summary and per-student stats.
- `audit_log.jsonl`: audit trail events.

If `--save-variants` is used, each student gets:

- `accepted/`: identity-approved variants.
- `rejected/`: filtered variants.
- `variants_manifest.txt`: similarity scores.

## Configuration Notes

Main config file: `config/eap_config.yaml`

Important keys:

- `pipeline.enable_tier2`
- `pipeline.enable_tier3`
- `pipeline.identity_check_threshold`
- `pipeline.min_valid_variants`
- `pipeline.use_gpu`
- `tier3.*` (only relevant when Tier 3 is enabled)

## Security Notes

- Do not commit real API keys into `.env`.
- Prefer environment variables for secrets:
  - `NVIDIA_API_KEY`
- Rotate keys immediately if exposed.

## Troubleshooting

- `No face detected`: use clearer front-facing source photos with better lighting.
- Very low accepted variants:
  - lower `identity_check_threshold` slightly and re-test,
  - verify source image quality,
  - enable `--save-variants` to inspect failures.
- Tier 3 does not run:
  - ensure `--tier3` is present,
  - verify `NVIDIA_API_KEY` is set,
  - check logs for API/network errors.
- Slow runtime:
  - run without Tier 3,
  - reduce Tier 2/Tier 3 variant counts,
  - disable optional heavy modules if not required.

## Development and Tests

Run tests:

```bash
pytest tests -q
```

Generate synthetic smoke-test data:

```bash
python make_test_data.py --count 5
```

Then run pipeline against synthetic CSV (detection may fail for synthetic faces, expected):

```bash
python enroll.py --input students_test.csv --output ./faiss_bundle_test/ --no-tier3
```

## Quick Start

```bash
pip install -r requirements.txt
python download_models.py
python enroll.py --input students_real_attached.csv --output ./faiss_bundle/
```

When you need extra generative diversity:

```bash
python enroll.py --input students_real_attached.csv --output ./faiss_bundle/ --tier3
```
