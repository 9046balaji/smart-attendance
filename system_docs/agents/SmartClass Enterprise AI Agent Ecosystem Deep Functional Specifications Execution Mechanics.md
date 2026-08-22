# 🤖 SmartClass Enterprise AI Agent Ecosystem: Deep Functional Specifications & Execution Mechanics (Part 2)

> **Document Class:** Functional Specification & Execution Mechanics Specification
> **System Scope:** Multi-Agent Engine (`services/app/ai/agents/`), Edge Daemons (`src/core/`), & Tool Registry (`services/app/ai/tools/`)
> **Author:** Lead Agentic Systems Engineer & Principal AI Architect
> **Date:** July 2026
> **Baseline Release:** SmartClass Platform v2.1

---

## Executive Introduction

This document forms **Part 2** of the SmartClass AI Agent Ecosystem technical documentation series. Following the architectural overview and microservice topology presented in Part 1, this report provides a deep functional specification for each of the **7 Autonomous AI Agents**.

Each agent specification is structured into six technical pillars:

1. **System Mission & Operational Impact**
2. **Typed State Schema (`TypedDict` / Pydantic)**
3. **LangGraph Execution Diagram (`graph TD`)**
4. **Tool Bindings & MCP Registry Specifications**
5. **Decision Logic & Human-in-the-Loop (HITL) Rules**
6. **Failure Recovery & Fallback Strategies**

---

## 1. Agent 1: VLM Borderline Verification Judge Agent

### 1.1 System Mission & Operational Impact

* **Target File:** `services/app/ai/agents/vlm_judge.py`
* **Problem Solved:** Edge nodes frequently generate ambiguous facial recognition matches under severe shadows, dynamic seating angles, or motion blur. Legacy implementations dumped these low-confidence crops into `logs/review_queue.csv` for manual human inspection.
* **Operational Impact:** Eliminates manual CSV inspection queues by deploying a Vision-Language Model (Qwen2.5-VL-7B-Instruct / Florence-2-Large) to perform automated visual feature reasoning (eye spacing, nose shape, ear structure, scar/mole landmarks) against enrolled reference images. Auto-commits high-confidence visual matches ($\ge 0.85$) directly to PostgreSQL while routing ambiguous edge cases to a dashboard review interface.

---

### 1.2 Typed State Schema

```python
from typing import TypedDict, Literal, Optional, List, Dict, Any

class VLMJudgeState(TypedDict):
    review_id: str
    track_id: int
    crop_path: str
    student_id: str
    enrolled_crops: List[str]
    vlm_match_score: float
    reasoning: str
    verdict: Literal["MATCH", "MISMATCH", "UNCERTAIN"]
    auto_committed: bool
    admin_approved: Optional[bool]
    error_message: Optional[str]

```

---

### 1.3 LangGraph Execution Diagram

```mermaid
graph TD
    A[Start: Ingest Review Item] --> B[Node 1: FetchQueueItem]
    B --> C[Node 2: RetrieveRefCrops]
    C --> D[Node 3: InvokeQwen25VL]
    D --> E[Node 4: ScoreDecisionGate]
    
    E -->|"vlm_match_score >= 0.85"| F[Node 5: CommitAttendanceOverrideNode]
    E -->|"0.50 <= vlm_match_score < 0.85"| G[Node 6: InterruptHITLGate]
    E -->|"vlm_match_score < 0.50"| H[Node 7: RejectMatchNode]
    
    G -->|"Call interrupt()"| I["PostgreSQL Checkpoint Saved: Awaiting Admin"]
    I -->|"Command resume=True"| F
    I -->|"Command resume=False"| H
    
    F --> J[End: Attendance Updated]
    H --> K[End: Match Rejected]

```

---

### 1.4 Tool Bindings & MCP Registry Specifications

* **`CropRetrieverTool`**: Fetches the 112×112 cropped face image from the local edge volume or S3 bucket (`s3://smartclass-crops/{date}/{review_id}.jpg`).
* **`EnrollmentStoreFetcher`**: Retrieves top-3 canonical enrolled face images for `student_id` from the enrollment store.
* **`VLMVisualCompareTool`**: Formats dual-image canvas prompts and executes zero-shot visual comparison on Triton Inference Server (Qwen2.5-VL-7B).
* **`DatabaseCommitTool`**: Updates `attendance_events` in PostgreSQL, writing `status='PRESENT'`, `verified_by='AGENT_VLM_JUDGE'`, and appending the VLM rationale.

