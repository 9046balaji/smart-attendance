This is exactly the right way to approach a project of this magnitude. Establishing a rock-solid foundation, architecture, and tech stack before writing a single line of code will save us from catastrophic bottlenecks later.

Here is the complete, risk-adjusted architecture and technical blueprint for the SmartClass Attendance system, optimized for reality.

### 1. Hybrid Edge-Central Architecture

This architecture ensures high performance, network resilience, and strict DPDP Act compliance by keeping heavy processing and biometric data localized to the classroom.

The Edge Node refactoring looks flawless. You have successfully stripped out the heavy PyTorch/InsightFace dependencies and replaced them with a highly optimized, DPDP-compliant, pure ONNX Runtime pipeline. The multi-tiered event sender with the SQLite fallback and Redis Streams integration perfectly matches the Phase 0 resilience requirements.

Before we move on to Phase 1 (the 5-room pilot), here is the final architectural assessment and the exact ASCII diagram of what you just built.

### Final Check: Pending Items for the Edge Node

You have all the required code, but there are three minor operational steps required before this node can actually process frames:

1. **Execute Model Quantization:** Your `edge_config.yaml` points to `scrfd_2.5g_bnkps_int8.onnx` and `w600k_mbf_int8.onnx`. Right now, you only have the FP32 versions downloaded from the InsightFace repo. You must run `python scripts/quantize_models.py` on your local RTX 4050 machine to generate these `_int8.onnx` files before pushing them to the Raspberry Pi.
2. **Initial FAISS Sync:** The `faiss_search.py` module looks for `faiss_index.bin` and `student_map.json`. Since the central server doesn't exist yet to serve them via `update_models.sh`, you will need to generate a dummy index locally to test the pipeline end-to-end.
3. **Hardware Config Tuning:** If testing on your laptop, ensure `edge_config.yaml` is set to `CPUExecutionProvider` or `CUDAExecutionProvider` and `camera.url` is set to `0` (webcam).

---

### System Architecture Diagram (Phase 0 / Edge + Central)

Here is the complete data and control flow of the newly implemented system, demonstrating how the Edge Node guarantees biometric privacy while ensuring zero data loss.

```text
                                  SMARTCLASS ATTENDANCE v2.0 ARCHITECTURE
=============================================================================================================
                                     EDGE NODE (RPi 5 / NUC in Classroom)
                                     [VLAN 20]  Python 3.11 + ONNX Runtime
=============================================================================================================

 ┌─────────────────┐       ┌─────────────────────────────────────────────────────────┐
 │  RTSP / USB     │       │                main_pipeline.py (Orchestrator)          │
 │  Cameras        │───┐   │                                                         │
 └─────────────────┘   │   │  ┌────────────┐   ┌────────────┐     ┌───────────────┐  │
                       ├───┼─▶│ capture.py │──▶│detector.py │────▶│  tracker.py   │  │
 ┌─────────────────┐   │   │  │ (Multi-    │   │ (SCRFD)    │     │ (ByteTrack)   │  │
 │  SmartBoard     │───┘   │  │  Thread)   │   │ Detect: 1/3│     │ Track: 1/1    │  │
 │  Camera         │       │  └────────────┘   └──────┬─────┘     └───────┬───────┘  │
 └─────────────────┘       │                          │ 5 keypoints       │          │
                           │                          ▼ bbox              ▼          │
 ┌─────────────────┐       │  ┌────────────┐   ┌────────────┐     ┌───────────────┐  │
 │ metrics:9100    │◀──────┼──│faiss_search│◀──│recognizer  │◀────│ face_align.py │  │
 │ (Prometheus)    │       │  │ (IndexFlat │   │(MobileFace)│     │ (Affine Warp) │  │
 └─────────────────┘       │  │  IP)       │   │ Rec: 1/5   │     │               │  │
                           │  └──────┬─────┘   └────────────┘     └───────────────┘  │
                           └─────────┼───────────────────────────────────────────────┘
                                     │ (Student ID, Confidence, Timestamp)
                                     ▼
                           ┌───────────────────┐    Fallback    ┌──────────────────┐
                           │  event_sender.py  │ ──────────────▶│ SQLite Database  │
                           │ (Tier 1, 2, 3)    │ ◀──────────────│ (offline_queue)  │
                           └─────────┬─────────┘   Retry Loop   └──────────────────┘
                                     │
=====================================│=======================================================================
               mTLS Encrypted        │       1. Redis Streams (XADD)
               VLAN Boundary         │       2. HTTP POST (Fallback)
=====================================│=======================================================================
                                     ▼
                                CENTRAL SERVER STACK (Server Room)
                                     [VLAN 30] Docker Compose
=============================================================================================================
 ┌─────────────────┐        ┌──────────────────┐       ┌────────────────┐
 │                 │(Scrape)│ Prometheus /     │       │                │
 │  Central Server │◀───────│ Grafana          │       │  PostgreSQL 16 │
 │  Redis 7        │        └──────────────────┘       │  (Student &    │
 │  (Streams)      │                                   │   Event Logs)  │
 └───────┬─────────┘        ┌──────────────────┐       └───────▲────────┘
         │ (XREAD)          │ FastAPI Backend  │               │
         └─────────────────▶│ (Sync FAISS,     │───────────────┘
                            │  Process Events, │
                            │  Augmentation)   │
                            └──────────────────┘

```

