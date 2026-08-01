# 🏛️ SmartClass Enterprise AI Agent Ecosystem: Executive Architectural Report & Multi-Diagram Flow Engine (Part 1)

> **Document Class:** Principal Systems Architecture & Technical Reference Specification  
> **System Scope:** Central FastAPI Engine (`services/app/`), Multi-Agent Ecosystem (`services/app/ai/`), Edge Vision Nodes (`src/`), Enrollment Pipeline (`smartclass_enrollment_augmentation/`), & Web Dashboard (`frontend/`)  
> **Author:** Principal AI/ML Systems Architect & Lead Agentic Systems Engineer  
> **Date:** July 2026  
> **Baseline Release:** SmartClass Platform v2.1

---

## 1. Executive Overview & Subsystem Integration Matrix

### 1.1 Architectural Vision & Paradigm Shift
The **SmartClass Attendance Platform** automates biometric identity verification, attendance tracking, and compliance across large educational and enterprise institutions. To handle complex real-world operational challenges—such as motion blur, lighting variance, dispute resolutions, substitute faculty assignments, and DPDP Act 2023 data erasures—the system has evolved from isolated script tools into an **enterprise-grade, stateful, multi-agent agentic ecosystem**.

Originally dependent on single-turn `smolagents` scripts, the system is now standardized on **LangGraph Multi-Agent State Graphs** backed by asynchronous PostgreSQL state checkpointing (`AsyncPostgresSaver` with `psycopg_pool.AsyncConnectionPool`). This architecture guarantees:
1. **Asynchronous Human-in-the-Loop (HITL) Interruption:** Low-confidence inferences ($P < 0.85$) or high-risk mutation operations automatically invoke native LangGraph `interrupt()` gates, safely pausing state inside PostgreSQL `checkpoints` tables until an administrator issues a `Command(resume=...)`.
2. **Transactional State Persistence & Replay:** Every intermediate graph node mutation is persisted as a state snapshot, enabling fault recovery and trajectory replaying.
3. **Decoupled Governance & Security:** PII masking, runtime RBAC tool controls, and prompt injection blockers run as transparent middleware prior to LLM and tool execution.

---

### 1.2 Subsystem Integration Matrix

The table below maps the **7 Core AI Agents** across the SmartClass Platform architecture:

| Agent Name | Primary Responsibilities | Target Trigger Endpoints | Linked Subsystems & Storage | Guardrail & Governance Policies |
|---|---|---|---|---|
| **Agent 1: VLM Judge** (`vlm_judge.py`) | Evaluates ambiguous face crops ($0.65 \le S < 0.80$) using Visual Language Models (Qwen2.5-VL) vs enrolled reference images. | `POST /api/v1/agents/trigger`<br>`name: vlm_judge` | Edge Node (`src/`), S3 Crop Bucket, PostgreSQL (`attendance_events`) | `LOW_READ` query, `HIGH_MUTATE` commit (requires HITL interrupt if match score $< 0.85$). |
| **Agent 2: OD Verifier** (`od_verifier.py`) | Parses uploaded On-Duty/Leave PDFs via OCR, validates seals/signatures, and cross-references academic calendars. | `POST /api/v1/agents/trigger`<br>`name: od_verifier` | FastAPI (`services/app/`), Academic Calendar DB, S3 Storage | `MEDIUM_NOTIFY` calendar check, `HIGH_MUTATE` DB auto-approval. |
| **Agent 3: Substitute Dispatcher** (`substitute_dispatcher.py`) | Solves faculty scheduling constraints via OR-Tools when a teacher requests leave and dispatches alerts. | `POST /api/v1/agents/trigger`<br>`name: substitute_dispatcher` | Timetable DB, OR-Tools Solver, Push/SMS/Email Gateway | `MEDIUM_NOTIFY` notification dispatching, `HIGH_MUTATE` timetable override. |
| **Agent 4: Dispute Resolver** (`dispute_resolver.py`) | Audits student attendance dispute claims by re-evaluating RTSP frame buffers with AdaFace and generating SHAP feature heatmaps. | `POST /api/v1/agents/trigger`<br>`name: dispute_resolver` | Edge Camera Buffer, AdaFace Model Server, Postgres DB | `LOW_READ` buffer retrieval, `HIGH_MUTATE` attendance record update. |
| **Agent 5: DPDP Erasure** (`dpdp_erasure.py`) | Executes Right-to-Erasure compliance across PostgreSQL, FAISS/Milvus vector indices, Redis caches, and S3 photos. | `POST /api/v1/agents/trigger`<br>`name: dpdp_erasure` | PostgreSQL, FAISS Index, Redis Stream/Cache, S3 Storage | `HIGH_MUTATE` mandatory superadmin role check and transactional rollback. |
| **Agent 6: Edge Health Daemon** (`edge_daemon.py`) | Monitors camera RTSP stream health, detects dropped frame rates, and executes container restarts. | `POST /api/v1/agents/trigger`<br>`name: edge_daemon` | Edge Pi5/NUC Hardware, Docker Socket, SQLite Queue | `MEDIUM_NOTIFY` edge metrics check, `HIGH_MUTATE` container restart. |
| **Agent 7: Student RAG** (`student_rag.py`) | Answers student and parent policy queries regarding attendance percentages, condonation rules, and exam eligibility. | `POST /api/v1/agents/trigger`<br>`name: student_rag` | Policy Vector DB, Student Attendance Context DB | `LOW_READ` policy retrieval, bi-directional PII redaction middleware. |

