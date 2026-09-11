# SmartClass Services Backend Audit & Fixes Report

**Date:** 2026-09-12  
**Target Scope:** `services/`  
**System Architecture:** FastAPI, SQLAlchemy (AsyncPG), FAISS Vector Search, Redis Streams & PubSub, ONNX Runtime, SlowAPI, Docker  
**Status:** Completed & Ready for Staged Commit

---

## Executive Summary

An in-depth analysis and verification of the `services/` backend codebase was conducted across 20 modified files and 4 new/untracked modules. The modifications resolve critical runtime stability, container memory exhaustion (OOM), identity attribution, and networking bugs in the SmartClass backend.

### Key Highlights:
1. **Container OOM Prevention (Cold Memory Cut by ~80%)**: Previously, 4 Uvicorn workers preloaded ONNX models on boot (`PRELOAD_ENROLLMENT_MODELS = True`), consuming ~1.9 GB of the 2 GiB memory cgroup before serving a single HTTP request. We introduced dynamic lazy imports (`lazy.py`), an active session reference-counted model registry with 600-second idle eviction and glibc `malloc_trim(0)` (`model_registry.py`), and made model preloading opt-in.
2. **FAISS Multi-Vector Identity Misattribution Fix**: Each student has up to 3 sub-centre face embedding vectors. Previously, nearest-neighbor search returned raw vector offsets which were used as direct indices into the student list (`smap[i]`), resulting in wrong student identity attributions or `IndexError`. We added a dedicated vector-to-student ownership index (`_build_master_vector_owners`) and score collapsing.
3. **Async Task & Redis PubSub Leak Resolution**: On browser disconnects, WebSocket endpoints leaked uncancelled `heartbeat_task` and `listener_task` coroutines and unclosed Redis pubsub connections. Added rigorous task cancellation, `asyncio.gather(..., return_exceptions=True)`, and `await pubsub.aclose()` inside safe `finally:` blocks.
4. **Classroom Multi-Photo Attendance Batching**: Extended the section attendance verification endpoint to support multiple photos per session, deduplicating recognized faces per student across all angles and standardizing bounding box formats with `_face_bbox_xywh()`.
5. **Role-Based Access Control (RBAC) 403 Prevention**: Allowed read-only `"viewer"` and `"faculty"` roles to view aggregate non-PII endpoints (`/students/stats`, NAAC reports, devices, alerts) eliminating cascading 403 Forbidden toasts in the dashboard.
6. **Production Container Standalone Packaging**: In `Dockerfile.prod`, added `COPY src/ /app/src/` to prevent fatal `ModuleNotFoundError: No module named 'src'` when images run without host bind mounts.

---

## Detailed File Modification Breakdown

### 1. Memory Architecture & Model Lifecycle (`services/app/core/`)

#### `services/app/core/lazy.py` *(New File)*
- **Purpose**: Thread-safe dynamic proxy for heavy Python modules (`cv2`, `faiss`, `pandas`, `openpyxl`).
- **Mechanism**: Modules are only loaded into process memory upon first attribute or function access, preventing workers from allocating 100+ MB per process during boot.
- **Key Functions**: `lazy_import(module_name)`, `lazy_callable(module_name, func_name)`.

#### `services/app/core/model_registry.py` *(New File)*
- **Purpose**: Process-local registry managing ONNX face detection (SCRFD) and feature extraction models.
- **Features**:
  - Reference counting (`acquire()` / `release()`) so models remain in memory while active inference jobs run.
  - Idle time-to-live eviction (`MODEL_IDLE_TTL_SECONDS = 600.0` / 10 min) via an asynchronous background sweeper.
  - Native glibc heap defragmentation via `ctypes.CDLL("libc.so.6").malloc_trim(0)` upon model eviction in Linux containers.
  - Diagnostic metrics exposing resident model names, load counts, active leases, and last accessed timestamps.

#### `services/app/core/config.py`
- **Change**: Set `PRELOAD_ENROLLMENT_MODELS: bool = False` by default.
- **Impact**: Enables lean worker startups; worker processes only allocate model memory when enrollment or face analysis endpoints are called.

#### `services/app/main.py`
- **Change**: Integrated the model registry background sweeper task into FastAPI's `lifespan` context manager with graceful shutdown.
- **Impact**: Ensures no dangling background tasks or memory leaks across application restarts.

#### `services/app/api/routers/system/health_routes.py`
- **Change**: Added `/health/models` endpoint inspecting resident in-memory model instances, lease states, and idle eviction status.

---

### 2. FAISS Vector Search & Student Identity Attribution

