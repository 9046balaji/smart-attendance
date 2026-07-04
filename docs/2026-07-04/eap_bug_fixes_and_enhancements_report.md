# SmartClass EAP Pipeline: Refactoring & Enhancements Report

**Date:** July 4, 2026
**Scope:** `smartclass_enrollment_augmentation`

## Executive Summary
A comprehensive audit and refactoring of the Enrollment Augmentation Pipeline (EAP) was conducted to resolve critical runtime bugs, correct core mathematical logic flaws, and integrate orphaned modules. The fixes enforce strict biometric validation, prevent thread-pool contention, and ensure geometrically sound template generation.

All work was structured and implemented across four distinct phases.

---

## Phase 1: P0 Critical Live Bug Fixes
*Resolved three verified live bugs actively degrading the pipeline.*

1. **Security Gate Enforcement (`config/eap_config.yaml`)**
   - **Issue:** The CVLFace dual-model safety gate was silently disabled in production (`cvlface.required: false`). Marginal facial detections bypassed the secondary identity check.
   - **Resolution:** Re-enabled the gate (`cvlface.required: true`). The system now correctly fails closed if the secondary transformer model is unavailable.

2. **Multi-core Thread Isolation (`enroll.py`)**
   - **Issue:** Concurrent processing caused OpenCV and ONNX Runtime to compete for the same physical CPU cores on edge devices, causing severe latency spikes.
   - **Resolution:** Added process-level environment variables (`OMP_NUM_THREADS`, `MKL_NUM_THREADS`, etc.) and `cv2.setNumThreads(1)` before any heavy library imports to strictly isolate thread pools.

3. **Validation Threshold Documentation Drift**
   - **Issue:** Docstrings and comments falsely reported the deployed threshold as `0.35` (Identity Validator) and `0.25` (CVLFace).
   - **Resolution:** Corrected documentation in `pipeline/identity_validator.py` and `hub/cvlface_validator.py` to reflect the actual calibrated, deployed FAR=$10^{-5}$ values (`0.48` and `0.40`).

---

## Phase 2: Core Mathematics Fixes
*Resolved two structural geometry bugs that silently degraded facial template quality.*

1. **Centroid Norm Guard (`edge/edge_compiler.py`)**
   - **Issue:** Standard arithmetic mean of high-variance session embeddings caused the centroid vector to collapse inwards (length < 1.0), distorting hyperspherical distance metrics.
   - **Resolution:** Added a pre-normalization guard that warns when angular spread is too high. Introduced a robust companion function `_compute_geodesic_session_centroid()` using SVD principal components as a geometrically sound drop-in upgrade.

2. **True Spherical K-Means (`pipeline/embedding_aggregator_v2_subcenter.py`)**
   - **Issue:** The pipeline claimed to use spherical clustering but actually used Euclidean K-Means, distorting subcenter boundaries for wide-yaw pose variance.
   - **Resolution:** Replaced the scikit-learn Euclidean K-Means with a pure NumPy **Spherical K-Means** implementation that maximizes cosine similarity and normalizes centroids natively at every step.

---

## Phase 3: Orphaned Module Logic Corrections
*Fixed logic errors in advanced modules so they can be safely wired into production.*

1. **Determinantal Point Process (DPP) Coverage (`hub/lru_subcenter_pool.py`)**
   - **Issue:** The K-Means inertia check was logically inverted. It rejected novel appearance updates (which inherently increase inertia) and only allowed near-duplicates into the pool.
   - **Resolution:** Replaced the inertia check with a DPP volumetric diversity evaluator. The system now computes the determinant of the Gram matrix (`det(L)`) and successfully accepts new embeddings only when they geometrically expand the covered appearance volume.

2. **Channel-Gated Neural Adapter (`edge/neural_adapter.py`)**
   - **Issue:** A single scalar `alpha` weight failed to selectively suppress per-dimension drift (e.g., lighting changes vs. structural changes).
   - **Resolution:** Upgraded the adapter to use a 512-dimensional `channel_gate` vector, allowing independent scaling for every embedding dimension. Added a **Manifold Anchor Loss** to regularize the training step and prevent catastrophic forgetting of the backbone representation.

---

## Phase 4: Enhancement Quick Wins
*Implemented high-value optimizations from the backlog.*

1. **Self-Quotient Image (SQI) Normalization (`pipeline/tier2_pose.py`)**
   - **Issue:** Synthetic lighting masks only applied 2D gradients, leaving the base ambient illumination intact.
   - **Resolution:** Introduced SQI lighting variants (`sqi_mild`, `sqi_medium`, `sqi_strong`) using Gaussian blurring to actively divide out and neutralize ambient classroom lighting/glare before embedding extraction.

2. **Bulk Action Deadlock Guard (`enroll.py`)**
   - **Issue:** Future parallel ingestion workers could face circular-wait deadlocks when acquiring database locks for concurrent students.
   - **Resolution:** Added an $O(N \log N)$ pre-sort on `student_id` for both `enroll_rows` and `update_rows` to enforce a globally consistent lock-acquisition order.

---

