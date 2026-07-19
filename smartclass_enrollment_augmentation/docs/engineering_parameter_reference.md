# SmartClass Enrollment Augmentation Pipeline (EAP): Engineering Parameter Reference & Tuning Guide

**Date:** July 19, 2026  
**Document Version:** 1.0.0  
**Target Module:** `smartclass_enrollment_augmentation/config/eap_config.yaml`  
**Audience:** Core System Developers, AI/Biometric Engineers, and Operations Teams  

---

## 1. Introduction & Configuration Philosophy

The SmartClass Enrollment Augmentation Pipeline (EAP) is designed to solve the single-photo enrollment problem. A student provides one high-quality, frontal image, and the EAP generates a synthetic cohort of **17 classical variants** (Tier 1) and up to **18 geometric/pose/occlusion/classroom variants** (Tier 2/Compositor) to simulate real-world classroom conditions (lighting shifts, yaw/pitch rotation, motion blur, and distance).

All behaviors of the pipeline—from liveness checks and image enhancement to clustering and vector indexing—are governed by configuration parameters. This document details each setting, its default values, mathematical significance, and tuning guidelines for deployment.

---

## 2. Core Pipeline Parameters (`pipeline`)

These settings govern the execution flow, liveness thresholding, batch size, and crash recovery.

| Parameter | Type | Default Value | Description & Engineering Guidelines |
| :--- | :--- | :--- | :--- |
| `enable_tier2` | Boolean | `true` | Enables or disables Tier-2 geometric, pose, and occlusion synthesis. Disable only for quick, raw-only profiling during staging. |
| `min_valid_variants` | Integer | `10` | The safety gate minimum. If a student's total accepted variants (those passing the identity preservation threshold) drop below this number, the run triggers a warning. |
| `identity_check_threshold` | Float | `0.48` | **Cosine Similarity Floor.** Calibrated at a False Acceptance Rate (FAR) of $10^{-5}$. Any augmented variant whose cosine similarity to the original face falls below `0.48` is discarded. Prevents degenerate augmentations from corrupting the vector database. |
| `random_seed` | Integer | `42` | Seed for global NumPy and Python random state. Ensures that stochastic augmentations (motion blur angle, random erasing, color jitter) are 100% reproducible across runs. |
| `checkpoint_every` | Integer | `10` | Recovery checkpoint frequency. Saves current database mappings and FAISS indexes to disk every $N$ students. Set to `10` (optimized from `500`) to guarantee progress recovery on typical classroom cohorts (~70 students). |
| `use_gpu` | Boolean | `true` | Flag to execute ONNX runtime sessions (SCRFD detector, MobileFaceNet recognizer) using CUDA. If set to `true` and CUDA is unavailable, the pipeline falls back to CPU. |
| `batch_chunk_size` | Integer | `4` | Number of students processed per GPU chunk. Higher values increase inference speed but consume more VRAM. Recommended: `4` for 6GB/8GB GPUs. |

---

## 3. Core Biometric Models & Backends (`models`, `detector`, `embedding`)

Determines which neural models are loaded for detection, verification, and extraction.

```
                  ┌──────────────────────┐
                  │   Raw Student Photo  │
                  └──────────┬───────────┘
                             │
            [detector.mode]  ▼
            ┌────────────────────────────────┐
            │ SCRFD 2.5G Keypoint Detection  │
            └──────────────┬─────────────────┘
                           │
         [embedding.backend] ▼
            ┌────────────────────────────────┐
            │ MobileFaceNet / GhostFaceNetV2 │
            └────────────────────────────────┘
```

| Parameter Group | Option | Default Value | Description & Tradeoffs |
| :--- | :--- | :--- | :--- |
| `models` | `detector` | `"models/scrfd_2.5g_bnkps.onnx"` | Path to the SCRFD face detector. Uses 5-point landmark alignment. |
| `models` | `recognizer` | `"models/w600k_mbf.onnx"` | Path to the default recognizer backbone weights. |
| `detector` | `mode` | `"scrfd"` | Set to `"scrfd"` (edge-safe, lightweight) or `"retinaface_enrollment"` (higher accuracy for multi-scale crowd images). |
| `embedding` | `backend` | `"mobilefacenet"` | Edge-safe recognizer backend. Alternate option is `"ghostfacenet_v2"` (requires placement of `models/ghostfacenet_v2_p22.onnx`), which improves identification accuracy on blurred faces by ~2% at the cost of higher latency. |