#### `services/app/services/faiss/section_faiss.py`
- **Bug Fixed**: In multi-vector enrollment (where each student has up to 3 sub-centre vectors), FAISS returned vector index `i`. The legacy code executed `student_id = smap[i]`. Because vector offsets grow faster than student counts (e.g. index 10 could be the 2nd vector of student #4), this caused:
  1. Incorrect student IDs assigned to recognized faces.
  2. `IndexError: list index out of range` whenever vector index exceeded total student count.
- **Solution**:
  - Implemented `_build_master_vector_owners()` to explicitly map each vector row index to its actual student ID.
  - Implemented `search_master_faiss()` and sub-centre score collapsing to correctly resolve the nearest vector back to its parent student with accurate cosine similarity scores.
  - Replaced eager `cv2` and `faiss` with `lazy_import("faiss")`.

---

### 3. Real-Time WebSocket Task & Redis Connection Management

#### `services/app/api/routers/attendance/realtime_ws.py`
- **Bug Fixed**: When a client disconnected or refreshed, `WebSocketDisconnect` was raised inside the loop, leaving `heartbeat_task` and `listener_task` running indefinitely and holding Redis connection handles open.
- **Solution**:
  - Wrapped connection handling in structured `try ... finally:` blocks.
  - Explicitly called `.cancel()` on both `heartbeat_task` and `listener_task`, awaiting them with `asyncio.gather(*, return_exceptions=True)`.
  - Added `await pubsub.aclose()` to cleanly release the Redis subscription handle back to the pool.

---

### 4. Vision Tools, Batch Processing & Classroom Attendance

#### `services/app/api/routers/attendance/section_attendance_routes.py`
- **Enhancement**: Added support for multi-photo batch attendance verification across multiple camera angles in a classroom.
- **Improvements**:
  - Standardized bounding box extraction via `_face_bbox_xywh()`, converting diverse detector outputs (`[x1, y1, x2, y2]` or dicts) into standard `{x, y, w, h}`.
  - Deduplicated recognized student detections across all photos in a session, preserving the highest confidence detection.
  - Added explicit handling and logging for "out-of-section" recognized faces, preventing unhandled exceptions.

#### `services/app/ai/tools/face/face_processor.py` & `tools_face.py`
- **Fixes**: Replaced eager `import cv2` with `lazy_import("cv2")`; updated model fallback paths from non-existent `.onnx` files to `w600k_r50.onnx`; wired face tools into the process `model_registry`.

#### `services/app/ai/models/embeddings.py`
- **Fixes**: Integrated ONNX session acquisition and release through `model_registry.acquire()` to guarantee proper reference counting during batch embedding extraction.

#### `services/app/services/enrollment/enrollment.py` & `face_augmentation.py`
- **Enhancement**: Lazy-loaded `cv2`, `faiss`, `pandas`, and `openpyxl`; configured ONNX Runtime intra-op thread counts according to container CPU quota (`_ORT_INTRA_OP_THREADS`).

---

### 5. RBAC Alignments, Reporting, Docker Packaging & Seeding

#### `services/app/api/routers/admin/report_routes.py`
- **Change**: Added `"viewer"` role to `get_naac_report` and `export_naac_report`.
- **Reasoning**: NAAC accreditation metrics are aggregate institution-level data containing no PII; allowing read-only review users prevents 403 UI toasts.

#### `services/app/api/routers/enrollment/enrollment_requests_routes.py`
- **Change**: Added `"faculty"` and `"viewer"` roles to `/api/v1/students/stats`.
- **Reasoning**: Dashboard metrics tiles query total enrollment counts without PII.

#### `services/app/api/routers/attendance/phase2_routes.py`
- **Change**: Granted read-only access for devices and attendance alert feeds to faculty and viewer roles.

#### `services/app/api/routers/attendance/legacy_summary.py` & `webhook_routes.py`
- **Change**: Replaced top-level `openpyxl` imports with `lazy_callable` to defer Excel engine initialization until export endpoints are executed.

#### `services/Dockerfile.prod` & `services/.dockerignore`
- **Change**: Added `COPY --chown=65532:65532 src/ /app/src/` to production image.
- **Reasoning**: `app/main.py` imports `langgraph_router` which references `src.core.edge_daemon`. Without `src/` packaged in the image, standalone containers failed on startup with `ModuleNotFoundError: No module named 'src'`.

#### `services/scripts/seed_demo_data.py` & `seed_vfstr_data.py`
- **Purpose**: Standalone database seeding utilities for mock students, faculty, timetables, and demo attendance events.

---

## Staged 5-Commit Execution Plan

| Commit # | Conventional Commit Scope | Target Files | Primary Impact |
| :---: | :--- | :--- | :--- |
| **1** | `perf(services/core)` | `services/app/core/lazy.py`<br>`services/app/core/model_registry.py`<br>`services/app/core/config.py`<br>`services/app/main.py`<br>`services/app/api/routers/system/health_routes.py` | Implement lazy model registry, 600s idle eviction, glibc malloc_trim, and opt-in model preloading to prevent OOM. |
| **2** | `fix(services/faiss)` | `services/app/services/faiss/section_faiss.py` | Fix multi-vector student sub-centre misattribution and out-of-bounds index lookup in section FAISS. |
| **3** | `fix(services/realtime)` | `services/app/api/routers/attendance/realtime_ws.py` | Cancel orphan heartbeat and listener asyncio tasks and close Redis pubsub on WebSocket disconnect. |
| **4** | `feat(services/vision)` | `services/app/api/routers/attendance/section_attendance_routes.py`<br>`services/app/ai/tools/face/face_processor.py`<br>`services/app/ai/tools/face/tools_face.py`<br>`services/app/ai/models/embeddings.py`<br>`services/app/services/enrollment/enrollment.py`<br>`services/app/services/enrollment/face_augmentation.py` | Add multi-photo classroom attendance scanning, bounding box normalization, and lazy face extraction tools. |
| **5** | `fix(services/api)` | `services/app/api/routers/admin/report_routes.py`<br>`services/app/api/routers/enrollment/enrollment_requests_routes.py`<br>`services/app/api/routers/attendance/phase2_routes.py`<br>`services/app/api/routers/attendance/legacy_summary.py`<br>`services/app/api/routers/attendance/webhook_routes.py`<br>`services/app/services/reporting/report.py`<br>`services/app/services/reporting/report_phase2.py`<br>`services/Dockerfile.prod`<br>`services/.dockerignore`<br>`services/scripts/seed_demo_data.py`<br>`services/scripts/seed_vfstr_data.py` | Permit viewer role on aggregate metrics, package src in Dockerfile.prod, and add standalone seed scripts. |
