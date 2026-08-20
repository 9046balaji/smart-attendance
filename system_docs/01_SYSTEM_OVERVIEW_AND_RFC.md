# RFC-EAP-2026-V2: SmartClass AI Biometric Enrollment & Augmentation Platform Specification

## 1. Metadata Matrix & Governance

| Attribute | System Value |
| :--- | :--- |
| **Document Identifier** | `RFC-EAP-2026-V2` |
| **System Codebase Target** | `smartclass_enrollment_augmentation` |
| **Document Version** | `2.4.0-RELEASE` |
| **Security Classification** | **RESTRICTED // PII-BIOMETRIC HIGH-RISK** |
| **System Ownership** | SmartClass Core AI Architecture & Edge Vision Systems Engineering |
| **Lead Authors** | Principal AI Systems Architect, Lead Biometric Engineer |
| **Regulatory Mandates** | Digital Personal Data Protection (DPDP) Act 2023 (India), GDPR Article 9 (Special Category Data) |
| **Target Infrastructure** | Heterogeneous Hybrid Edge/Cloud (PostgreSQL 16 + `pgvector`, ONNX Runtime GPU Engine, Edge FAISS) |

---

## 2. Problem Statement & Physical Constraints

Automating attendance marking in large educational institutions presents extreme real-world Computer Vision and Machine Learning challenges that render standard 1:1 facial recognition models ineffective. The **SmartClass Enrollment & Augmentation Platform (EAP)** is engineered to solve four core physical and biometric constraints encountered in modern classrooms:

```
                  PHYSICAL DEGRADATION MATRIX IN CLASSROOM ENVIRONMENTS
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ [High-Ceiling Optics]   ──> Camera at ≥15m distance ──> Face Resolution ≤ 24x24 pixels │
│ [Head Pose Drift]       ──> Student looking away    ──> Yaw/Pitch/Roll ±45° Off-Axis   │
│ [Illumination Gradient] ──> Window Sunlight Glare   ──> Severe Non-Uniform Shadows     │
│ [Partial Occlusion]     ──> Hair, Hands, Masks      ──> Missing Key Facial Features    │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

1. **Distance Attenuation & Scale Reduction**:
   - Classroom ceiling-mounted cameras operate at distances of $15\text{m}$ to $25\text{m}$ from the rear student desks.
   - Bounding boxes extracted from $4\text{K}$ wide-angle overhead optics frequently yield face chips of dimensions $\le 24 \times 24$ pixels.
   - Conventional recognition networks trained on canonical frontal passport photos fail catastrophically at this scale due to high-frequency information loss.

2. **Extreme Head Pose Angular Drift**:
   - Students naturally rotate their heads while taking notes, interacting with peers, or looking at blackboards.
   - Yaw, pitch, and roll angles frequently exceed $\pm 45^\circ$.
   - A single frontal reference vector captured during standard onboarding cannot align with off-axis profile representations.

3. **Environmental & Optical Degradation**:
   - Non-uniform lighting gradients caused by direct sunlight through windows on one side of a hall and shadow on the other.
   - Optical motion blur caused by rapid head movements during high-exposure camera frames.
   - Partial occlusions including eyeglasses, face masks, long hair, and hand-to-face contact.

4. **Biometric Drift Across Academic Terms**:
   - Aging, hairstyle changes, facial hair growth, and optical glass updates over a 4-year degree program reduce single-vector cosine similarity by up to $35\%$ over 12 months.

---

## 3. Service Level Objectives (SLOs) & Non-Functional Requirements (NFRs)

To guarantee real-time attendance processing across 100+ concurrent classroom edge nodes, EAP operates under strict mathematical Service Level Objectives:

| Metric Category | Targeted Metric | Threshold / SLA | Enforcement Mechanism |
| :--- | :--- | :--- | :--- |
| **Batch Throughput** | Enrollment Pipeline Processing Speed | $\ge 4.0\text{ students/second}$ | ONNX TensorRT GPU Dynamic Batch Execution (`batch_size=32`) |
| **Batch Latency** | Full Manifest Processing Time | $\le 90.0\text{ seconds}$ per 360-student batch | Multiprocess SIMD Image Transformation Workers (`Pool(8)`) |
| **Biometric Precision** | False Accept Rate (FAR) | $\le 0.001\%\ (1 : 100,000)$ | Quality-Weighted Cosine Thresholding ($\text{Sim} \ge 0.48$) |
| **Biometric Recall** | False Reject Rate (FRR) | $\le 0.5\%\ (1 : 200)$ | Spherical K-Means Sub-Center Multi-Vector Coverage ($k=3$) |
| **Gating Yield** | Synthetic Variant Acceptance | $\ge 98.0\%$ | AdaFace IR-52 Adaptive Margin Feature Verification |
| **Edge Footprint** | Compiled FAISS Index Memory | $< 50\text{MB}$ RAM per 5,000 Enrolled Identities | `IndexHNSWSQ` (Scalar Quantized SQ8 Vector Encoding) |
| **Edge Latency** | Edge Vector Search Delay | $\le 4.5\text{ms}$ per 100-face camera frame | Multi-threaded HNSW Graph Search ($efSearch = 64$) |

---

## 4. Microservices Inventory & Port Matrix

EAP is structured as a decoupled, containerized microservices ecosystem. The table below specifies the runtime topology, memory limits, and exposure matrix:

| Container / Microservice | Binary Executable / Entrypoint | Internal Port | Protocol | CPU / GPU Request | RAM Request / Limit | Description |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `eap-enrollment` | `smartclass_enrollment_augmentation/enroll.py` | N/A | Daemon | 4.0 vCPU / 1x CUDA GPU | 8GB / 16GB | Core batch processing daemon for detection, augmentation, vector extraction, and aggregation. |
| `eap-hub-db` | `postgres:16-alpine` + `pgvector` | `5432` | PostgreSQL Wire | 2.0 vCPU | 4GB / 8GB | Central relational store hosting vector embeddings (`vector(512)`), student manifests, and audit trails. |
| `eap-model-cache` | `services/app/ai/model_server.py` | `7000` | gRPC / Shared Memory | 1.0 vCPU / Shared GPU | 2GB / 4GB | Shared memory ONNX runtime distribution node for SCRFD, AdaFace, and MiniFASNet models. |
| `eap-edge-api` | `services/app/api/routers/system/frontend_integration.py` | `8000` | HTTP / REST | 1.0 vCPU | 1GB / 2GB | REST endpoints for edge nodes to download encrypted FAISS bundles and student ID maps. |
| `eap-monitoring` | `monitoring/prometheus` | `8001` | HTTP / Metric | 0.5 vCPU | 512MB / 1GB | Prometheus metrics collector monitoring pipeline latency, vector write throughput, and model inference metrics. |

---

## 5. System C4 Macro Architecture & Container Boundaries

```mermaid
graph TB
    subgraph External_Sources["External Ingestion Layer"]
        CSV["Student CSV Manifest"]
        RAW_ZIP["Raw Photo Zip Archive"]
        WEBCAM["Admin Onboarding Scanner"]
    end

    subgraph Security_Perimeter["Demilitarized Security Zone (DMZ)"]
        API_GATEWAY["Nginx Reverse Proxy / DMZ Gateway\n(TLS 1.3 | Mutual Auth)"]
    end

    subgraph EAP_Core_Engine["EAP Core Processing Engine (eap-enrollment)"]
        INGEST["Ingestion & Validation Engine\n(Manifest Ingest & Checksum Verification)"]
        
        subgraph Stage1_Preprocess["Stage 1: Preprocessing & Anti-Spoofing"]
            SCRFD["SCRFD 10G Detection\n(Dynamic ONNX Execution)"]
            ALIGN["5-Point Landmark Affine Aligner\n(112x112 Crop Normalization)"]
            ANTISPOOF["MiniFASNet Anti-Spoofing\n(Print/Replay Mask Classification)"]
        end

        subgraph Stage2_Augment["Stage 2: 23-Variant Augmentation Engine"]
            TIER1["Tier-1 Classical Generator\n(SIMD Blur, Lighting, Contrast, Motion)"]
            TIER2["Tier-2 Environmental Engine\n(Occlusion Masks & 15m Scale Rescale)"]
        end

        subgraph Stage3_Feature["Stage 3: Feature Extraction & Verification"]
            ADAFACE["AdaFace IR-52 Neural Encoder\n(512-Dim L2 Normalized Vectors)"]
            COSINE_GATE["Quality-Weighted Cosine Gate\n(Threshold ≥ 0.48 vs Anchor)"]
        end

        subgraph Stage4_Cluster["Stage 4: Sub-Center Aggregation"]
            SKMEANS["Spherical K-Means Aggregator\n(k=3: Frontal, Left, Right)"]
        end
    end

    subgraph Central_Storage_Hub["Central Storage Hub"]
        PG_DB[("eap-hub-db\nPostgreSQL 16 + pgvector\n(vector(512) HNSW Index)")]
        REDIS_CACHE[("eap-redis-cache\nPipeline Ledger & Queue")]
        DLQ_STORE[("Dead Letter Queue (DLQ)\nRejected Photo Audit Store")]
    end

    subgraph Edge_Compiler_Dist["Edge Compiler & Distribution System"]
        COMPILER["FAISS Edge Compiler Engine\n(HNSW-Flat / HNSW-SQ8 Compression)"]
        BUNDLE_STORE[("Encrypted FAISS Bundles\n(.bin + student_map.json)")]
        EDGE_NODE_1["Edge Camera Node 1\n(Raspberry Pi 5 / Jetson Orin)"]
        EDGE_NODE_N["Edge Camera Node N\n(Raspberry Pi 5 / Jetson Orin)"]
    end

    %% Flow Connections
    CSV --> API_GATEWAY
    RAW_ZIP --> API_GATEWAY
    WEBCAM --> API_GATEWAY

    API_GATEWAY --> INGEST
    INGEST --> SCRFD
    SCRFD --> ALIGN
    ALIGN --> ANTISPOOF

    ANTISPOOF -- "Passed Spoof Gate" --> TIER1
    ANTISPOOF -- "Failed Spoof Gate" --> DLQ_STORE

    TIER1 --> TIER2
    TIER2 --> ADAFACE
    ADAFACE --> COSINE_GATE

    COSINE_GATE -- "Sim ≥ 0.48" --> SKMEANS
    COSINE_GATE -- "Sim < 0.48" --> DLQ_STORE

    SKMEANS --> PG_DB
    INGEST <--> REDIS_CACHE

    PG_DB --> COMPILER
    COMPILER --> BUNDLE_STORE
    BUNDLE_STORE -- "Encrypted OTA Sync" --> EDGE_NODE_1
    BUNDLE_STORE -- "Encrypted OTA Sync" --> EDGE_NODE_N

    classDef primary fill:#0891b2,stroke:#06b6d4,stroke-width:2px,color:#fff;
    classDef storage fill:#0f172a,stroke:#3b82f6,stroke-width:2px,color:#fff;
    classDef security fill:#7f1d1d,stroke:#ef4444,stroke-width:2px,color:#fff;
    classDef edge fill:#064e3b,stroke:#10b981,stroke-width:2px,color:#fff;

    class INGEST,SCRFD,ALIGN,ANTISPOOF,TIER1,TIER2,ADAFACE,COSINE_GATE,SKMEANS primary;
    class PG_DB,REDIS_CACHE,DLQ_STORE,BUNDLE_STORE storage;
    class API_GATEWAY security;
    class COMPILER,EDGE_NODE_1,EDGE_NODE_N edge;