---

### 1.5 Decision Logic & Human-in-the-Loop (HITL) Rules

Given a calculated visual similarity score $S_{\text{VLM}} \in [0.0, 1.0]$:

$$S_{\text{VLM}} = \text{Qwen2.5-VL}(\text{crop}_{\text{edge}}, \text{crops}_{\text{enrolled}})$$

* **Auto-Commit Rule:** If $S_{\text{VLM}} \ge 0.85$, set `verdict = "MATCH"`, `auto_committed = True`, and execute `CommitAttendanceOverrideNode`.
* **HITL Interrupt Rule:** If $0.50 \le S_{\text{VLM}} < 0.85$, set `verdict = "UNCERTAIN"` and invoke LangGraph `interrupt()`. The execution halts, persisting state to PostgreSQL `checkpoints`.
* **Auto-Reject Rule:** If $S_{\text{VLM}} < 0.50$, set `verdict = "MISMATCH"` and record a rejected event.

---

### 1.6 Failure Recovery & Fallback Strategies

* **Triton GPU Timeout:** If Qwen2.5-VL inference times out ($> 5.0\text{s}$), the agent catches `TritonInferenceError` and falls back to a CPU-based `FaRLRecognizer` ViT embedding comparison.
* **Missing Enrolled Image:** If reference crops are missing from S3, the state transitions to `verdict = "UNCERTAIN"` and automatically escalates to admin review with tag `MISSING_ENROLLMENT_DATA`.

---

## 2. Agent 2: LangGraph On-Duty (OD) & Leave Verification Agent

### 2.1 System Mission & Operational Impact

* **Target File:** `services/app/ai/agents/od_verifier.py`
* **Problem Solved:** On-Duty (OD) approval for student event participation, paper presentations, and sports meets previously required faculty and HODs to manually inspect uploaded PDF certificates and verify academic calendars.
* **Operational Impact:** Automates OD request verification end-to-end. Uses multimodal OCR (LayoutLMv3 / Qwen2.5-VL) to verify official institutional seals, signatures, event dates, and student roll numbers. Cross-references dates with the university academic calendar and checks departmental OD day caps before auto-approving requests.

---

### 2.2 Typed State Schema

```python
from typing import TypedDict, Literal, Optional, List

class ODVerificationState(TypedDict):
    od_request_id: int
    student_id: str
    document_url: str
    extracted_text: str
    extracted_dates: List[str]
    has_official_seal: bool
    has_signature: bool
    calendar_valid: bool
    od_days_remaining: int
    confidence_score: float
    status: Literal["APPROVED", "REJECTED", "MANUAL_REVIEW"]
    rejection_reason: Optional[str]
    audit_logged: bool

```

---

### 2.3 LangGraph Execution Diagram

```mermaid
graph TD
    A[Start: Ingest OD Request] --> B[Node 1: ExtractDocumentData]
    B --> C[Node 2: ValidateCalendarEvents]
    C --> D[Node 3: CheckStudentODCap]
    D --> E[Node 4: EvaluateApprovalConfidence]
    
    E -->|"confidence_score >= 0.90 & Cap OK"| F[Node 5: AutoApproveODRequest]
    E -->|"0.60 <= confidence_score < 0.90"| G[Node 6: EscalateToHODReview]
    E -->|"confidence_score < 0.60 or Cap Exceeded"| H[Node 7: RejectODRequest]
    
    G -->|"Call interrupt()"| I[Awaiting HOD Click on Dashboard]
    I -->|Approved| F
    I -->|Rejected| H
    
    F --> J[End: DB Updated & Student Notified]
    H --> K[End: Rejection Notification Sent]

```

---

### 2.4 Tool Bindings & MCP Registry Specifications

* **`PDFDocumentOCRTool`**: Wraps LayoutLMv3/Qwen2.5-VL to extract document text, detect circular university seals ($\text{conf} \ge 0.80$), and identify official signatures.
* **`AcademicCalendarTool`**: Queries the database to verify if `extracted_dates` align with valid non-examination instructional days.
* **`StudentODCapValidatorTool`**: Calculates used OD days in the current semester against the maximum limit (e.g., 10 days).
* **`ODAutoApproveTool`**: Executes `UPDATE od_requests SET status='APPROVED', auto_verified=TRUE` in PostgreSQL.