---

## 4. Tier-1 Classical Augmentations (`tier1`)

Governs the classical image processing parameters executed in parallel via a thread pool.

| Parameter | Type | Default | Purpose / Tuning Impact |
| :--- | :--- | :--- | :--- |
| `brightness_up_gamma` | Float | `1.4` | Power-law gamma transformation for overexposure simulation ($I_{out} = I_{in}^{1/\gamma}$). Higher values simulate bright direct lights. |
| `brightness_down_gamma` | Float | `0.7` | Power-law gamma for underexposure simulation. Simulates poor lighting corners of classrooms. |
| `rotate_left_deg` | Float | `-15.0` | In-plane rotation angle bounds. Simulates slight head tilt left. |
| `rotate_right_deg` | Float | `15.0` | In-plane rotation angle bounds. Simulates head tilt right. |
| `gaussian_noise_sigma` | Float | `10.0` | Standard deviation ($\sigma$) of zero-mean white Gaussian noise added to pixels. Simulates high ISO camera sensor noise. |
| `jpeg_compress_quality`| Integer | `60` | Compression quality metric ($[0, 100]$). Simulates blocky DCT artifacts from network transfers. |
| `clahe_clip_limit` | Float | `3.0` | Clip limit for Contrast Limited Adaptive Histogram Equalization. Prevents noise over-amplification in low contrast regions. |
| `clahe_grid_size` | List | `[8, 8]` | Grid tile layout for local histogram calculations. |
| `blur_kernel_size` | Integer | `3` | Kernel width for Gaussian blurring (must be odd). Simulates camera lens defocusing. |
| `blur_sigma` | Float | `1.0` | Standard deviation for Gaussian kernel. Controls blur intensity. |

---

## 5. Tier-2 Pose, Occlusion & Geometry Synthesis (`tier2`)

Controls 2D warp structures, distance scaling, and 3D Morphable Model settings.

```
       [yaw_soft_deg]             [yaw_hard_deg]          [pitch_deg / roll_deg]
    ┌──────────────────┐       ┌──────────────────┐       ┌──────────────────┐
    │   Soft Head Turn │       │   Hard Head Turn │       │   Pitch / Roll   │
    │   (±20° warp)    │       │   (±28° warp)    │       │   (±15° / ±10°)  │
    └──────────────────┘       └──────────────────┘       └──────────────────┘
```

| Parameter | Type | Default | Description & Guidelines |
| :--- | :--- | :--- | :--- |
| `yaw_soft_deg` | Float | `20.0` | Soft yaw angle for simulated left/right head turn via MediaPipe mesh warping. |
| `yaw_hard_deg` | Float | `28.0` | Hard yaw angle. Represents the boundary where self-occlusion begins. |
| `pitch_deg` | Float | `15.0` | Simulated tilt upward/downward. |
| `roll_deg` | Float | `10.0` | Out-of-plane rotation warp bounds. |
| `illum_bright` | Float | `1.35` | Maximum multiplier for simulated directional light sources. |
| `illum_dark` | Float | `0.55` | Minimum multiplier for lighting shadow degradation. |
| `occlusion_top_ratio` | Float | `0.20` | Fraction of face height blocked by artificial top barriers (e.g. hair, caps). |
| `occlusion_side_ratio`| Float | `0.30` | Fraction of face width blocked by side barriers (e.g. hands, clipboards). |
| `distance_far_scale` | Float | `0.5` | Bounding box downscaling factor. Simulates distant back-row seating. |
| `distance_close_scale`| Float | `1.3` | Bounding box upscaling factor. Simulates camera proximity. |
| `glasses_library` | String | `"assets/glasses_library/"`| Folder containing transparent pngs of eyewear variants to simulate glass glare. |
| `use_3ddfa` | Boolean | `false` | **3DDFA_V2 Toggle (BUG-10).** When set to `true`, the pipeline overrides 2D warp transformations for hard-yaw ($>=28^\circ$) variants. Instead, it re-renders the face in 3D using a Morphable Model ($3\text{DMM}$). Requires model parameters in `models/3ddfa`. |

