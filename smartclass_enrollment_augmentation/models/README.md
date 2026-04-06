# models/ - Why We Use Each Model

This folder contains all model assets used by the enrollment pipeline.

The goal is simple: convert one student photo into a robust identity profile
that still matches under classroom conditions (pose, lighting, distance,
occlusion, and seat position).

## Model Inventory

```
models/
|- scrfd_2.5g_bnkps.onnx      # face detection for preprocessing
|- w600k_mbf.onnx             # main embedding model for enrollment/validation
|- inswapper_128.onnx         # realistic seat placement (face swap stage)
|- face_landmarker.task       # 3D landmarks for Tier-2 pose synthesis
|- buffalo_m/                 # InsightFace pack used by inswapper pipeline
|  |- 1k3d68.onnx
|  |- 2d106det.onnx
|  |- det_2.5g.onnx
|  |- genderage.onnx
|  |- w600k_r50.onnx
`- README.md
```

## Why each model is used

### 1) `scrfd_2.5g_bnkps.onnx` (Face Detector)

- Used in: preprocessing stage before all tiers.
- Purpose: detect faces and landmarks, then align to a stable `112x112` crop.
- Why needed: every downstream step expects a clean, aligned face. Without
    consistent alignment, similarity scores become noisy and enrollment quality drops.

### 2) `w600k_mbf.onnx` (Main Recognizer / Embedding Model)

- Used in: identity validation and final embedding aggregation.
- Purpose: generate 512-D embeddings for source and variants.
- Why needed: this is the canonical identity space for enrollment. The system's
    cosine threshold is calibrated in this embedding space, so all accept/reject
    decisions depend on it.

### 3) `face_landmarker.task` (MediaPipe Face Landmarker)

- Used in: Tier-2 pose/geometry synthesis.
- Purpose: extract dense facial landmarks to perform realistic warps
    (yaw/pitch/roll, pose-like transformations).
- Why needed: classical pixel-only transforms cannot produce realistic viewpoint
    changes. Landmarks make synthetic pose variation more natural and useful.

### 4) `inswapper_128.onnx` (Face Swapper)

- Used in: seat-placement augmentation stage.
- Purpose: blend the student's face into real classroom reference images.
- Why needed: gives real background context (desks, lighting, angle, classroom
    layout) while preserving identity, improving robustness to real deployment scenes.

### 5) `buffalo_m/` model pack (Support models for swapping)

- Used in: `pipeline/face_swapper.py` through InsightFace `FaceAnalysis`.
- Purpose: provides detector/landmark/recognition models required by the
    swapper pipeline internals.
- Why needed: `inswapper_128` works correctly only with compatible face analysis
    models (notably `w600k_r50` in this pack). This avoids embedding mismatch issues.

## How this fits the three-tier pipeline

- Tier-1 (classical): no extra model beyond detector/recognizer.
- Tier-2 (pose): adds `face_landmarker.task` for geometry-aware synthesis.
- Tier-3 (generative, optional): API-driven generation path; does not require a
    local diffusion checkpoint in `models/` for the current implementation.

## Which models are mandatory

For default full run (Tier-1 + Tier-2):

- Required: `scrfd_2.5g_bnkps.onnx`, `w600k_mbf.onnx`, `face_landmarker.task`
- Strongly recommended: `inswapper_128.onnx` + `buffalo_m/` for classroom seat variants

If swapper assets are missing, pipeline continues but seat-placement variants are skipped.

## Download and setup

Run once from project root:

```bash
python download_models.py
```

This fetches:

- `inswapper_128.onnx`
- `buffalo_m.zip` (then extracts to `models/buffalo_m/`)
- `face_landmarker.task`

Core detector/recognizer (`scrfd_2.5g_bnkps.onnx`, `w600k_mbf.onnx`) are expected
at the same location and are referenced by `config/eap_config.yaml`.

## Practical note on model consistency

Enrollment quality depends heavily on consistency:

- same alignment method,
- same recognizer embedding model,
- same preprocessing normalization.

Changing any one of these without re-calibration can shift cosine scores and reduce
match reliability.
