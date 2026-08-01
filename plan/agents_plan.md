# 🤖 SmartClass Autonomous AI Agent Ecosystem Architecture Report

**Role:** Principal AI/ML Systems Architect & Lead Agentic Systems Engineer  
**Scope:** Evolving `services/app/ai/` from single-turn `smolagents` scripts to a stateful, fault-tolerant **LangGraph Multi-Agent Ecosystem**  
**Repository Baseline:** SmartClass v2.1

---

## Executive Summary & Architectural Paradigm Shift

The current AI ecosystem in `services/app/ai/` relies on single-turn `smolagents` (`ToolCallingAgent`) executed via threadpools in `services/app/ai/agent/executor.py`. While effective for basic photo quality checks and one-shot diagnostic tasks, this architecture suffers from three major limitations when scaling to autonomous campus operations:

1. **State Statelessness:** Mid-execution failures lose all context; loops cannot resume after restart.
2. **Lack of Human-In-The-Loop (HITL) Interruption:** Low-confidence AI decisions either fail silently or require manual external polling.
3. **Coarse-Grained Tool Execution:** `smolagents` passes all tools to a single prompt loop without deterministic step routing or strict DAG guardrails.

By migrating to **LangGraph state machines backed by `AsyncPostgresSaver`**, SmartClass gains persistent graph checkpoints, deterministic node transitions, conditional routing based on ML confidence scores, and native HITL interrupts for sensitive administrative actions.

---

## 1. Codebase Readiness & Gap Analysis Matrix for 7 AI Agents

| # | Agent Name | Target Repo File(s) | Current Implementation | Readiness Score | Missing Tools & Infrastructure Dependencies |
|---|------------|---------------------|------------------------|-----------------|---------------------------------------------|
| **1** | **VLM Borderline Verification Judge Agent** | [review_queue.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/decision/review_queue.py), [vlm_reviewer.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/decision/vlm_reviewer.py), [agent_routes.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/agents/agent_routes.py) | Standalone background thread invoking `InternVL2-2B` crop comparison. Manual CSV fallback inspection. | **Minor Refactor** | ❌ `Qwen2.5-VL` VLM client API wrapper. ❌ Automatic FAISS reference crop retriever node. ❌ DB override event emitter. |
| **2** | **LangGraph OD & Leave Verification Agent** | [phase2_routes.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/phase2_routes.py), `services/app/ai/agents/od_verification.py` | Manual approval endpoints (`POST /od-requests`, `PATCH /approve`) requiring double faculty/HOD clicks. | **Major Gap** | ❌ `PDFDocumentOCRTool` (LayoutLMv3/Qwen2.5-VL scanner). ❌ `AcademicCalendarCrossCheckTool`. ❌ `StudentODCapValidatorTool`. ❌ DB schema `supporting_document_url`. |
| **3** | **Smart Substitute Faculty Dispatcher Agent** | [sessions_routes.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/timetable/sessions_routes.py), `services/app/ai/agents/substitute_dispatcher.py` | `PATCH /sessions/{id}/substitute` requires manual dropdown faculty selection. | **Major Gap** | ❌ `ORToolsConstraintSolverTool` (Google OR-Tools solver). ❌ `FacultyScheduleAvailabilityTool`. ❌ `NotificationDispatcherTool` (Email/WhatsApp/Push). |
| **4** | **LangGraph Attendance Audit & Dispute Agent** | [phase2_routes.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/attendance/phase2_routes.py), [summary.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/services/attendance/summary.py) | Manual override endpoint (`PATCH /attendance/{id}/override`). No automated evidence re-evaluation. | **Major Gap** | ❌ `RTSPFrameBufferRetrieverTool` (S3/local storage frame slice retriever). ❌ `AdaFaceReInferenceTool`. ❌ `SHAPAttributionVisualizerTool`. |
| **5** | **DPDP Act 2023 Compliance & Erasure Agent** | [faiss_tools.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/ai/tools/face/faiss_tools.py), [crypto.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/core/crypto.py) | `EraseStudentTool` and `faiss_compact()` exist in isolation. No transactional multi-store rollback wrapper. | **Minor Refactor** | ❌ `PostgresStudentDataPurgerTool`. ❌ `RedisCachePurgeTool`. ❌ `S3PhotoFrameEraserTool`. ❌ State rollback coordinator. |
| **6** | **Autonomous Edge Daemon Agent** | [capture.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/vision/detector.py), [event_sender.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/core/event_sender.py) | Basic `try/except` reconnection loop on RTSP frames. No self-healing daemon or SQLite queue repair. | **Major Gap** | ❌ `RTSPStreamHealthCheckTool`. ❌ `SQLiteQueueRepairTool`. ❌ `RedisPubSubVectorSyncTool`. Local edge daemon runner. |
| **7** | **Student & Parent RAG Assistant Agent** | [student_portal_routes.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/api/routers/student_portal/student_portal_routes.py) | Traditional REST endpoints returning JSON summaries (`/summary`, `/mooc`). No natural language Q&A. | **Minor Refactor** | ❌ `pgvector` semantic retrieval tool. ❌ `StudentAttendanceContextRetrieverTool`. ❌ PII redaction guardrail filter. |