---

### 2.5 Decision Logic & Human-in-the-Loop (HITL) Rules

The composite approval score $C_{\text{OD}}$ is computed as:

$$C_{\text{OD}} = 0.40 \cdot S_{\text{seal}} + 0.30 \cdot S_{\text{signature}} + 0.20 \cdot I_{\text{calendar}} + 0.10 \cdot I_{\text{cap}}$$

* **Auto-Approval:** If $C_{\text{OD}} \ge 0.90$ AND $I_{\text{cap}} = 1$, automatically execute `AutoApproveODRequest`.
* **HITL Escalation:** If $0.60 \le C_{\text{OD}} < 0.90$ or unreadable OCR output occurs, route to HOD review via `interrupt()`.
* **Auto-Rejection:** If $C_{\text{OD}} < 0.60$ or student OD balance is exhausted ($I_{\text{cap}} = 0$), auto-reject with explicit reason.

---

### 2.6 Failure Recovery & Fallback Strategies

* **Unreadable / Corrupt File:** If OCR tool fails, catch `PDFSyntaxError` and assign `confidence_score = 0.0`, routing to `MANUAL_REVIEW` with tag `CORRUPT_DOCUMENT_UPLOAD`.
* **Database Deadlock:** DB operations utilize exponential backoff retry wrappers (`tenacity`) up to 3 attempts before raising a system alert.

---

## 3. Agent 3: Smart Substitute Faculty Dispatcher Agent

### 3.1 System Mission & Operational Impact

* **Target File:** `services/app/ai/agents/substitute_dispatcher.py`
* **Problem Solved:** Unplanned faculty absences cause unassigned classes, requiring administrative staff to perform manual timetable lookups and phone calls to find available replacement teachers.
* **Operational Impact:** Automates substitute faculty assignment. Uses Google OR-Tools Constraint Programming (CP-SAT Solver) to evaluate timetable availability, subject domain expertise, and weekly workload balance. Automatically assigns replacement faculty in the database and dispatches notifications via Email, SMS, and WhatsApp.

---

### 3.2 Typed State Schema

```python
from typing import TypedDict, Literal, Optional, List, Dict

class SubstituteDispatcherState(TypedDict):
    leave_request_id: int
    absent_faculty_id: str
    department_id: int
    affected_session_ids: List[str]
    candidate_faculty: List[Dict[str, Any]]
    selected_substitute_id: Optional[str]
    solver_status: Literal["OPTIMAL", "FEASIBLE", "INFEASIBLE"]
    notifications_sent: bool
    error_details: Optional[str]

```

---

### 3.3 LangGraph Execution Diagram

```mermaid
graph TD
    A[Start: Ingest Leave Event] --> B[Node 1: GetAffectedSessions]
    B --> C[Node 2: QueryFreeFaculty]
    C --> D[Node 3: RunORToolsSolver]
    D --> E[Node 4: EvaluateSolverOutput]
    
    E -->|solver_status in OPTIMAL, FEASIBLE| F[Node 5: AssignSubstituteInDB]
    E -->|solver_status == INFEASIBLE| G[Node 6: EscalateToHODManualOverride]
    
    F --> H[Node 7: DispatchMultiChannelAlerts]
    G -->|"Call interrupt()"| I[Awaiting HOD Manual Assignment]
    I -->|Substitute Selected| F
    
    H --> J["End: Schedule Updated & Alerts Sent"]

```

---

### 3.4 Tool Bindings & MCP Registry Specifications

* **`GetAffectedSessionsTool`**: Queries timetable database for all class periods assigned to `absent_faculty_id` on leave dates.
* **`ORToolsSolverTool`**: Formulates and solves the CP-SAT constraint problem evaluating candidate faculty availability and workload caps.
* **`DomainOverlapEvaluator`**: Ranks candidate teachers based on subject specialization similarity (e.g., Computer Networks teacher replacing Distributed Systems class).
* **`NotificationDispatcherTool`**: Sends structured notifications via Twilio (SMS/WhatsApp) and SMTP.

---

### 3.5 Decision Logic & Human-in-the-Loop (HITL) Rules

The OR-Tools CP-SAT solver evaluates hard and soft constraints:

$$\text{Maximize} \quad \sum_{f \in F} \left( w_1 \cdot \text{DomainOverlap}(f, s) - w_2 \cdot \text{WeeklyLoad}(f) \right)$$

* **Hard Constraint 1:** Candidate faculty $f$ must have `slot_status = FREE` during target period.
* **Hard Constraint 2:** Candidate faculty $f$ must not exceed daily teaching hour limits ($T \le 4\text{ hours}$).
* **Auto-Dispatch:** If solver status is `OPTIMAL` or `FEASIBLE`, commit assignment and dispatch alerts.
* **HITL Escalation:** If solver status is `INFEASIBLE` (all domain faculty busy), trigger `interrupt()` to prompt HOD for manual class merging or override.

---

### 3.6 Failure Recovery & Fallback Strategies

* **Notification Delivery Failure:** If Twilio API fails, fallback to secondary SMTP email gateway without failing DB transaction.
* **Solver Timeout:** CP-SAT solver search time is capped at $3.0\text{s}$. If exceeded, solver falls back to greedy heuristic selection based on domain overlap.

---

## 4. Agent 4: LangGraph Attendance Audit & Dispute Resolution Agent

### 4.1 System Mission & Operational Impact

* **Target File:** `services/app/ai/agents/dispute_resolver.py`
* **Problem Solved:** Students frequently file attendance disputes claiming they were present in a lecture hall but marked absent due to edge detection or network dropouts. Resolving disputes required manual camera log reviews by administrators.
* **Operational Impact:** Automates dispute audits end-to-end. Retrieves historical video frame buffers for the target room and period, re-runs AdaFace recognition, generates SHAP feature attribution heatmaps, and automatically updates the database if identity match is verified.

---

### 4.2 Typed State Schema

```python
from typing import TypedDict, Literal, Optional, List

class DisputeResolutionState(TypedDict):
    dispute_id: str
    student_id: str
    session_id: str
    claimed_timestamp: str
    frame_crops: List[str]
    adaface_embeddings: List[List[float]]
    similarity_score: float
    shap_heatmap_url: Optional[str]
    resolution: Literal["UPDATED_PRESENT", "REJECTED_ABSENT", "ESCALATED"]
    audit_reason: str

```

---

### 4.3 LangGraph Execution Diagram

```mermaid
graph TD
    A[Start: Student Dispute Filed] --> B[Node 1: RetrieveRTSPFrameCrops]
    B --> C[Node 2: RunAdaFaceReInference]
    C --> D[Node 3: ComputeCosineSimilarity]
    D --> E[Node 4: EvaluateEvidenceGate]
    
    E -->|"similarity_score >= 0.80"| F[Node 5: AutoUpdateAttendancePresent]
    E -->|"0.65 <= similarity_score < 0.80"| G[Node 6: GenerateSHAPProofAndInterrupt]
    E -->|"similarity_score < 0.65"| H[Node 7: AutoRejectDispute]
    
    G -->|"Call interrupt()"| I[Dashboard Inspection with SHAP Heatmap]
    I -->|Admin Confirms Present| F
    I -->|Admin Rejects| H
    
    F --> J[End: Attendance Record Updated]
    H --> K[End: Dispute Formally Closed]

```

---

### 4.4 Tool Bindings & MCP Registry Specifications

* **`RTSPFrameBufferRetrieverTool`**: Pulls raw background video frame crops from S3 or local edge storage for room and time window $[t - 5\text{min}, t + 5\text{min}]$.
* **`AdaFaceReInferenceTool`**: Runs AdaFace IR-100 model on extracted crops to produce 512-D L2-normalized vectors.
* **`SHAPAttributionVisualizerTool`**: Generates visual explanation maps highlighting facial features that contributed to identity verification.
* **`PostgresOverrideTool`**: Executes attendance status update with full audit logging.

---

### 4.5 Decision Logic & Human-in-the-Loop (HITL) Rules

Given feature embedding $e_{\text{crop}}$ and enrolled reference centroid $e_{\text{ref}}$:

$$\text{Sim}(e_{\text{crop}}, e_{\text{ref}}) = \frac{e_{\text{crop}} \cdot e_{\text{ref}}}{\Vert{}e_{\text{crop}}\Vert{}_2 \Vert{}e_{\text{ref}}\Vert{}_2}$$