```

---

## 6. End-to-End System Execution Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Admin as Admin / Ingestion Operator
    participant API as DMZ API Gateway
    participant Ledger as Redis Checkpoint Ledger
    participant Pipeline as EAP Augmentation Engine
    participant DB as PostgreSQL 16 (pgvector)
    participant Compiler as Edge FAISS Compiler
    participant Edge as Edge Node (Raspberry Pi 5)

    Admin->>API: POST /api/v2/enroll/batch (Zip Archive + CSV)
    API->>Ledger: Initialize Batch (Batch_ID, State=QUEUED)
    API-->>Admin: 202 Accepted (batch_id="bch_9046_2026")

    loop For Each Student in Manifest
        Pipeline->>Ledger: Update State (student_id, State=DETECTED)
        Pipeline->>Pipeline: SCRFD 10G Detection & 5-Point Affine Alignment
        Pipeline->>Pipeline: MiniFASNet Anti-Spoofing Verification
        alt Anti-Spoofing Failed
            Pipeline->>DB: Log DLQ Rejection (Reason: SPOOF_DETECTED)
            Pipeline->>Ledger: Update State (student_id, State=FAILED)
        else Anti-Spoofing Passed
            Pipeline->>Pipeline: Generate 23 Synthetic Variants (SIMD Classical + Environmental)
            Pipeline->>Pipeline: AdaFace 512D Vector Extraction & Cosine Gating
            Pipeline->>Pipeline: Spherical K-Means Clustering (k=3 Sub-Centers)
            Pipeline->>DB: Bulk Binary COPY Inserts (vector(512) for Center 1, 2, 3)
            Pipeline->>Ledger: Update State (student_id, State=COMMITTED)
        end
    end

    Admin->>Compiler: Trigger Edge Bundle Compilation (Cohort: "2026/CSE/A")
    Compiler->>DB: SELECT subcenter_vectors WHERE department='CSE' AND active=TRUE
    Compiler->>Compiler: Build HNSW-SQ8 Index & Generate student_map.json
    Compiler->>Compiler: Encrypt Bundle (AES-256-GCM + SHA-256 Signature)
    Compiler-->>Admin: Bundle Ready (SHA-256: 4f8a...c912)

    Edge->>Compiler: GET /api/v2/edge/bundle/2026_CSE_A (Bearer Token + Hardware Cert)
    Compiler-->>Edge: Stream Encrypted Bundle Zip
    Edge->>Edge: Verify SHA-256 Checksum & Decrypt into RAM Memory
    Edge-->>Admin: 200 OK Edge Index Live Sync Confirmed
```