---

## 2. Multi-Diagram Flow Engine (5 Enterprise Diagrams)

### Diagram 1: High-Level Enterprise Microservice Topology (`graph TD`)

This diagram details the physical and logical microservice topology connecting Edge Vision Hardware, Event Streaming, API Gateway Routers, Model Inference Pools, and Multi-Store Persistence:

```mermaid
graph TD
    subgraph Edge Hardware Tier
        E1["RTSP Camera 01 (Classroom 101)"] -->|H.264 Video Stream| E2["Edge Vision Engine (SCRFD + ByteTrack)"]
        E3["RTSP Camera 02 (Classroom 102)"] -->|H.264 Video Stream| E2
        E2 -->|Feature Vectors & Crops| E4["Local SQLite Event Queue"]
        E4 -->|Redis Stream Publisher| E5["Redis Cluster / Stream Gateway"]
    end

    subgraph API Gateway & Agent Governance Tier
        E5 -->|Event Ingestion| F1["FastAPI Central Backend Gateway"]
        WEB["React 18 Dashboard (Web/Admin)"] -->|REST / WebSockets| F1
        F1 -->|Authentication & Claims| F2["PII Redaction & Security Middleware"]
        F2 -->|Cache Lookup| F3["Redis Semantic Vector Cache"]
        F3 -->|Cache Miss| F4["Master Supervisor Orchestrator Agent"]
    end

    subgraph LangGraph Multi-Agent Execution Engine
        F4 -->|Delegate Intent| A1["Agent 1: VLM Judge Graph"]
        F4 -->|Delegate Intent| A2["Agent 2: OD Verifier Graph"]
        F4 -->|Delegate Intent| A3["Agent 3: Substitute Dispatcher"]
        F4 -->|Delegate Intent| A4["Agent 4: Dispute Resolver Graph"]
        F4 -->|Delegate Intent| A5["Agent 5: DPDP Erasure Graph"]
        F4 -->|Delegate Intent| A7["Agent 7: Student RAG Graph"]
    end

    subgraph Model Inference & Data Persistence Tier
        A1 -->|GPU Request| M1["Triton Inference Server (Qwen2.5-VL / AdaFace)"]
        A4 -->|GPU Request| M1
        A1 <--->|Checkpoints & Audits| DB1[("PostgreSQL DB (checkpoints & events)")]
        A2 <--->|Checkpoints & Audits| DB1
        A4 <--->|Checkpoints & Audits| DB1
        A5 <--->|Purge Embeddings| VDB[("FAISS / Milvus Vector Store")]
        A5 <--->|Purge Keys| F3
        A5 <--->|Purge DB Records| DB1
    end
```