* **Auto-Resolution (Present):** If $\text{Sim} \ge 0.80$, update status to `PRESENT` and attach visual proof.
* **HITL Escalation:** If $0.65 \le \text{Sim} < 0.80$, generate SHAP visual heatmap, set `resolution = "ESCALATED"`, and trigger `interrupt()`.
* **Auto-Rejection (Absent):** If $\text{Sim} < 0.65$, reject dispute and notify student with similarity score explanation.

---

### 4.6 Failure Recovery & Fallback Strategies

* **Missing Frame Buffer:** If RTSP video buffer was pruned, catch `StorageNotFoundError` and assign status `ESCALATED` with tag `NO_FRAME_BUFFER_AVAILABLE`.
* **Database Failure:** Transactional wrap ensures attendance overrides roll back cleanly if audit logging fails.

---

## 5. Agent 5: DPDP Act 2023 Compliance & Erasure Agent

### 5.1 System Mission & Operational Impact

* **Target File:** `services/app/ai/agents/dpdp_erasure.py`
* **Problem Solved:** India's Digital Personal Data Protection (DPDP) Act 2023 requires institutions to support "Right-to-Erasure" requests. Deleting student data manually across relational databases, vector indices, Redis caches, and S3 media stores risks partial deletions and compliance violations.
* **Operational Impact:** Coordinates atomic data erasure across all four persistence stores with transactional rollback protection and cryptographic audit logging.

---

### 5.2 Typed State Schema

```python
from typing import TypedDict, Literal, Optional, List

class DPDPComplianceState(TypedDict):
    erasure_request_id: str
    student_id: str
    superadmin_id: str
    stages_completed: List[str]
    postgres_purged: bool
    vector_purged: bool
    s3_photos_deleted: bool
    redis_purged: bool
    status: Literal["SUCCESS", "FAILED_ROLLED_BACK"]
    rollback_reason: Optional[str]

```

---

### 5.3 LangGraph Execution Diagram

```mermaid
graph TD
    A[Start: DPDP Erasure Request] --> B[Node 1: ValidateSuperadminRole]
    B --> C[Node 2: LockStudentRecord]
    C --> D[Node 3: PurgePostgresData]
    D --> E[Node 4: PurgeVectorStoreEmbeddings]
    E --> F[Node 5: DeleteS3MediaObjects]
    F --> G[Node 6: FlushRedisCacheKeys]
    G --> H[Node 7: VerifyZeroResidualData]
    
    H -->|Verification Passed| I[Node 8: WriteAuditLogAndComplete]
    H -->|Verification Failed| J[Node 9: ExecuteCompensatingRollback]
    
    I --> K[End: DPDP Compliance Certificate Issued]
    J --> L[End: Transaction Rolled Back & Alert Raised]

```

---

### 5.4 Tool Bindings & MCP Registry Specifications

* **`PostgresErasureTool`**: Executes transactional deletion across `students`, `attendance_events`, `od_requests`, and `voice_embeddings` tables.
* **`MilvusVectorErasureTool`**: Calls vector database deletion API (`faiss_erase` or `milvus.delete(expr="student_id == '...'")`).
* **`S3StoragePurger`**: Deletes student enrollment images, photo variants, and frame crops from S3 buckets.
* **`RedisCacheEvictor`**: Removes cached student vectors and query results from Redis memory.

---

### 5.5 Decision Logic & Human-in-the-Loop (HITL) Rules

* **Strict Role Check:** Requires explicit claims check:

$$\text{UserRole} == \text{SUPERADMIN}$$



If user is not superadmin, raise `PermissionError` immediately.
* **Verification Gate:** After executing all deletion steps, Node 7 queries all 4 data stores for `student_id`.
* If residual count $R = 0$, finalize transaction and issue compliance certificate.
* If residual count $R > 0$, trigger `ExecuteCompensatingRollback`.



---

### 5.6 Failure Recovery & Fallback Strategies

* **Compensating Transactions:** If S3 object deletion fails after PostgreSQL records were purged, the agent executes compensating restoration from intermediate backup snapshots.
* **Idempotency:** Every deletion tool operation is fully idempotent—re-running the graph after partial failure skips already-purged stores.

---

## 6. Agent 6: Autonomous Self-Healing Edge Agent Daemon

### 6.1 System Mission & Operational Impact

