# SmartClass Edge Pipeline & EAP: Comprehensive Bug Fixes & Refactoring Report

**Date:** July 6, 2026  
**Scope:** Core Edge Pipeline (`src/`), Enrollment Augmentation Pipeline (`smartclass_enrollment_augmentation/`), and overall Testing Infrastructure (`tests/`)

## Executive Summary
A comprehensive engineering effort was executed to audit, refactor, optimize, and secure the SmartClass attendance edge pipeline and its enrollment backend. This session addressed critical live bugs, security vulnerabilities in anti-spoofing systems, path resolution errors in test suites, logical bugs in clock validation, performance inefficiencies in model inference, memory limits on long-running edge nodes, and DPDP-erasure lookup stability. Complete unit testing was introduced, with 255 total tests passing cleanly.

---

## 1. Core Bug Fixes & Logic Corrections

### 🕰️ Dynamic System Clock Validation (`src/main_pipeline.py`)
- **Issue:** The edge system clock validation used a static hardcoded year range (2025–2028). Real edge nodes undergoing RTC battery drain reset the system clock to 1970 or 2000, which went uncaught, or valid nodes in 2029+ would have been blocked.
- **Resolution:** Modified `_is_clock_valid()` to resolve a dynamic year window based on the modification time of `__file__` (the deployed code timestamp) as a sliding reference: `(ref_year - 1) <= year <= (ref_year + 3)`.
- **Testing:** Added `test_is_clock_valid()` in `tests/test_pipeline_decision_logic.py`.

### 📂 EAP Test Path Resolution (`smartclass_enrollment_augmentation/tests/test_robustness_degradations.py`)
- **Issue:** The test suite for the enrollment augmentation pipeline crashed on file path resolution due to hardcoded references to `photos/sec-a` which failed in test runner environments.
- **Resolution:** Resolved relative path references cleanly to ensure cross-platform path resolution matches the execution root.

### 🛡️ Anti-Spoofing Liveness Security Hardening (`src/vision/liveness.py`)
- **Issue:** The temporal liveness checker calculated bounding box area variance (`np.var(areas)`) across trackframes but discarded the result. Only translation coordinates (center variance) were checked. A spoofer waving a flat printout or mobile screen generated translation variance, bypassing the liveness block.
- **Resolution:** Assigned and integrated `var_area` into the liveness checker. Genuine faces naturally scale and tilt organically in 3D depth, while flat photos/screens keep a rigid scale. A check was added: if center motion is detected but area variance falls below `max_rigid_variance` (default 0.5), it is blocked as a `"rigid_spoof"`.
- **Testing:** Added `tests/test_liveness.py` to test static, rigid, and live face motions.

### 📉 Kalman Tracker NaN/Negative Guard (`src/tracking/tracker.py`)
- **Issue:** When a face track drifted or coasted across skipped frames, velocity drift in the Kalman filter could cause predicted area `s` or aspect ratio `r` to become negative. This generated `NaN` values in bounding box math, silently freezing the tracking bounding box in place.
- **Resolution:** Added non-positive boundary checks for area and ratio in the Kalman `predict()` step. If drift is detected (`s <= 0` or `r <= 0`), the track is marked as `"lost"` and safely pruned.

### 🧹 Enhancement Double CLAHE Elimination (`src/vision/enhancement.py`)
- **Issue:** The face image enhancement chain in `enhance_face()` ran an extra CLAHE step after the Retinex block. Since the Retinex block already performed CLAHE, double application over-amplified noise and introduced texture artifacts that degraded recognition confidence.
- **Resolution:** Removed the duplicate CLAHE pass from the main `enhance_face()` chain.

---

## 2. Security & Robustness Upgrades

### 📂 DPDP Erasure Query Lookup Fallback (`src/vision/faiss_search.py`)
- **Issue:** If a student was erased (DPDP requests) and added to `_removed_student_ids`, a single-candidate FAISS lookup returned empty if that student was the top match. The search did not evaluate secondary candidates, creating false negatives.
- **Resolution:** Upgraded `_search_single_index` to perform a deeper search query up to `min(max(top_k * 5, 10), index.ntotal)` and return the closest candidate whose ID is *not* in the erased set.
- **Testing:** Added `test_dpdp_erasure_filtering` to `tests/test_faiss_reload.py`.

### 🧠 Bounded Evidence Pool (`src/decision/evidence.py`)
- **Issue:** The global identity evidence pool tracked student entries without an upper bound. In classrooms with high volumes of unknown/unregistered faces, this led to unbounded memory growth.
- **Resolution:** Added `MAX_POOL_SIZE = 500` and implemented an LRU eviction policy. When the pool size exceeds the cap, the student IDs with the oldest most-recent evidence timestamps are pruned first.
- **Testing:** Added `tests/test_evidence_engine.py` covering adaptive thresholds, size weightings, temporal aging, and eviction bounds.

---

## 3. Computational & Latency Optimizations

### ⚡ ONNX Runtime Startup Session Warm-up (`src/vision/detector.py` & `src/recognition/recognizer.py`)
- **Issue:** The first frame passing through the SCRFD detector and MobileFaceNet recognizer suffered a ~200–500ms latency penalty due to ORT memory allocation and graph compilation.
- **Resolution:** Integrated automatic dummy inference passes (using zero arrays matching the input tensor shapes) at class instantiation time to warm up the sessions.

### 🔢 Vectorized Keypoint Decoding (`src/vision/detector.py`)
- **Issue:** Stride feature map decoding looped 5 times in Python to calculate the coordinates of the 5 facial keypoints.
- **Resolution:** Vectorized the decoding math using NumPy broadcasting, eliminating the Python-loop overhead.

---

## 4. Comprehensive Testing & Verification

### 🧪 Added Unit Test Suites
Four new unit test files and modifications were introduced:
1. **`tests/test_liveness.py`**: Verifies static/rigid spoofs, genuine 3D facial movements, and insufficient track frame cases.
2. **`tests/test_evidence_engine.py`**: Verifies evidence ingestion, quality size weightings, temporal frame aging/cleanup, adaptive thresholds, and LRU eviction.
3. **`tests/test_enhancement.py`**: Verifies gray world white balance, unsharp masking, SSR/MSR/MSRCR algorithms, simplest color balance, and the full enhancement chain.
4. **`tests/test_faiss_reload.py`**: Verifies hot-reloading hot-swaps and added DPDP erasure filtering.

### 🏁 Full Test Suite Status
All **255 unit tests** pass successfully:
```
================ 255 passed, 2 skipped in 12.15s =================
```