---

### Diagram 2: 3-Pillar Enterprise Governance Architecture (`flowchart LR`)

This diagram illustrates the layered security pipeline intercepting every user prompt before LLM invocation, applying PII Masking, Semantic Caching, and Runtime Tool RBAC Controls:

```mermaid
flowchart LR
    subgraph Client Layer
        U[User Prompt / Agent Request]
    end

    subgraph Pillar 1: Guardrails & Safety Filter
        U --> PII1[PII Redaction Middleware]
        PII1 -->|Detect PII Tokens| PII2[Replace PII with Placeholders]
        PII2 --> INJ[Prompt Injection & Relevance Blocker]
        INJ -->|Injection Attack Identified| REJ[Reject Request & Alert Security Log]
        INJ -->|Passed Security Filter| SEM
    end

    subgraph Pillar 2: Semantic Vector Caching
        SEM[Semantic Vector Cache Manager] -->|Compute Query Embedding| COS[Cosine Similarity Check vs Cache]
        COS -->|Sim >= 0.92| HIT[Cache HIT: Return Precomputed Response]
        COS -->|Sim < 0.92| MISS[Cache MISS: Forward to Agent Engine]
    end

    subgraph Pillar 3: Runtime Tool RBAC Guard
        MISS --> AGENT[LangGraph Node Execution]
        AGENT --> TOOL[Tool Access Request]
        TOOL --> RBAC[Tool RBAC Guard]
        RBAC -->|Check Tool Risk Rating| RISK{Tool Risk Rating}
        RISK -->|LOW_READ| PERM[Validate Role Permission]
        RISK -->|MEDIUM_NOTIFY| PERM
        RISK -->|HIGH_MUTATE| AUTH{Has Admin Role or Token?}
        AUTH -->|No| PERM_ERR[Raise PermissionError Exception]
        AUTH -->|Yes| PERM
        PERM -->|Authorized| EXEC[Execute Tool Function]
    end

    EXEC --> UNMASK[PII Unmasking Middleware]
    UNMASK --> RES[Return Final Response to Client]
```

---

### Diagram 3: LangGraph State Checkpoint & HITL Life Cycle (`stateDiagram-v2`)

This state diagram models the complete execution lifecycle of a stateful LangGraph agent graph, including PostgreSQL checkpointing and native `interrupt()` pause/resume transitions:

```stateDiagram-v2
    [*] --> PENDING : HTTP POST Trigger Request
    PENDING --> RUNNING : get_checkpointer() Initialized

    state RUNNING {
        [*] --> InspectGuardrails
        InspectGuardrails --> ParseIntent : Passed Security Checks
        ParseIntent --> ExecuteNodeStep : Intent Target Resolved
        ExecuteNodeStep --> EvaluateConfidence : Tool Execution Completed
    }

    EvaluateConfidence --> COMPLETED : Confidence >= 0.85 & Low Risk
    EvaluateConfidence --> INTERRUPTED_HITL : Confidence < 0.85 or HIGH_MUTATE Tool

    state INTERRUPTED_HITL {
        [*] --> NativeInterruptGate : Call interrupt()
        NativeInterruptGate --> PostgresSnapshot : Save Snapshot to checkpoints Table
        PostgresSnapshot --> AwaitingHumanReview : Execution Paused
    }

    AwaitingHumanReview --> RESUMED : POST /api/v1/agents/resume/{thread_id}
    RESUMED --> RUNNING : Load Snapshot & Pass Command(resume=...)
    
    RUNNING --> FAILED : Timeout / Max Steps (15) Exceeded
    COMPLETED --> [*] : Final Verdict Committed
    FAILED --> [*] : Error Audit Logged
```

---

### Diagram 4: End-to-End Attendance Dispute Sequence (`sequenceDiagram`)