---

## 6. Biometric Aggregation & Indexing (`aggregation`, `sub_center`, `hnsw`)

Controls how multiple features collapse into search indices, and sets performance margins.

```
       [weight_mode: source_sim]          [sub_center: enabled (k=3)]
       ┌────────────────────────┐         ┌────────────────────────┐
       │ Anchor weights to original       │ Frontal, Left Profile, │
       │ face embedding [0]     │         │ Right Profile sub-cents│
       └────────────────────────┘         └────────────────────────┘
```

| Parameter Group | Option | Default Value | Description & Mathematical Tuning |
| :--- | :--- | :--- | :--- |
| `aggregation` | `weight_mode` | `"source_sim"` | **Biometric Anchor Strategy (BUG-03).** Options: `"source_sim"` (strongly recommended) or `"external"`. Anchors the similarity weight directly to the authentic aligned photo to prevent low-quality drift loops. |
| `sub_center` | `enabled` | `true` | **P0-2 Multi-Center Invariance.** If `true`, runs K-Means on student variants to store $K$ distinct vectors instead of averaging them into a single centroid. Resolves pose-invariance failure. |
| `sub_center` | `k` | `3` | Number of clusters per student. Recommended: `3` (Sub-center 0: Frontal, Sub-center 1: Left Turn, Sub-center 2: Right Turn). |
| `sub_center` | `kmeans_algorithm` | `"spherical"` | Performs cosine clustering (geodesic distance on a unit hypersphere) rather than standard Euclidean clustering. Preserves direction vectors. |
| `hnsw` | `enabled` | `true` | **P0-3 Scalable Lookup.** Converts brute force cosine lookup into an Approximate Nearest Neighbor (ANN) HNSW graph index. Speeds up matching from $O(N)$ to $O(\log N)$. |
| `hnsw` | `M` | `32` | Max links per node. Higher numbers increase search recall accuracy but increase index footprint in RAM. Recommended: `16` to `64`. |
| `hnsw` | `efConstruction` | `200` | Depth evaluation window during graph assembly. Higher values increase index build time but improve the topological structure. |
| `hnsw` | `efSearch` | `64` | Depth evaluation window during real-time query. Higher values increase face identification accuracy, but add a 2–5ms latency penalty. |

---

## 7. Quality Restoration (`restoration`)

Defines parameters for correcting source photographs flagged as poor quality (`FLAG` status).

| Parameter | Type | Default Value | Purpose & Safety Bounds |
| :--- | :--- | :--- | :--- |
| `enabled` | Boolean | `true` | Set to `true` to run CodeFormer/RestoreFormer++ restoration on flagged source images. |
| `model_path` | String | `"models/codeformer.pth"` | Path to the restoration model weights. |
| `apply_on_status` | String | `"FLAG"` | Restricts restoration execution strictly to images matching this quality status. Rejects `PASS` images to preserve authentic textures, and rejects `REJECT` images which are too corrupted. |
| `max_similarity_drop`| Float | `0.03` | **Biometric Hallucination Safeguard.** Restoration models can alter key facial components (hallucinating features). If the restored face's embedding drops more than `0.03` similarity against the original, it is rolled back. |
| `fidelity_weight` | Float | `0.7` | CodeFormer fidelity factor ($[0.0, 1.0]$). $0.0$ yields maximum visual quality (hallucinated details), while $1.0$ preserves original pixel fidelity. Recommended production setting is `0.7`. |

---

## 8. Classroom Background Compositing (`compositor`)

Details background placement parameters that model actual seat geometry.

| Parameter | Type | Default Value | Description & Mechanics |
| :--- | :--- | :--- | :--- |
| `enabled` | Boolean | `true` | Blends aligned face variants onto actual classroom empty chairs to simulate background occlusion and scale changes. |
| `refs_dir` | String | `"assets/classroom_refs/"` | Directory containing high-resolution photos of empty classrooms. |
| `seat_config` | String | `"assets/seat_configs.json"` | JSON file containing $(X, Y)$ coordinate points and calibrated `face_radius` parameters mapping every physical seat in each classroom. |
| `max_variants` | Integer | `12` | Total seat-blend variants created per student. Recommended: `12` (provides balance between performance speed and seat positioning coverage). |