---

## 2. LangGraph Agent Architecture & State Flow Blueprint

### Agent 1: VLM Borderline Verification Judge Agent
* **Execution Mode:** Background Async Worker (Redis Queue consumer)

```
[Fetch Queue Item] ──> [Retrieve Reference Crops] ──> [Invoke Qwen2.5-VL]
                                                             │
                                                    (Similarity Score)
                                                             │
                                        ┌────────────────────┴────────────────────┐
                                 (Score >= 0.85)                           (Score < 0.85)
                                        │                                         │
                             [Auto-Commit Attendance]                    [Pause: Paused for Admin HITL]
```

* **State Schema:**
  ```python
  class VLMJudgeState(TypedDict):
      review_id: str
      track_id: int
      crop_path: str
      student_id: str
      enrolled_crops: list[str]
      vlm_match_score: float
      reasoning: str
      verdict: Literal["MATCH", "MISMATCH", "UNCERTAIN"]
      auto_committed: bool
      admin_approved: bool | None
  ```
* **Tools Needed:** `FetchPendingReviewCropTool`, `GetEnrolledRefCropsTool`, `Qwen25VLVerificationTool`, `CommitAttendanceOverrideTool`.
* **HITL Interrupt Point:** Pauses state execution via `interrupt()` if `vlm_match_score < 0.85` or verdict is `"UNCERTAIN"`, waiting for manual admin approval.

---

### Agent 2: LangGraph OD & Leave Verification Agent
* **Execution Mode:** Asynchronous API Router (`POST /api/v1/od-requests/auto-verify`)

```
[Ingest Certificate PDF] ──> [Parse LayoutLMv3 / OCR] ──> [Cross-Check Academic Calendar]
                                                                      │
                                                           [Validate Student OD Cap]
                                                                      │
                                                           (All Rules Passed?)
                                                                      │
                                                   ┌──────────────────┴──────────────────┐
                                                 (Yes)                                  (No)
                                                   │                                     │
                                        [Auto-Approve OD DB]                 [Flag for HOD Review (HITL)]
```

* **State Schema:**
  ```python
  class ODVerificationState(TypedDict):
      od_request_id: int
      student_id: str
      document_url: str
      extracted_text: str
      extracted_dates: list[str]
      has_official_seal: bool
      has_signature: bool
      calendar_valid: bool
      od_days_remaining: int
      confidence_score: float
      status: Literal["APPROVED", "REJECTED", "MANUAL_REVIEW"]
      rejection_reason: str | None
  ```
* **Tools Needed:** `PDFDocumentOCRTool`, `AcademicCalendarTool`, `StudentODCapValidatorTool`, `ApproveODRequestTool`.
* **HITL Interrupt Point:** If `confidence_score < 0.90` or `has_official_seal == False`, graph halts with `status = "MANUAL_REVIEW"` for HOD dashboard review.

---

### Agent 3: Smart Substitute Faculty Dispatcher Agent
* **Execution Mode:** Background Async Worker + FastAPI Trigger

```
[Faculty Leave Submitted] ──> [Query Affected Sessions] ──> [Run OR-Tools Constraint Solver]
                                                                          │
                                                                 (Candidate Found?)
                                                                          │
                                                       ┌──────────────────┴──────────────────┐
                                                     (Yes)                                  (No)
                                                       │                                     │
                                            [Assign Substitute DB]                [Escalate to HOD (HITL)]
                                                       │
                                            [Dispatch Notifications]
```

* **State Schema:**
  ```python
  class SubstituteDispatcherState(TypedDict):
      leave_request_id: int
      absent_faculty_id: str
      department_id: int
      affected_session_ids: list[str]
      candidate_faculty: list[dict]
      selected_substitute_id: str | None
      solver_status: str
      notifications_sent: bool
  ```
* **Tools Needed:** `GetAffectedSessionsTool`, `ORToolsSolverTool`, `AssignSubstituteTool`, `NotificationDispatcherTool`.
* **HITL Interrupt Point:** If OR-Tools finds zero candidate faculty with matching domain expertise without scheduling conflicts, escalates to HOD with a suggested list of partial matches.