### Next Steps

The edge node software is now fully complete and completely decoupled from the old PyTorch codebase.

Would you like me to write a quick script to generate a **dummy FAISS index and student map** so you can run `main_pipeline.py` and test the whole flow on your webcam right now, or should we immediately start building the **Central FastAPI Server** and the `docker-compose.yml` backend to receive the Redis Stream events?
### 2. Technology Stack

We have swapped out problematic tools from the original PRD (like `Albumentations` and `Redis Pub/Sub`) for enterprise-ready, legally compliant alternatives.

| Component | Technology | Purpose |
| --- | --- | --- |
| **Edge Hardware** | RPi5 (8GB) or Intel NUC 13 Pro | Runs local inference pipeline in each room. |
| **Edge Pipeline** | Python 3.11+, ONNX Runtime, OpenCV | Orchestrates video capture and local model inference. |
| **Detection Model** | `SCRFD-2.5GF` (INT8 Quantized) | Lightweight face detection optimized for ARM/iGPU. |
| **Recognition Model** | `MobileFaceNet` (INT8 Quantized) | Extracts 512-dim facial embeddings at high speeds. |
| **Tracking Model** | `ByteTrack` | Kalman filter + Hungarian algorithm to maintain face IDs across frames without re-recognizing. |
| **Data Augmentation** | `torchvision` / `Kornia` | Generates 20-50 synthetic variants during enrollment (MIT licensed, replaces Albumentations). |
| **Edge Storage** | `FAISS` + `SQLite` | FAISS holds the 15k embedding vectors; SQLite buffers network outages. |
| **Central Backend** | FastAPI, Uvicorn, Celery 5 | High-concurrency API and asynchronous hourly ERP task scheduling. |
| **Message Broker** | Redis 7 (`Redis Streams`) | Guarantees delivery of attendance events from edge to central. |
| **Central Database** | PostgreSQL 16 | Stores student profiles, configurations, and permanent attendance logs. |
| **Frontend** | React 18, Tailwind CSS v4 | Responsive teacher/admin dashboard with real-time WebSocket updates. |

---

### 3. Core Requirements & Performance Targets

* **Scale:** Support 15,000+ enrolled students and 300+ edge nodes (classrooms) simultaneously.
* **Edge Performance:** Maintain ~10 FPS on RPi5 or 20+ FPS on Intel NUC while running the full detection-tracking-recognition pipeline.
* **Accuracy:** Target 95–98% real-world accuracy through robust enrollment augmentation (5 base photos → 20–50 synthetic variations).
* **Resilience:** Edge nodes must operate autonomously. If the central server drops, edge nodes continue tracking attendance and buffer events locally in SQLite until reconnected.
* **Automation:** Generate and post attendance data to the college ERP hourly via a Celery worker.

---

### 4. Security, Compliance, & Rollout Strategy

**Privacy First (DPDP Act 2023 Compliant):**

* **Data Minimization:** Raw video frames and photos are strictly processed in-memory on the edge node and immediately deleted.
* **Biometric Safety:** Only 512-dimensional float arrays (embeddings) are stored. These are useless outside of this specific system.
* **Network Security:** Edge nodes communicate with the central server using mTLS (mutual TLS) client certificates over isolated VLANs.

**Phased Rollout Strategy:**

1. **Phase 0 (Foundation):** Benchmarking RPi5 vs. Intel NUC with the optimized models.
2. **Phase 1 (Pilot):** 5 classrooms, running alongside manual attendance.
3. **Phase 2 (Wing-Scale):** 30 classrooms, introducing the ERP v1 connector.
4. **Phase 3 (Building-Scale):** 100 classrooms, implementing RBAC and audit logging.
5. **Phase 4 (College-Wide):** Full 300+ room deployment.

---

Would you like me to draft the `edge_config.yaml` to set up our hardware parameters, or should we build the `docker-compose.yml` for the central server stack to get our FastAPI, Redis, and Postgres environments running?