This sequence diagram depicts the interaction between the Student Portal, Central FastAPI Server, Dispute Resolver Agent, AdaFace Model Server, and Database:

```mermaid
sequenceDiagram
    autonumber
    actor Student as Student (Web Dashboard)
    participant API as FastAPI Backend (/api/v1/agents/trigger)
    participant DisputeAgent as Agent 4: Dispute Resolver Graph
    participant FrameTool as RTSP Frame Retriever Tool
    participant AdaFace as AdaFace ONNX Model Server
    participant SHAPTool as SHAP Heatmap Visualizer Tool
    participant DB as PostgreSQL Database

    Student->>API: Submit Dispute Claim (session_id=SESS_901, date=2026-07-22)
    API->>DisputeAgent: ainvoke(initial_state, config={thread_id})
    DisputeAgent->>FrameTool: Retrieve RTSP Frame Crops (room_id=ROOM_101, timestamp)
    FrameTool-->>DisputeAgent: Return Frame Crops [crop_01.jpg, crop_02.jpg]
    
    DisputeAgent->>AdaFace: Compute Cosine Similarity (crop_01 vs reference_crop)
    AdaFace-->>DisputeAgent: Return Similarity Score (0.86)
    
    alt Similarity Score >= 0.80
        DisputeAgent->>SHAPTool: Generate Feature Attribution Heatmap (crop_01.jpg)
        SHAPTool-->>DisputeAgent: Return Heatmap URL (s3://shap/heatmap_01.jpg)
        DisputeAgent->>DB: Override Attendance Record (Set status=PRESENT, proxy_flag=FALSE)
        DB-->>DisputeAgent: Transaction Committed
        DisputeAgent-->>API: Resolution: UPDATED_PRESENT (Score: 0.86)
        API-->>Student: Display Resolution & Visual Attribution Proof
    else Similarity Score < 0.80
        DisputeAgent->>DB: Record Dispute Rejection (Set status=ABSENT)
        DisputeAgent-->>API: Resolution: REJECTED_ABSENT (Score: 0.54)
        API-->>Student: Dispute Rejected (Insufficient Similarity)
    end
```

---

### Diagram 5: Multi-Store Transactional Erasure Flow for DPDP Act Compliance (`graph TD`)

This diagram illustrates how Agent 5 (DPDP Erasure Agent) executes atomic data deletion across four decoupled persistence stores:

```mermaid
graph TD
    subgraph Client Request
        REQ["Erasure Request (Student ID: STD_1006)"] --> GUARD["Role Permission Validation (Superadmin)"]
    end

    subgraph Agent 5: DPDP Erasure Transaction Coordinator
        GUARD --> LOCK["Node 1: Lock Student Record in Postgres"]
        LOCK --> P1["Node 2: Execute PostgreSQL Data Purge"]
        P1 --> P2["Node 3: Execute Vector Index Purge"]
        P2 --> P3["Node 4: Execute S3 Media Purge"]
        P3 --> P4["Node 5: Execute Redis Cache Flush"]
    end

    subgraph Targeted Data Stores
        P1 -->|DELETE FROM student_profiles, attendance_events| DB[("PostgreSQL Relational DB")]
        P2 -->|faiss_erase / milvus_delete_vector| VEC[("FAISS / Milvus Vector Index")]
        P3 -->|s3.delete_objects(enrollment_crops)| S3["AWS S3 Media Bucket"]
        P4 -->|redis.delete(student:STD_1006:*)| REDIS[("Redis In-Memory Cache")]
    end

    subgraph Transaction Audit & Verification
        DB --> VERIFY["Node 6: Verify Zero Residual Records"]
        VEC --> VERIFY
        S3 --> VERIFY
        REDIS --> VERIFY
        VERIFY --> LOG["Write Cryptographic Audit Record to agent_audit_log"]
        LOG --> RESP["Return Deletion Status Summary"]
    end
```

---

## 3. Core Architectural Governance Specifications