---

### Agent 4: LangGraph Attendance Audit & Dispute Resolution Agent
* **Execution Mode:** Async FastAPI Router + Worker

```
[Dispute Ticket Raised] ──> [Fetch RTSP Frame Buffer (S3)] ──> [Re-run SCRFD & AdaFace]
                                                                        │
                                                             [Generate SHAP Attribution]
                                                                        │
                                                             (Re-Inference Match >= 0.80?)
                                                                        │
                                                     ┌──────────────────┴──────────────────┐
                                                   (Yes)                                  (No)
                                                     │                                     │
                                          [Auto-Update Attendance]                [Generate Audit Proof & Reject (HITL)]
```

* **State Schema:**
  ```python
  class DisputeResolutionState(TypedDict):
      dispute_id: str
      student_id: str
      session_id: str
      claimed_timestamp: str
      frame_crops: list[str]
      adaface_embeddings: list[list[float]]
      similarity_score: float
      shap_heatmap_url: str | None
      resolution: Literal["UPDATED_PRESENT", "REJECTED_ABSENT", "ESCALATED"]
  ```
* **Tools Needed:** `RTSPFrameBufferRetrieverTool`, `AdaFaceReInferenceTool`, `SHAPAttributionVisualizerTool`, `OverrideAttendanceRecordTool`.
* **HITL Interrupt Point:** Pauses before modifying database records if the similarity score is in the borderline zone ($0.65 \le S < 0.80$).

---

### Agent 5: DPDP Act 2023 Compliance & Erasure Agent
* **Execution Mode:** Multi-Stage Transactional Graph (Background Task)

```
[Erasure Request Ingested] ──> [Lock Student Record (DB)] ──> [Stage 1: Erase Postgres Metadata]
                                                                           │
                                                              [Stage 2: Purge Vector Indexes (FAISS/Milvus)]
                                                                           │
                                                              [Stage 3: Delete S3/Local Photo Crops]
                                                                           │
                                                              [Stage 4: Flush Redis Cache]
                                                                           │
                                                             (All Stages Successful?)
                                                                           │
                                                     ┌─────────────────────┴─────────────────────┐
                                                   (Yes)                                       (No)
                                                     │                                          │
                                          [Write Compliance Audit]                    [Trigger State Rollback]
```

* **State Schema:**
  ```python
  class DPDPComplianceState(TypedDict):
      erasure_request_id: str
      student_id: str
      stages_completed: list[str]
      postgres_purged: bool
      vector_purged: bool
      storage_purged: bool
      cache_purged: bool
      rollback_triggered: bool
      error_log: list[str]
  ```
* **Tools Needed:** `PostgresDataPurgerTool`, `FAISSErasureTool`, `S3PhotoEraserTool`, `RedisCachePurgerTool`, `ComplianceAuditLoggerTool`.
* **HITL Interrupt Point:** If vector index compaction fails or S3 file deletions raise permission errors, the graph pauses, halts stage execution, and requires Data Protection Officer (DPO) intervention before committing or rolling back.

---

### Agent 6: Autonomous Self-Healing Edge Agent Daemon
* **Execution Mode:** Edge Local Async Daemon (`src/core/edge_daemon.py`)

```
[Poll Edge System Metrics] ──> [Check RTSP RTSP Stream Ping] ──> [Check Local SQLite Queue]
                                             │                                  │
                                     (Stream Frozen?)                   (Queue Corrupted?)
                                             │                                  │
                                 [Restart Camera Driver]            [Rebuild SQLite WAL]
                                             │                                  │
                                             └──────────────────┬───────────────┘
                                                                │
                                                  [Sync FAISS Vector Deltas (Redis)]
```

* **State Schema:**
  ```python
  class EdgeHealthState(TypedDict):
      device_id: str
      rtsp_status: dict[str, bool]
      fps_metrics: dict[str, float]
      sqlite_pending_events: int
      sqlite_corrupted: bool
      redis_sync_lag_sec: float
      actions_taken: list[str]
  ```
* **Tools Needed:** `RTSPStreamHealthCheckTool`, `ProcessRestartTool`, `SQLiteQueueRepairTool`, `RedisVectorSyncTool`.
* **HITL Interrupt Point:** Automatic self-healing attempts up to 3 times. If RTSP camera stream fails 3 consecutive driver restarts, alerts central backend monitoring (Grafana/Loki) and flags node as degraded.

---

### Agent 7: Student & Parent RAG Conversational Assistant Agent
* **Execution Mode:** Synchronous WebSocket / API Router (`POST /api/v1/student-portal/chat`)

