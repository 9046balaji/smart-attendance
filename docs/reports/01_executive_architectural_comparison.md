# Architectural Report 01: Executive Architectural Comparison

This report evaluates the current edge-heavy architecture of the SmartClass system against two proposed cloud-native target architectures: **Target V0** (specified in the base design files) and **Target V1** (specified in the `(1)` suffix design files).

---

## 1. Executive Summary

The SmartClass architecture is transitioning from an edge-constrained deployment to a cloud-native, high-availability platform. To assist in selecting the optimal path, this report analyzes three architectural states:

1. **Current Architecture (Edge-Heavy):** A distributed system relying on local edge devices for real-time video capture, face detection (SCRFD), tracking (ByteTrack), alignment, quality checks, embedding extraction (MobileFaceNet), and vector similarity search (local FAISS index files). It uses a three-tier delivery pipeline to send events to a central FastAPI hub running a Redis stream consumer and relational database.
2. **Target V0 (Cloud-Native / Specialized Engine / Synthetic):** Migrates inference completely to a cloud GPU pool running Triton Inference Server. Uses synthetic face augmentation (3D warp and Spherical-Harmonics relighting) for single-photo enrollment. It employs motion-only tracking (ByteTrack) with state in Redis, and stores face templates in a dedicated distributed vector database (Qdrant/Milvus) with dynamic batching.
3. **Target V1 (Cloud-Native / Unified DB / Video-Enrolled / ReID-Tracked):** Optimizes the cloud migration by capturing guided 3–5s enrollment videos instead of static photos, extracting real-pose/lighting frames to eliminate synthetic augmentation. It replaces motion-only tracking with appearance-aware tracking (BoT-SORT-ReID), and unifies vector and relational storage by using **PostgreSQL + pgvector** partitioned by classroom section, eliminating the operational overhead of a separate vector database.

### Core Recommendation
We strongly recommend adopting **Target V1**. 
* **Operational Simplicity:** Unifying vectors and relational data in **PostgreSQL + pgvector** eliminates an entire database cluster (Qdrant/Milvus), simplifies backups, and guarantees transaction consistency.
* **Algorithmic Accuracy:** Replacing synthetic face warps with real frames from a **Guided Video Capture** captures genuine biometric variance (natural micro-motion, real lighting, true muscle structure) instead of mathematical approximations.
* **Tracking Stability:** Upgrading to **BoT-SORT-ReID** prevents track fragmentation and identity switches when students occlude each other in classrooms.

---

## 2. High-Level Architectural Flow Diagrams

### Current Edge-Heavy Flow
```mermaid
graph TD
    subgraph Edge Device
        Cam[RTSP Stream] --> Cap[Capture Thread]
        Cap --> Det[SCRFD ONNX]
        Det --> Track[ByteTrack In-Process]
        Track --> Align[5-Point Align]
        Align --> Qual[Quality Scorer]
        Qual --> Rec[MobileFaceNet ONNX]
        Rec --> Search[Local Encrypted FAISS]
        Search --> Fuse[Identity Evidence Engine]
        Fuse --> Send[Event Sender SQLite/POST]
    end
    Send -->|Redis Stream / mTLS HTTP| Hub[FastAPI Backend]
    Hub --> DB[(PostgreSQL Relational)]
```

### Target V1 Cloud-Unified Flow
```mermaid
graph TD
    subgraph Campus
        Cam[RTSP Cameras] --> Relay[Thin VPN Relay]
    end
    subgraph Cloud Private Subnet
        Relay -->|RTSP/SRT over WireGuard| Ingest[Media Gateway MediaMTX]
        Ingest -->|raw_frames topic| Kafka[Apache Kafka]
        Kafka --> DetWorker[Detection & Tracking GPU Pool]
        
        subgraph Triton Inference Server
            DetWorker -->|Batch Detections| TritonDet[SCRFD/RetinaFace]
            DetWorker -->|Appearance Embeddings| TritonReID[BoT-SORT-ReID]
        end
        
        DetWorker -->|Redis Track State| Redis[(Redis Cluster)]
        DetWorker -->|tracked_faces topic| Kafka
        
        Kafka --> QualWorker[Liveness & Quality GPU Pool]
        QualWorker -->|verified_faces topic| Kafka
        
        Kafka --> RecWorker[Ensemble Recognition GPU Pool]
        RecWorker -->|Batch Embeddings| TritonRec[AdaFace + ArcFace + MobileFaceNet + LVFace]
        RecWorker -->|embeddings topic| Kafka
        
        Kafka --> Search[Vector Search PG]
        Search -->|Section Query| PG[(PostgreSQL + pgvector)]
        Search -->|candidate_matches topic| Kafka
        
        Kafka --> Fusion[Stateful Evidence Fusion]
        Fusion -->|RocksDB Stateful| Rocks[(Local RocksDB + S3)]
        Fusion -->|attendance_events topic| Kafka
        
        Kafka --> Dedup[Idempotent Ingestion Worker]
        Dedup -->|INSERT ON CONFLICT| PG
    end
```

---

## 3. Comprehensive Comparison Matrix