### 3.1 Observability, Telemetry & Faithfulness Engine
To prevent agent runaway loops and track token costs in production, every graph invocation is wrapped by the `AgentExecutionTracer` (`services/app/ai/observability/tracer.py`):

1. **Step Budget Breaker:**
   Executes a strict loop limit. If an agent executes more than **15 microsteps** without reaching an end node, execution is terminated immediately:
   $$\text{StepBudgetExceeded} \iff N_{\text{steps}} > 15$$
2. **Token Cost Budget Breaker:**
   Accumulates prompt and completion tokens. If total token consumption exceeds **50,000 tokens** for a single session, execution raises a `RuntimeError`:
   $$T_{\text{total}} = \sum_{i=1}^{K} (T_{\text{prompt}, i} + T_{\text{completion}, i}) \le 50,000$$
3. **Time-to-First-Token (TTFT):**
   Measures microsecond latency between the initial request timestamp ($t_{\text{start}}$) and the first LLM token emission ($t_{\text{first\_token}}$):
   $$\text{TTFT} = (t_{\text{first\_token}} - t_{\text{start}}) \times 1000 \quad [\text{ms}]$$
4. **Faithfulness & Grounding Math:**
   The `FaithfulnessEvaluator` (`services/app/ai/observability/evaluator.py`) calculates response grounding against retrieved context chunks using set-based n-gram overlap ratio:
   $$S_{\text{faithfulness}} = \frac{|W_{\text{response}} \cap W_{\text{context}}|}{|W_{\text{response}}|}$$
   An answer is flagged as a hallucination if $S_{\text{faithfulness}} < 0.45$.

---

### 3.2 PII Redaction & Tool Security Governance
To comply with global privacy regulations, all unstructured prompts pass through `PIIRedactionMiddleware` (`services/app/ai/guardrails/pii_redactor.py`):

1. **Bi-Directional Redaction Pattern:**
   Sensitive PII entities (Emails, Phone Numbers, SSNs, Credit Cards) are masked before LLM transmission using deterministic placeholders:
   $$\text{Prompt}_{\text{raw}} \xrightarrow{\text{mask()}} \text{Prompt}_{\text{sanitized}} + \text{Map}_{\text{PII}}$$
   Post-LLM generation, placeholders are restored:
   $$\text{Response}_{\text{sanitized}} \xrightarrow{\text{unmask()}} \text{Response}_{\text{final}}$$
2. **Tool Risk Ratings (`ToolRiskLevel`):**
   Tools are decorated with explicit risk levels inside `ToolRBACGuard` (`services/app/ai/guardrails/rbac_guard.py`):
   - `LOW_READ`: Read-only queries (`fetch_attendance_db`, `student_attendance_context`).
   - `MEDIUM_NOTIFY`: Notifications and calendar checks (`notification_dispatcher`, `academic_calendar_check`).
   - `HIGH_MUTATE`: Database writes and erasures (`override_attendance_db`, `postgres_student_purger`, `faiss_vector_purger`). Executing `HIGH_MUTATE` tools without an `admin` or `superadmin` role raises an explicit `PermissionError`.

---

### 3.3 Sub-10ms Semantic Query Vector Caching
The `SemanticCacheManager` (`services/app/ai/cache/semantic_cache.py`) intercepts queries before agent graph execution:

1. **Cosine Similarity Formula:**
   Computes vector similarity between incoming query embedding $\vec{v}_q$ and cached query vector $\vec{v}_c$:
   $$\text{CosSim}(\vec{v}_q, \vec{v}_c) = \frac{\vec{v}_q \cdot \vec{v}_c}{\|\vec{v}_q\| \|\vec{v}_c\|}$$
2. **Cache Hit Policy:**
   - If $\text{CosSim} \ge 0.92$: Returns pre-computed cached response in $<10\text{ms}$, bypassing LLM and tool execution completely.
   - If $\text{CosSim} < 0.92$: Cache miss; forwards query to agent execution graph and caches resultant output upon completion.