```
[Query Ingested] ──> [PII Sanitizer & Guardrail] ──> [Semantic Search (pgvector)]
                                                                  │
                                                     [Fetch Academic / Attendance DB]
                                                                  │
                                                     [Synthesize Response (LLM)]
```

* **State Schema:**
  ```python
  class StudentRAGState(TypedDict):
      student_id: str
      user_role: str
      raw_query: str
      sanitized_query: str
      retrieved_chunks: list[str]
      db_attendance_context: dict
      generated_answer: str
      pii_flagged: bool
  ```
* **Tools Needed:** `PIIGuardrailSanitizerTool`, `PgvectorRetrieverTool`, `StudentAttendanceContextTool`, `LLMResponseSynthesizerTool`.
* **HITL Interrupt Point:** Pure automated Q&A. If prompt injection or unauthorized cross-student data access is detected by the PII guardrail, the request is immediately dropped with an access violation log.

---

## 3. Tool Registry & API Contracts Audit

### Direct Reuse of Existing `smolagents` Tools
The codebase in `services/app/ai/tools/` already provides **42 tool definitions** that can be wrapped as LangGraph `@tool` functions:

1. **Face & FAISS Tools (`services/app/ai/tools/face/`):**
   - `AlignFaceTool`, `DetectEnrollmentFaceTool`, `ExtractEmbeddingTool`
   - `EraseStudentTool`, `RebuildIndexTool`, `ValidateIndexTool`, `IndexSearchTool`
2. **Quality Tools (`services/app/ai/tools/reporting/`):**
   - `BlurDetectionTool`, `BrightnessCheckTool`, `PoseEstimationTool`, `OcclusionCheckTool`
3. **Ops Tools (`services/app/ai/tools/ops/`):**
   - `HealthCheckTool`, `DockerComposeTool`, `EdgeNodeMetricsTool`, `PrometheusQueryTool`

---

### Missing Tool Classes Specification

The following 8 custom tool classes must be added to support the agent ecosystem:

```python
# 1. Document OCR & Verification Tool
class PDFDocumentOCRTool(BaseTool):
    name = "pdf_document_ocr"
    description = "Parses uploaded OD/Leave PDFs using LayoutLMv3/Qwen2.5-VL to extract text, dates, seals, and signatures."
    def forward(self, document_url: str) -> dict: ...

# 2. Academic Calendar Validation Tool
class AcademicCalendarTool(BaseTool):
    name = "academic_calendar_check"
    description = "Cross-references event dates against official university academic calendars and exam schedules."
    def forward(self, dates: list[str], department_id: int) -> dict: ...

# 3. Google OR-Tools Constraint Solver Tool
class ORToolsSolverTool(BaseTool):
    name = "or_tools_substitute_solver"
    description = "Finds optimal non-conflicting substitute faculty using constraint programming."
    def forward(self, session_id: str, absent_faculty_id: str) -> list[dict]: ...

# 4. RTSP Frame Buffer Slice Retriever
class RTSPFrameBufferRetrieverTool(BaseTool):
    name = "rtsp_frame_buffer_retriever"
    description = "Retrieves raw frame crops for a given room_id and timestamp window from S3/local buffer storage."
    def forward(self, room_id: str, timestamp: float, window_sec: float = 5.0) -> list[str]: ...

# 5. SHAP Attribution Visualizer Tool
class SHAPAttributionVisualizerTool(BaseTool):
    name = "shap_attribution_visualizer"
    description = "Generates visual feature attribution maps explaining model identity matching confidence."
    def forward(self, crop_path: str, reference_path: str) -> str: ...

# 6. Postgres Student Data Purger Tool
class PostgresDataPurgerTool(BaseTool):
    name = "postgres_student_purger"
    description = "Executes transactional erasure of student metadata across core relational tables."
    def forward(self, student_id: str) -> dict: ...

# 7. SQLite Queue Repair Tool (Edge)
class SQLiteQueueRepairTool(BaseTool):
    name = "sqlite_queue_repair"
    description = "Detects and repairs corrupted WAL/journal files in local edge attendance event database."
    def forward(self, db_path: str) -> bool: ...

# 8. PII Guardrail & Sanitizer Tool
class PIIGuardrailSanitizerTool(BaseTool):
    name = "pii_guardrail_sanitizer"
    description = "Sanitizes queries and prevents prompt injection or cross-tenant student data leakage."
    def forward(self, query: str, requesting_user_id: str) -> dict: ...
```

---

## 4. State Persistence, Checkpointing & Deployment Topology