| Architectural Dimension | Current Edge-Heavy System | Target Architecture V0 | Target Architecture V1 (Recommended) |
| :--- | :--- | :--- | :--- |
| **Inference Location** | Distributed local edge nodes. | Cloud GPU Pools (autoscaled K8s). | Cloud GPU Pools (autoscaled K8s). |
| **Edge Hardware Footprint** | Heavy (Jetson/X86 with GPU/NPU). | Light (thin VPN relay, no local inference). | Light (thin VPN relay, no local inference). |
| **Frame Ingestion** | Local capture threads per camera. | Media Gateway terminating RTSP/SRT feeds. | Media Gateway terminating RTSP/SRT feeds. |
| **Inter-Service Communication** | In-process python queues. | Kafka topics partitioned by `camera_id`. | Kafka topics partitioned by `camera_id`. |
| **Face Detection Model** | SCRFD (ONNX Runtime Local CPU/GPU). | SCRFD/RetinaFace on Triton. | Upgraded SCRFD/RetinaFace on Triton. |
| **Multi-Object Tracking** | ByteTrack (in-process, memory-only). | ByteTrack (Redis-backed state). | BoT-SORT-ReID (Redis-backed, appearance-aware). |
| **Runtime Liveness/PAD** | Motion variance (bounding box size/center). | MiniFASNet (depth/texture based). | MiniFASNet (depth/texture based). |
| **Recognition Ensemble** | MobileFaceNet ONNX (local fallback to 3-model). | Triton-served AdaFace + ArcFace + MobileFaceNet. | Triton-served AdaFace + ArcFace + MobileFaceNet + ViT LVFace. |
| **Vector DB / Indexing** | Encrypted FAISS `.bin` files synced to edge. | Qdrant/Milvus/pgvector cluster (external). | PostgreSQL + pgvector (partitioned/section). |
| **Enrollment Input** | Static photo (single or multiple). | Static photo (single or multiple). | Guided video capture (3-5s head turn). |
| **Data Augmentation** | Synthetic 2D (rotation, noise, blur). | Synthetic 3D (pose-warp + SH relighting). | Real-frame selection (diverse pose/illumination). |
| **Transaction Integrity** | High risk (file sync, split-db). | Medium risk (dual write to PG + Vector DB). | ACID guaranteed (Unified Postgres Database). |
| **Operational Overhead** | High (managing edge nodes, syncing files). | High (managing K8s + Kafka + RDS + Vector DB). | Medium (managing K8s + Kafka + RDS + pgvector). |

---

## 4. Key Architectural Trade-Offs

### 1. Unified Database (pgvector) vs. Dedicated Vector Database (Qdrant/Milvus)
At a scale of 15,000 students, the vector count is exceptionally small (approximately 180,000 vectors). Running a dedicated vector database introduces substantial overhead:
* **Coordination Complexity:** Requires hand-rolling synchronization code between Postgres (relational metadata) and Milvus/Qdrant. Under network splits or crashes, data can easily drift.
* **Security Surface:** Two databases to encrypt, control access to, audit log, and monitor.
* ** pgvector Capability:** Modern pgvector (0.7+) handles millions of vectors with sub-millisecond query latency using HNSW or IVFFlat indexes, while natively supporting relational joins (e.g. scoping search to a section) in a single SQL query. 
* *Verdict:* **Target V1 (pgvector)** is the clear architectural winner.

### 2. Guided Video Capture vs. Synthetic Augmentation
Synthesizing face variations is mathematically beautiful but fragile in practice:
* **Warping Artifacts:** Homography-based warping struggles with skin self-occlusion, stretching ears and noses unnaturally, which degrades high-fidelity models.
* **Relighting Approximations:** Spherical-Harmonics relighting requires complex estimations of face normals.
* **Biometric Accuracy:** Guided video capture takes 3–5 seconds and provides 8–15 frames of *actual, biological* pose, muscle tone, and lighting variance.
* *Verdict:* **Target V1 (Guided Video)** provides higher biometric fidelity and removes thousands of lines of complex augmentation code.

### 3. BoT-SORT-ReID vs. ByteTrack
In classroom monitoring, students do not move in linear trajectories; they sit, bend over, turn their heads, and get occluded by classmates.
* **ByteTrack:** Relies entirely on motion overlap (IoU). It is highly prone to losing track identities during occlusions longer than 1-2 seconds.
* **BoT-SORT-ReID:** Integrates a lightweight appearance descriptor. It matches track histories across occlusions using physical appearance, which dramatically stabilizes the Identity Evidence Fusion input.
* *Verdict:* **Target V1 (BoT-SORT-ReID)** is necessary for the classroom domain.

---

## 5. Migration Complexity from Current Edge System

Moving from the current system to Target V1 involves a phased transition:
1. **Infrastructure Provisioning:** Set up K8s cluster and Apache Kafka. 
2. **Database Schema Update:** Port FAISS data from master index files into Postgres using the `pgvector` extension.
3. **Model Migration:** Load SCRFD, BoT-SORT-ReID descriptors, and the ensemble (AdaFace/ArcFace/MobileFaceNet/LVFace) into Triton Inference Server.
4. **Edge Agent Deployment:** Replace the edge pipeline with a dumb forwarding relay (MediaMTX or equivalent) and turn off local ONNX execution.
5. **Enrollment UI Update:** Modify the enrollment interface to capture short MP4 videos instead of JPEG uploads.

Detailed deep dives into these topics are available in the supplementary reports:
* [Report 02: Face Recognition & Enrollment Pipeline Analysis](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/docs/reports/02_recognition_and_enrollment_deep_dive.md)
* [Report 03: Tracking & Vector Search Engine Analysis](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/docs/reports/03_tracking_and_vector_search_analysis.md)
* [Report 04: Infrastructure, Operations, & Reliability Analysis](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/docs/reports/04_infrastructure_operations_reliability.md)