* **Target File:** `src/core/edge_daemon.py`
* **Problem Solved:** Edge nodes deployed across campus classrooms occasionally experience RTSP camera stream freezes, local SQLite WAL queue corruption, or vector index drift, requiring physical technician visits.
* **Operational Impact:** Runs as a lightweight local daemon process on edge hardware (NVIDIA Jetson / Raspberry Pi 5). Continuously monitors stream health, auto-recovers frozen capture threads, repairs local SQLite event queues, and pulls incremental vector delta patches over Redis Pub/Sub without manual intervention.

---

### 6.2 Typed State Schema

```python
from typing import TypedDict, Literal, Optional, Dict, Any

class EdgeDaemonState(TypedDict):
    node_id: str
    rtsp_stream_status: Dict[str, str]
    dropped_frame_ratio: float
    sqlite_queue_healthy: bool
    faiss_version_delta: int
    system_load_avg: float
    actions_taken: List[str]
    daemon_status: Literal["HEALTHY", "HEALED", "CRITICAL_ALERT"]

```

---

### 6.3 LangGraph Execution Diagram

```mermaid
graph TD
    A[Start: Edge Health Check Loop] --> B[Node 1: MonitorRTSPStreams]
    B --> C[Node 2: InspectSQLiteQueueHealth]
    C --> D[Node 3: CheckVectorDeltaSync]
    D --> E[Node 4: EvaluateSystemState]
    
    E -->|"Stream Frozen / Frame Drop > 0.25"| F[Node 5: RestartRTSPCaptureThread]
    E -->|SQLite Queue Corrupted| G[Node 6: RepairSQLiteWALIndex]
    E -->|FAISS Index Outdated| H[Node 7: ApplyRedisVectorDeltaPatch]
    E -->|All Components Healthy| I[Node 8: RecordHealthTelemetry]
    
    F --> J[Node 9: VerifySelfHealingStatus]
    G --> J
    H --> J
    
    J --> K[End: Edge Node Healthy]

```

---

### 6.4 Tool Bindings & MCP Registry Specifications

* **`RTSPStreamHealthCheckTool`**: Checks RTSP stream FPS and detects frozen frame buffers ($\text{FPS} = 0$ for $> 10\text{s}$).
* **`SystemctlRestartTool`**: Restarts edge vision container services via Docker daemon or systemd sockets.
* **`SQLiteQueueRepairTool`**: Executes `PRAGMA quick_check` and rebuilds corrupted SQLite WAL index files.
* **`RedisDeltaSyncTool`**: Pulls incremental vector patches from Redis Pub/Sub (`redis_delta_channel`) to update local edge vector files without full bundle re-downloads.

---

### 6.5 Decision Logic & Human-in-the-Loop (HITL) Rules

* **Stream Recovery Rule:** If dropped frame ratio exceeds threshold:

$$\text{Ratio}_{\text{dropped}} = \frac{\text{Frames}_{\text{dropped}}}{\text{Frames}_{\text{ingested}}} > 0.25$$



Automatically restart capture process.
* **Critical Escalation:** If stream restart attempts fail 3 times consecutively, issue high-priority alert tag `HARDWARE_CAMERA_OFFLINE` to cloud central dashboard.

---

### 6.6 Failure Recovery & Fallback Strategies

* **Local Offline Queue:** If cloud network connectivity drops, the daemon automatically routes event payloads to the local SQLite event queue, buffering records until network recovery.
* **Watchdog Supervision:** A system hardware watchdog monitors the edge daemon process, triggering system reboot if daemon hangs.

---

## 7. Agent 7: Student & Parent RAG Conversational Assistant Agent

### 7.1 System Mission & Operational Impact

* **Target File:** `services/app/ai/agents/student_rag.py`
* **Problem Solved:** Front-desk administrative staff spend significant time answering routine student and parent inquiries regarding attendance percentages, condonation rules, timetable schedules, and exam eligibility.
* **Operational Impact:** Deploys a conversational AI assistant on the student web portal. Integrates `pgvector` semantic retrieval over academic regulations (R22 regulation manual) and student context databases to deliver accurate, policy-grounded answers while enforcing strict PII masking.

---

### 7.2 Typed State Schema

```python
from typing import TypedDict, Optional, List, Dict

class StudentRAGState(TypedDict):
    user_id: str
    role: str
    query_text: str
    sanitized_query: str
    retrieved_policy_chunks: List[str]
    student_context: Dict[str, Any]
    generated_answer: str
    faithfulness_score: float
    pii_map: Dict[str, str]
    error_message: Optional[str]

```

