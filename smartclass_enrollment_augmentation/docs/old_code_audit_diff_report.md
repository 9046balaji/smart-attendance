# SmartClass EAP Audit: Legacy (Old) vs. Enhanced (New) Code Reference Report

**Date:** July 19, 2026  
**Scope:** Enrollment Augmentation Pipeline (`smartclass_enrollment_augmentation/`) Legacy Comparison  
**Objective:** Document the specific code elements replaced during the EAP security, quality, and concurrency audit for future engineering maintenance.

---

## Executive Summary

To address architectural shortcomings, logical bugs, and security risks identified in the EAP, a complete comparison has been compiled detailing the legacy implementation ("Old Things") against the modern, audited production implementation ("New Things"). This comparison highlights code blocks in `pipeline/`, `hub/`, `utils/`, and `config/` modules.

---

## Detailed Code Component Comparisons

### 1. Anti-Spoofing Input Normalization (`pipeline/preprocessor.py`)

*   **The Old Way:**
    Raw cropped faces (integers $[0, 255]$) were passed directly to the MiniFASNet ONNX runtime:
    ```python
    crop = crop.astype(np.float32)
    # Passed directly to the ONNX session input tensor
    ```
*   **The New Way (BUG-01 Fix):**
    Casts to `float32` and divides by `255.0` to map pixels to the $[0, 1]$ floating-point range expected by the network:
    ```python
    crop = crop.astype(np.float32) / 255.0
    ```
*   **Impact:** Under the old code, raw pixel magnitudes saturated the liveness model, making it return "Real" for printouts and screen replays. The new normalization restores correct anti-spoof checks.

---

### 2. Degenerate Crop Safety Check (`pipeline/preprocessor.py`)

*   **The Old Way:**
    The aligned crop was accepted immediately after coordinate transformation:
    ```python
    aligned_face = norm_crop(img, landmark)
    return FacePreprocessorResult(aligned_face=aligned_face, ...)
    ```
*   **The New Way (BUG-07 Fix):**
    A mean pixel intensity check verifies that the output has valid, non-degenerate contents:
    ```python
    aligned_face = norm_crop(img, landmark)
    face_mean = float(aligned_face.mean())
    if face_mean < 5.0 or face_mean > 250.0:
        raise ValueError("Alignment produced a degenerate 112x112 crop (too dark/bright).")
    ```
*   **Impact:** Prevents extreme poses or faulty landmarks from entering downstream augmentation as solid-black or solid-white matrices, which previously contaminated the aggregated student centroids.

---

### 3. Circular Embedding Quality Weighting (`pipeline/embedding_aggregator.py`)

*   **The Old Way (Centroid Mode):**
    Weights were computed relative to the centroid of the cluster:
    ```python
    centroid = np.mean(emb_matrix, axis=0)
    centroid /= np.linalg.norm(centroid)
    weights = (emb_matrix @ centroid).clip(min=0)
    ```
*   **The New Way (BUG-03 Fix / `source_sim` Mode):**
    Weights are anchored to the first index (`emb_matrix[0]`), representing the raw, authentic aligned face:
    ```python
    source_emb = emb_matrix[0]
    weights = (emb_matrix @ source_emb).clip(min=0)
    ```
*   **Impact:** Under the old code, if a student provided a poor quality source photo, its poor-quality variants would form a tight cluster around the bad centroid. The similarity check would reward these variants, compounding the quality degradation. Anchoring to the original raw face prevents this quality-drift feedback loop.

---

### 4. Classical Augmentations & Threading Concurrency (`pipeline/tier1_classical.py`)

*   **The Old Way:**
    Augmentations were run sequentially in a Python `for` loop, generating 11 static variants. Motion blur was applied only in a horizontal direction:
    ```python
    # Sequential loops over 10 functions
    # Static horizontal kernel for motion blur
    kernel = np.zeros((blur_kernel_size, blur_kernel_size))
    kernel[int((blur_kernel_size-1)/2), :] = 1.0
    ```
*   **The New Way (BUG-08, Optimization & Concurrency):**
    -   Added 6 new edge-case variants: `random_erasing` (occlusions), `color_jitter` (hue adjustments), `cutout` (feature drop), `downscale_upscale` (back-row simulation), `codec_cascade` (lossy transmission), and `histogram_stretch` (exposure corrections), expanding variants to 17.
    -   Motion blur randomly picks between `0°`, `45°`, `90°`, and `135°` using a seeded random state.
    -   Execution runs in parallel using `ThreadPoolExecutor(max_workers=4)`. Because OpenCV/NumPy release the GIL, this provides true multi-core speedup.

---

### 5. Compositor Ellipse vs. Adaptive Blending (`pipeline/background_compositor.py`)

*   **The Old Way (BUG-05b):**
    A static ellipse mask was used to crop the student's face before compositing onto classroom chairs:
    ```python
    # Hardcoded axes parameters
    cv2.ellipse(mask, center, (42, 52), 0, 0, 360, (255, 255, 255), -1)
    ```
*   **The New Way:**
    Calculates a 2D Gaussian falloff mask whose dimensions scale dynamically with the seat zone's calibrated `face_radius`:
    ```python
    face_radius = zone.face_radius
    sigma_x = face_radius * 0.55
    sigma_y = face_radius * 0.65
    # Evaluates standard Gaussian kernel falloff across grid coordinates
    ```
*   **Impact:** Solves the clipping of features, ears, glasses, or hair for students with larger faces or frontal seating allocations.

---

### 6. Path Traversal & Compliance Controls (`utils/io_helpers.py` & `hub/database_manager.py`)

*   **The Old Way (SEC-01 & SEC-03):**
    -   Paths parsed from CSV manifest inputs were accepted directly, making path traversal possible:
        ```python
        photo_path = row.get("photo_path")
        # Direct file read
        ```
    -   Database connection strings were printed directly to diagnostic logs:
        ```python
        logger.info("Hub database ready: %s", url[:40])
        ```
*   **The New Way:**
    -   Resolves canonical absolute paths using `os.path.realpath()` and verifies that paths lie within the EAP workspace or CSV manifests directory.
    -   Extracts only the safe `host/dbname` portion using `urllib.parse.urlparse()` before logging the database readiness status.

---

### 7. Recovery Checkpointing & Wiring (`config/eap_config.yaml` & `pipeline/orchestrator.py`)

*   **The Old Way:**
    -   Checkpoints occurred only once every 500 records, never firing during standard section ingestions (~70 students).
    -   Initialization of the CodeFormer/RestoreFormer++ face restorer was followed by duplicate code blocks that reset `self.restorer = None` outside the conditional check, disabling restoration.
    -   The `Tier2_3DDFASynthesizer` (3D Morphable Model head pose generator) was imported but never instantiated or invoked in processing.
*   **The New Way:**
    -   Configured checkpoint frequency to 10.
    -   Cleaned restorer duplicate resets, enabling image restoration to execute on flagged sources.
    -   Instantiates `Tier2_3DDFASynthesizer` when `use_3ddfa: true` is configured, automatically substituting 2D warps for hard-yaw ($>=28^\circ$) poses.