### State Checkpointing via `AsyncPostgresSaver`
To replace the ephemeral threadpool worker in `services/app/ai/agent/executor.py`, LangGraph states will be persisted in PostgreSQL using `AsyncPostgresSaver`.

```python
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy.ext.asyncio import create_async_engine

# Database-backed agent graph checkpointing
engine = create_async_engine(settings.DATABASE_URL)
checkpointer = AsyncPostgresSaver(engine)

# Graph compilation with persistence
app = graph_builder.compile(
    checkpointer=checkpointer,
    interrupt_before=["admin_approval_node"] # Native HITL pause
)
```

This guarantees that:
1. Every node execution step is saved to the `checkpoint_blobs` and `checkpoints` DB tables.
2. If the FastAPI application or Docker container restarts mid-agent workflow, execution resumes **from the exact failed node** without re-running previous steps.

---

### Deployment Topology Breakdown

```
                       ┌─────────────────────────────────────────────────────────┐
                       │                     CLIENT / API                        │
                       └────────────────────────────┬────────────────────────────┘
                                                    │
                                                    ▼
                       ┌─────────────────────────────────────────────────────────┐
                       │                 FastAPI REST / WebSockets               │
                       │           (Synchronous Routers & Graph Triggers)        │
                       └──────────────┬───────────────────────────┬──────────────┘
                                      │                           │
                   (Async Tasks)      ▼                           ▼   (Sync Realtime)
       ┌─────────────────────────────────────────┐     ┌──────────────────────────┐
       │   Redis Streams / Arq Worker Queue      │     │  Student RAG Assistant   │
       │                                         │     │  (Agent 7 - Fast Router) │
       │  • Agent 1: VLM Judge                   │     └──────────────────────────┘
       │  • Agent 2: OD Verification             │
       │  • Agent 3: Substitute Dispatcher       │
       │  • Agent 4: Dispute Resolution          │
       │  • Agent 5: DPDP Compliance             │
       └──────────────────────┬──────────────────┘
                              │
                              ▼
       ┌─────────────────────────────────────────┐
       │ PostgreSQL Checkpointer & Relational DB │
       │      (AsyncPostgresSaver State DB)      │
       └─────────────────────────────────────────┘

                                  ▲
                                  │ (Redis Vector Sync & Event Delivery)
                                  │
       ┌──────────────────────────┴──────────────────────────┐
       │ Edge Hardware (NUC / Jetson Orin)                   │
       │  • Agent 6: Autonomous Self-Healing Edge Daemon     │
       │  • Vision Pipeline (SCRFD + ByteTrack + AdaFace)    │
       └─────────────────────────────────────────────────────┘
```

1. **Synchronous API Routers:**
   - **Agent 7 (Student RAG Assistant):** Low-latency (<1.5s) streaming WebSocket/REST router directly handling user chats.
2. **Background Async Workers (Redis / Arq Queue):**
   - **Agents 1, 2, 3, 4, 5:** Decoupled multi-step graphs running in dedicated background worker processes to prevent blocking main HTTP threads.
3. **Edge Local Daemons:**
   - **Agent 6 (Autonomous Edge Daemon):** Standalone Python daemon process running locally on Raspberry Pi 5 / Jetson Orin edge nodes.

---

### Guardrails, Token Controls & Fallback Strategies

To prevent runaway costs, infinite LLM execution loops, or API rate-limit crashes:

1. **Max Graph Step Limit:** Every compiled graph enforces a strict `recursion_limit=15`.
2. **Wall-Clock Timeouts:** Enforced via `asyncio.wait_for(graph.ainvoke(...), timeout=180.0)` (3 minutes max per agent run).
3. **LLM Retry Backoff:** All LLM calls inherit the `RetryableModel` wrapper from [llm_client.py](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/ai/models/llm_client.py) with exponential backoff on `429/503` responses.
4. **Deterministic Rule Fallbacks:**
   - If **VLM Judge Agent** times out → falls back to existing cosine similarity decision.
   - If **OD Verification Agent** crashes → marks request as `pending_manual_review` for human approval.
   - If **Substitute Dispatcher Agent** fails → sends an emergency alert notification to department HOD.

---

## Next Steps for Implementation

1. **Directory Structure:** Create `services/app/ai/agents/` and initialize LangGraph modules for each of the 7 agents.
2. **Install LangGraph Dependencies:** Add `langgraph>=0.2.0` and `langgraph-checkpoint-postgres` to `services/requirements.txt`.
3. **Tool Implementation:** Implement missing tool classes in `services/app/ai/tools/`.
4. **Database Checkpointing Migration:** Run Alembic migration to create `langgraph` state checkpoint tables.