---

### 7.3 LangGraph Execution Diagram

```mermaid
graph TD
    A[Start: Ingest Student Query] --> B[Node 1: RedactPIIInput]
    B --> C[Node 2: RetrievePolicyChunksPgVector]
    C --> D[Node 3: FetchStudentAttendanceContext]
    D --> E[Node 4: SynthesizeGroundedAnswer]
    E --> F[Node 5: UnmaskPIIOutput]
    F --> G[Node 6: EvaluateFaithfulnessScore]
    
    G -->|"faithfulness_score >= 0.45"| H[Node 7: OutputAnswerToUser]
    G -->|"faithfulness_score < 0.45"| I[Node 8: FallbackToPolicyCitation]
    
    H --> J[End: Conversation Streamed]
    I --> J

```

---

### 7.4 Tool Bindings & MCP Registry Specifications

* **`PIIGuardrailSanitizerTool`**: Performs bi-directional masking of student roll numbers, phone numbers, and email addresses.
* **`PolicyVectorSearchTool`**: Executes vector similarity search (`pgvector`) over embedded university regulation documents.
* **`StudentAttendanceContextTool`**: Retrieves real-time student attendance percentages, condonation status, and subject breakdown from PostgreSQL.

---

### 7.5 Decision Logic & Human-in-the-Loop (HITL) Rules

* **Context Grounding Check:** Calculates response faithfulness score $S_{\text{faithfulness}}$ against retrieved context:

$$S_{\text{faithfulness}} = \frac{\vert{}W_{\text{answer}} \cap W_{\text{context}}\vert{}}{\vert{}W_{\text{answer}}\vert{}}$$

* **Grounded Output Rule:** If $S_{\text{faithfulness}} \ge 0.45$, deliver synthesized response.
* **Hallucination Fallback:** If $S_{\text{faithfulness}} < 0.45$, replace synthesized text with raw policy citations and redirect student to faculty advisor.

---

### 7.6 Failure Recovery & Fallback Strategies

* **Empty Context Retrieval:** If vector search yields no relevant chunks ($\text{Sim} < 0.50$), agent responds: *"I could not find an explicit regulation matching your query. Please consult the Dean's Office handbook."*
* **Context Database Timeout:** Falls back to static policy documents if real-time attendance database queries time out.

---

## Agent Specification Summary Matrix

| Agent Name | Primary Framework | Key Target Models | Primary Tool Bindings | HITL Trigger Threshold |
| --- | --- | --- | --- | --- |
| **Agent 1: VLM Judge** | LangGraph State Graph | Qwen2.5-VL-7B / Florence-2 | `VLMVisualCompareTool`, `DatabaseCommitTool` | $0.50 \le S_{\text{VLM}} < 0.85$ |
| **Agent 2: OD Verifier** | LangGraph State Graph | LayoutLMv3 / Qwen2.5-VL | `PDFDocumentOCRTool`, `AcademicCalendarTool` | $0.60 \le C_{\text{OD}} < 0.90$ |
| **Agent 3: Substitute Dispatcher** | OR-Tools + LangGraph | Google OR-Tools CP-SAT | `ORToolsSolverTool`, `NotificationDispatcherTool` | Solver Status == `INFEASIBLE` |
| **Agent 4: Dispute Resolver** | LangGraph State Graph | AdaFace IR-100 / SHAP | `AdaFaceReInferenceTool`, `SHAPVisualizer` | $0.65 \le \text{Sim} < 0.80$ |
| **Agent 5: DPDP Erasure** | Transactional Graph | Relational / Vector APIs | `PostgresErasureTool`, `MilvusPurgerTool` | Mandatory Superadmin Check |
| **Agent 6: Edge Daemon** | Local Python Daemon | Ollama / Qwen2.5-Coder | `RTSPStreamHealthCheckTool`, `SystemctlRestartTool` | Frame Drop $> 0.25$ / 3x Restart Failures |
| **Agent 7: Student RAG** | LangGraph + pgvector | Qwen2.5 / GPT-4o-mini | `PolicyVectorSearchTool`, `PIISanitizer` | $S_{\text{faithfulness}} < 0.45$ |

---

*End of Part 2. Proceed to Part 3: Developer Implementation Handbook & Codebase Extension Guide.*