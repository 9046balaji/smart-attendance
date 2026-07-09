# SmartClass AI Agents: Reference & Model Architecture Guide

This document serves as the canonical reference for the SmartClass AI Agent architecture, model integration, custom tool definitions, safety parameters, concurrency model, and diagnostic capabilities.

---

## 📐 1. System Architecture

The AI agent layer is built on the `smolagents` framework, integrated directly into our PostgreSQL/SQLAlchemy backend and FastAPI REST API routes.

```
                  ┌───────────────────────┐
                  │      FastAPI Router   │
                  └───────────┬───────────┘
                              │
                    Async Job Queue (DB)
                              │
                    ThreadPoolExecutor Worker
                              │
                              ▼
                ┌───────────────────────────┐
                │   smolagents Agent Loop   │
                └─────────────┬─────────────┘
                              │
            ┌─────────────────┼─────────────────┐
            ▼                 ▼                 ▼
     Enrollment Tools     FAISS Tools       Ops Tools
```

- **Persistence Layer:** All long-running agent execution tasks are backed by the `agent_jobs` database table. If a container restarts or the process dies, state transitions are safe and jobs can be audited.
- **Event Loop Safety:** Threads dispatched to `ThreadPoolExecutor` initialize and terminate their own local `asyncio` loops to prevent thread collisions or resource leaks under high concurrency.
- **Access Control (RBAC):** Every tool invocation is governed by RBAC rules matching user roles (`superadmin`, `admin`, `faculty`).

---

## 🛠️ 2. Custom Tool Definitions

We expose 35+ custom tools across four specialized agents:

### 1. Student Enrollment Operations Agent
- **Bulk Enrollment (`batch_enroll_students`):** Automates the processing of student photos and embeddings in bulk from a CSV.
- **Face Processing (`detect_enrollment_face`, `align_face`, `extract_embedding`):** Validates and extracts 512-D normalized face vectors using SCRFD and MobileFaceNet models.
- **FIQA Analysis (`assess_photo_quality`):** Computes resolution, Laplacian variance (blur), average brightness, pose estimation, and occlusion (eyes/mouth coverage).

### 2. FAISS Index Lifecycle Agent
- **Backend Sync (`sync_to_backend`, `sync_from_backend`):** Streams encrypted index bundles to and from the central API.
- **DPDP Right-to-Erasure (`erase_student`):** Complies with data protection laws by soft-deleting student vectors and compacting index files.
- **Section Index Builder (`build_section_index`):** Sub-scopes the master index to section-level vectors, speeding up match lookups on edge nodes.

### 3. System Diagnostics & Infrastructure Agent
- **Diagnostics (`diagnose_health`, `diagnose_gpu`):** Queries hardware stats, GPU health (nvidia-smi), database connection pools, and container states.
- **Prometheus Tool (`query_prometheus`):** Queries live infrastructure metrics.

---

## 🔒 3. Concurrency, Locking & Safety Protocols

### Multi-Process FAISS File Locking
To prevent index corruption from concurrent writes, the FAISS backend uses `filelock.FileLock` (falling back to a thread-safe mutex if unavailable). All write operations (saving `.bin` index files and `.json` student maps) are performed **atomically** using `.new` temp file creation followed by atomic filesystem replacement (`os.replace`).

### Path Traversal Guard
Every file operation (e.g. reading student CSVs) verifies the path lies within the designated data folder (`DATA_DIR`) using path resolution:
```python
is_sub = str(requested_path).resolve().startswith(str(allowed_root).resolve())
```

### Rate Limiting & Concurrency Guard
FastAPI routers limit users to a maximum of **3 concurrent active agent tasks** at any given time to protect resources (e.g. CPU, GPU, LLM tokens) from abuse.

---

## 📡 4. Task Cancellation & SSE Streaming

- **Task Cancellation (`POST /api/v1/agent/task/{task_id}/cancel`):** Enables admins to abort running or queued jobs instantly, updating status in the DB.
- **Server-Sent Events (`GET /api/v1/agent/task/{task_id}/stream`):** Leverages EventSource connections to stream status, errors, and task outputs to the frontend in real-time, eliminating the need for periodic HTTP polling.
