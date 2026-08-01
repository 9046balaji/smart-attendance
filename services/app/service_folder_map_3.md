# Repository Map — AI Agent Modules & Enrollment Services

> **Part 3 of 3** — This file documents all modules under `services/app/ai/` (including all agent tool subdirectories) and enrollment service components (`services/app/services/enrollment/`).
> See `service_folder_map.md` for core configuration, data models, workers, utility modules, and core attendance, FAISS, reporting, and timetable service components.
> See `service_folder_map_2.md` for all API router modules (`services/app/api/routers/`).

---

## 📂 services/enrollment/

### 📍 `services/app/services/enrollment/database.py`
* **Functionality:** Scoped database re-export module for enrollment subcomponents. Re-exports `async_session_factory`, `engine`, and `get_db` from `app.core.database`.
* **Key Dependencies:** `app.core.database`
* **Exports:** `async_session_factory`, `engine`, `get_db`

### 📍 `services/app/services/enrollment/enrollment.py`
* **Functionality:** Core student enrollment and data pipeline module (SmartClass v2.1). Handles bulk student imports from XLSX/CSV files (AIML Attendance Report format), photo upload and face-embedding extraction via MobileFaceNet, incremental FAISS index updates via `add_with_ids`, encrypted artifact storage (`crypto.encrypt_file`), and Redis pub/sub update notifications.
* **Key Dependencies:** `cv2`, `faiss`, `numpy`, `pandas`, `openpyxl`, `sqlalchemy`, `app.core.crypto`, `app.core.runtime`, `app.services.enrollment.face_augmentation`
* **Functions:**
  * `parse_student_xlsx(file_bytes) -> tuple[list[StudentImport], list[str]]`: Parses AIML Attendance Report XLSX into student records with column alias resolution.
  * `parse_student_csv(file_bytes) -> tuple[list[StudentImport], list[str]]`: Parses student records from CSV files.
  * `bulk_upsert_students(db, students) -> dict`: Upserts student rows into database; returns inserted/updated counts.
  * `process_face_enrollment(db, student_id, image_bytes) -> FaceEnrollResponse`: Single-photo enrollment (decode → align → embedding → FAISS update → Redis pub/sub).
  * `process_face_enrollment_multi(db, student_id, images) -> FaceEnrollResponse`: Multi-photo enrollment computing quality-weighted embedding centroid.

### 📍 `services/app/services/enrollment/face_augmentation.py`
* **Functionality:** Face augmentation and embedding aggregation utilities for enrollment fallback. Generates conservative pose, brightness, blur, flip, and noise variants from single aligned face crops when multi-photo capture is incomplete. Computes quality-weighted centroid embeddings from multiple face vectors.
* **Key Dependencies:** `cv2`, `numpy`
* **Functions:**
  * `generate_enrollment_fallback_variants(aligned_face, needed, random_seed) -> list[np.ndarray]`: Generates up to 7 augmentation variants (±8° rotation, scale adjustment, blur, horizontal flip, Gaussian noise).
  * `compute_quality_weighted_embedding(embeddings) -> np.ndarray`: Calculates cosine-similarity-weighted embedding centroid with L2 normalization.

### 📍 `services/app/services/enrollment/students_v2.py`
* **Functionality:** V2 student enrollment and management service. Handles bulk student record imports from XLSX files, V2 face photo enrollment with JSONB and BYTEA encoding storage, EXIF orientation decoding, and paginated student queries.
* **Key Dependencies:** `sqlalchemy`, `PIL`, `openpyxl`, `numpy`, `asyncio`, `cv2`, `logging`
* **Functions:**
  * `parse_student_import_xlsx(...)`: Parses student data from XLSX files with header alias mapping.
  * `bulk_import_students_v2(...)`: Performs database upsert of student records.
  * `face_enroll_student_v2(...)`: Extracts face embedding and saves both JSONB vector and BYTEA representations.
  * `list_students_v2(...)`: Queries paginated student records with department, year, section, and search filters.

---

## 📂 ai/ (root)

### 📍 `services/app/ai/audit.py`, `callbacks.py`, `jobs.py`, `tool_registry.py`
* **Functionality:** Backward-compatible shim layers re-exporting modules from their new modular directories (`app.ai.utils` and `app.ai.agent`).

### 📍 `services/app/ai/agent/memory.py`
* **Functionality:** Smolagents execution step callback manager. Intercepts intermediate agent turns and logs trace metrics to the database.
* **Functions:**
  * `create_agent_step_callback(job_id, db_url, agent_name) -> Callable`: Configures and returns a custom step callback.
  * `dispose_sync_engine()`: Releases the cached synchronous DB connection pool.

### 📍 `services/app/ai/agent/state.py`
* **Functionality:** DB-backed persistent task lifecycle manager for the `agent_jobs` PostgreSQL table.
* **Functions:**
  * `create_job(...)`, `mark_running(...)`, `mark_completed(...)`, `mark_failed(...)`, `mark_cancelled(...)`, `reap_timed_out_jobs(...)`, `get_job(...)`, `list_jobs_for_user(...)`

### 📍 `services/app/ai/agent/executor.py`
* **Functionality:** Decoupled agent orchestration engine with wall-clock timeout wrapper, agent factories, unified generic threadpool worker, and centralized FAISS job executor.
* **Functions:**
  * `_run_agent_with_timeout(agent, prompt, timeout_seconds)`: Hard wall-clock timeout on agent.run().
  * `_create_enrollment_agent(...)`, `_create_diagnostics_agent(...)`, `_create_quality_agent(...)`: Agent factory functions.
  * `_run_generic_task(job_id, prompt, db_url, agent_factory, agent_name)`: Unified threadpool worker.
  * `run_enrollment_task(...)`, `run_diagnostics_task(...)`, `run_faiss_task(...)`: Convenience wrappers.

### 📍 `services/app/ai/agent/scheduler.py`
* **Functionality:** Background reaper scheduler. Periodically scans `agent_jobs` for timed-out RUNNING/QUEUED jobs and marks them FAILED.
* **Functions:**
  * `start_reaper_loop(interval_seconds)`: Async coroutine for FastAPI lifespan.

### 📍 `services/app/ai/agent/recovery.py`
* **Functionality:** Startup orphan detection. Marks all RUNNING/QUEUED jobs as FAILED on server restart.
* **Functions:**
  * `recover_orphaned_jobs(db) -> int`: One-shot cleanup routine.

### 📍 `services/app/ai/prompts/agent_prompts.py`
* **Functionality:** Composed prompt engineering registry. Builds agent instructions from system guidelines + guardrails + domain-specific prompts.
* **Constants:** `ENROLLMENT_AGENT_INSTRUCTIONS`, `DIAGNOSTICS_AGENT_INSTRUCTIONS`, `PHOTO_QUALITY_AGENT_INSTRUCTIONS`

### 📍 `services/app/ai/prompts/system_prompts.py`
* **Functionality:** Base behavioral guidelines and safety constraints shared across all agents.
* **Constants:** `BASE_SYSTEM_GUIDELINES`, `FORMATTING_INSTRUCTIONS`, `AGENT_GUARDRAILS`

### 📍 `services/app/ai/models/llm_client.py`
* **Functionality:** Unified LLM model client factory with `RetryableModel` wrapper providing exponential backoff on transient API failures (429/503).
* **Classes:**
  * `RetryableModel`: Transparent retry wrapper around any smolagents Model.
* **Functions:**
  * `get_llm_model(model_provider, api_key, is_vision)`: Generates retry-wrapped backend model bindings.

### 📍 `services/app/ai/models/embeddings.py`
* **Functionality:** ONNX-backed MobileFaceNet embedding client wrapping input preprocessing and session execution.
* **Classes:**
  * `MobileFaceNetClient`: Extractor client exposing `setup()` and `extract(aligned_face_path, normalize)`.

### 📍 `services/app/ai/utils/audit.py`
* **Functionality:** Compliance audit trail writer. Persists sanitized args and logs.
* **Functions:**
  * `write_audit_log(...)`: Async helper writing audit logs.

### 📍 `services/app/ai/utils/tool_registry.py`
* **Functionality:** RBAC registry and feature-flag validation checks.
* **Functions:**
  * `check_tool_permission(tool_name, user_role)`: Validates execution permissions.
  * `list_tools_for_role(user_role)`: Returns active tools.

### 📍 `services/app/ai/utils/validators.py`
* **Functionality:** Tool-level path traversal guard and input sanitization. Prevents LLM-supplied paths from escaping the data directory sandbox.
* **Functions:**
  * `validate_safe_path(path_str, context) -> Path`: Resolves and validates filesystem paths.
  * `sanitize_string_input(value, max_length) -> str`: Strips null bytes and truncates.

### 📍 `services/app/ai/utils/sanitizer.py`
* **Functionality:** Agent output sanitizer and structured verdict parser.
* **Functions:**
  * `sanitize_agent_output(text, max_length) -> str`: Strips HTML/JS injection from LLM output.
  * `parse_verdict(agent_output) -> str`: Extracts ACCEPTED/REJECTED/NEEDS IMPROVEMENT/INCONCLUSIVE using strict regex.

### 📍 `services/app/ai/tools/__init__.py`
* **Functionality:** Centralized tool export module. Imports all 35+ agent Tool classes from their submodules and re-exports them via `__all__`, enabling cross-tool imports like `from app.ai.tools import UpdateFAISSIndexTool`.
* **Exports:** All tool classes from face, FAISS lifecycle, FAISS backend, enrollment, reporting, quality, and ops submodules.

---

## 📦 smartclass_common/ (compatibility shim)

### 📍 `services/smartclass_common/__init__.py`
* **Functionality:** Package marker and documentation for the `smartclass_common` compatibility shim.

### 📍 `services/smartclass_common/faiss_search.py`
* **Functionality:** Provides the `FAISSIndex` wrapper class used throughout `app/ai/tools/`. Wraps FAISS IndexFlatIP with a JSON student map, per-student `.npy` embedding loading, AES-256-GCM encryption support, cross-process file locking via `_GLOBAL_WRITE_LOCK`, and atomic file writes. Replaces the missing `smartclass_common` external package.
* **Key Dependencies:** `faiss`, `numpy`, `app.core.crypto`
* **Constants:** `KEY_LOCATIONS` — list of filesystem paths to check for AES-256 encryption keys.
* **Classes:**
  * `FAISSIndex`: FAISS index wrapper with methods: `get_info()`, `add_student()`, `remove_student()`, `search()`, `save()`.
* **Functions:** `get_api_client()` — N/A in this module (see api_client.py)

### 📍 `services/smartclass_common/api_client.py`
* **Functionality:** HTTP client for internal API calls from agent tools back to the central API. Reads base URL from `INTERNAL_API_URL` env var.
* **Classes:**
  * `SmartClassAPIClient`: Synchronous HTTP client wrapping `requests.Session`. Methods: `health_check()`, `get_faiss_bundle()`, `upload_faiss_bundle()`, `get_system_status()`, `get_students()`.
* **Functions:** `get_api_client() -> SmartClassAPIClient` — Returns shared singleton client instance.

---

## 📂 ai/tools/enrollment/

### 📍 `services/app/ai/tools/enrollment/csv_importer.py`
* **Functionality:** Bulk student CSV import engine. Provides `StudentRecord` and `ImportResult` dataclasses and `CSVImporter` class for column validation, duplicate detection, field normalization, and dry-run imports.
* **Key Dependencies:** `csv`, `json`, `dataclasses`, `datetime`
* **Classes:**
  * `StudentRecord`: Dataclass storing parsed student record fields.
  * `ImportResult`: Dataclass summarizing import metrics and valid student objects.
  * `CSVImporter`: Main parser for CSV file validation and student row parsing.

### 📍 `services/app/ai/tools/enrollment/enrollment_pipeline.py`
* **Functionality:** Core enrollment orchestration pipeline. Defines `EnrollmentPipeline` — multi-stage processor managing photo upload → quality assessment → face alignment → embedding extraction → FAISS index update for single and batch enrollments.
* **Key Dependencies:** `PIL`, `cv2`, `numpy`, `app.ai.tools.reporting.quality_tools`
* **Classes:**
  * `EnrollmentResult`: Dataclass tracking per-student enrollment pipeline outcome.
  * `QualityCheckResult`: Dataclass holding quality test scores and issues.
  * `EnrollmentPipeline`: Orchestrates multi-stage student enrollment workflow.

### 📍 `services/app/ai/tools/enrollment/tools_enrollment.py`
* **Functionality:** smolagents `Tool` implementations for student enrollment operations.
* **Key Dependencies:** `smolagents`, `csv`, `json`, `os`, `app.ai.tools.face.tools_face`
* **Tool Classes:**
  * `ImportCSVTool` (`import_csv`): Parses and validates student import CSV files.
  * `BatchEnrollStudentsTool` (`batch_enroll_students`): Executes bulk enrollment across a section of students.

---

## 📂 ai/tools/face/

### 📍 `services/app/ai/tools/face/face_processor.py`
* **Functionality:** Face image alignment, augmentation, and embedding extraction engine. Implements `FaceAligner` for 5-point landmark canonical alignment to 112×112 using SCRFD (or Haar fallback), `FaceAugmentor` for generating pose variants, and `EmbeddingExtractor` for MobileFaceNet 512-D vector extraction.
* **Key Dependencies:** `cv2`, `numpy`, `os`, `detector.SCRFDDetector` (optional)
* **Classes:**
  * `FaceAligner`: Aligns faces to 112×112 standard crop using 5 canonical facial landmarks.
  * `FaceAugmentor`: Produces augmented face variants to enhance recognition robustness.
  * `EmbeddingExtractor`: Extracts 512-D L2-normalized face embeddings using MobileFaceNet ONNX model.

### 📍 `services/app/ai/tools/face/faiss_backend_tools.py`
* **Functionality:** smolagents `Tool` classes for synchronizing local FAISS vector indices with the central backend API.
* **Key Dependencies:** `smolagents`, `smartclass_common.api_client`, `json`, `os`
* **Tool Classes:**
  * `SyncFromBackendTool` (`sync_from_backend`): Downloads FAISS bundles for a section from backend.
  * `SyncToBackendTool` (`sync_to_backend`): Uploads FAISS bundles to backend.
  * `BackendStatusTool` (`backend_status`): Checks backend API health status.
  * `ListStudentsTool` (`list_students_backend`): Fetches student lists from central backend.

### 📍 `services/app/ai/tools/face/faiss_tools.py`
* **Functionality:** smolagents `Tool` implementations for FAISS vector index management and DPDP compliance.
* **Key Dependencies:** `smolagents`, `numpy`, `json`, `smartclass_common.faiss_search.FAISSIndex`
* **Tool Classes:**
  * `IndexInfoTool` (`get_index_info`): Inspects FAISS index metadata, vector count, dimension, and encryption status.
  * `ValidateIndexTool` (`validate_index`): Validates vector dimensions and student record mappings.
  * `EraseStudentTool` (`erase_student`): Implements DPDP Right-to-Erasure by deleting student face vectors.
  * `ErasureStatusTool` (`erasure_status`): Verifies erasure status of a student's embeddings.
  * `RebuildIndexTool` (`rebuild_index`): Rebuilds FAISS index from stored database embeddings.

### 📍 `services/app/ai/tools/face/tools_face.py`
* **Functionality:** smolagents `Tool` subclasses covering individual steps of the face processing workflow.
* **Key Dependencies:** `smolagents`, `PIL`, `numpy`, `hashlib`, `json`
* **Tool Classes:**
  * `UploadPhotoTool` (`upload_photo`): Validates and processes uploaded student enrollment photos.
  * `DetectEnrollmentFaceTool` (`detect_enrollment_face`): Detects face presence and crops face region.
  * `AssessPhotoQualityTool` (`assess_photo_quality`): Evaluates overall photo quality across 6 diagnostic criteria.
  * `AlignFaceTool` (`align_face`): Aligns face crop to canonical 112×112 pose.
  * `ExtractEmbeddingTool` (`extract_embedding`): Extracts 512-D face embedding vector.
  * `GenerateAugmentationsTool` (`generate_augmentations`): Creates pose/lighting/blur augmentation variants.
  * `UpdateFAISSIndexTool` (`update_faiss_index`): Adds student embeddings into FAISS index.

---

## 📂 ai/tools/ops/

### 📍 `services/app/ai/tools/ops/cicd_pipeline.py`
* **Functionality:** smolagents `Tool` for managing GitHub Actions CI/CD pipeline workflows and inspecting published GHCR Docker tags. Enforces explicit confirmation for build triggers.
* **Key Dependencies:** `smolagents`, `os`, `subprocess`
* **Tool Classes:**
  * `CICDPipelineTool` (`cicd_pipeline`): Actions — `status`, `config`, `images`, `trigger_info`, `trigger_build`.

### 📍 `services/app/ai/tools/ops/database.py`
* **Functionality:** smolagents `Tool` managing PostgreSQL database migrations via Alembic command invocation.
* **Key Dependencies:** `smolagents`, `os`, `subprocess`
* **Tool Classes:**
  * `DatabaseMigrationTool` (`database_migration`): Executes `alembic` commands (`current`, `history`, `upgrade`, `downgrade`, `heads`, `branches`, `revision`).

### 📍 `services/app/ai/tools/ops/docker_compose.py`
* **Functionality:** smolagents `Tool` for managing the SmartClass Docker Compose container stack (`redis`, `postgres`, `api`, `api_worker`, `edge`, `frontend`, `prometheus`).
* **Key Dependencies:** `smolagents`, `os`, `subprocess`
* **Tool Classes:**
  * `DockerComposeTool` (`docker_compose`): Executes allowed compose actions (`up`, `down`, `restart`, `ps`, `logs`, `build`, `pull`, `exec`, `top`, `config`) while preventing volume purging.

### 📍 `services/app/ai/tools/ops/edge_deployment.py`
* **Functionality:** smolagents `Tool` for managing edge node deployment bundles and node registration.
* **Key Dependencies:** `smolagents`, `os`, `subprocess`
* **Tool Classes:**
  * `EdgeDeploymentTool` (`edge_deployment`): Actions — `create_bundle`, `list_bundles`, `deploy_status`, `register_node`, `bundle_info`.

### 📍 `services/app/ai/tools/ops/edge_metrics.py`
* **Functionality:** smolagents `Tool` querying Prometheus `/metrics` endpoints on edge nodes to retrieve real-time CPU temperature, FPS, and face recognition latency.
* **Key Dependencies:** `smolagents`, `httpx`
* **Tool Classes:**
  * `EdgeNodeMetricsTool` (`edge_node_metrics`): Fetches real-time metrics from target edge node device.

### 📍 `services/app/ai/tools/ops/environment.py`
* **Functionality:** smolagents `Tool` for validating `.env` configuration files across development, production, and edge environments without exposing sensitive secret values.
* **Key Dependencies:** `smolagents`, `os`
* **Tool Classes:**
  * `EnvironmentConfigTool` (`environment_config`): Actions — `validate`, `template`, `show`, `check_missing`.

### 📍 `services/app/ai/tools/ops/health_check.py`
* **Functionality:** smolagents `Tool` for running service health checks across system components (API, Edge node, Redis, PostgreSQL, Prometheus, Frontend).
* **Key Dependencies:** `smolagents`, `subprocess`
* **Tool Classes:**
  * `HealthCheckTool` (`health_check`): Probes service ports and HTTP health endpoints.

### 📍 `services/app/ai/tools/ops/prometheus.py`
* **Functionality:** smolagents `Tool` for executing PromQL queries against Prometheus to monitor system metrics and firing alerts.
* **Key Dependencies:** `smolagents`, `requests`
* **Tool Classes:**
  * `PrometheusQueryTool` (`prometheus_query`): Executes instant, range, alert, or target queries.

### 📍 `services/app/ai/tools/ops/troubleshooting.py`
* **Functionality:** smolagents `Tool` providing diagnostic troubleshooting workflows and resolution steps for common deployment failure modes.
* **Key Dependencies:** `smolagents`, `os`, `subprocess`
* **Tool Classes:**
  * `TroubleshootingTool` (`troubleshoot`): Preset diagnoses for `api_crash`, `redis_connection`, `blank_page`, `oom`, `high_latency`, `edge_unreachable`, and `migration_failed`.

---

## 📂 ai/tools/reporting/

### 📍 `services/app/ai/tools/reporting/quality_tools.py`
* **Functionality:** Six smolagents `Tool` implementations for student photo quality verification.
* **Key Dependencies:** `smolagents`, `numpy`, `PIL`, `cv2`
* **Tool Classes:**
  * `FaceDetectionTool` (`detect_faces`): Detects faces and checks min face size.
  * `BlurDetectionTool` (`check_blur`): Laplacian variance blur detection.
  * `BrightnessCheckTool` (`check_lighting`): HSV brightness mean check.
  * `PoseEstimationTool` (`check_pose`): Eye alignment and frontal pose check.
  * `OcclusionCheckTool` (`check_occlusion`): Uniformity test detecting face occlusions.
  * `ImageResolutionTool` (`check_resolution`): Validates image dimensions.

### 📍 `services/app/ai/tools/reporting/tools_reporting.py`
* **Functionality:** smolagents `Tool` for querying enrollment statistics from FAISS index and student map JSON.
* **Key Dependencies:** `smolagents`, `json`, `faiss`
* **Tool Classes:**
  * `GetEnrollmentStatusTool` (`get_enrollment_status`): Returns structured enrollment status report.

### 📍 `services/app/ai/tools/reporting/tools_validation.py`
* **Functionality:** smolagents `Tool` subclasses for CSV format validation and enrollment verification.
* **Key Dependencies:** `smolagents`, `csv`, `json`, `numpy`
* **Tool Classes:**
  * `ValidateCSVFormatTool` (`validate_csv_format`): Validates CSV structure, column names, and row integrity.
  * `VerifyEnrollmentTool` (`verify_enrollment`): Verifies student vector presence and dimension in FAISS index.

---

## 📂 ai/agents/ (LangGraph Multi-Agent Ecosystem)

### 📍 `services/app/ai/agents/vlm_judge.py`
* **Functionality:** Agent 1 — VLM Borderline Verification Judge Agent. Parses borderline face crops, compares them against top reference crops, and decides via Qwen2.5-VL to commit or pause for HITL review.
* **Key Dependencies:** `langgraph`, `app.ai.tools.dispute_tools`

### 📍 `services/app/ai/agents/od_verifier.py`
* **Functionality:** Agent 2 — LangGraph OD & Leave Verification Agent. Validates certificates, cross-checks academic calendar, checks OD days remaining, and auto-approves or flags for review.
* **Key Dependencies:** `langgraph`, `app.ai.tools.od_tools`

### 📍 `services/app/ai/agents/substitute_dispatcher.py`
* **Functionality:** Agent 3 — Smart Substitute Faculty Dispatcher Agent. Solves faculty leave schedule conflicts using OR-Tools and dispatches notification alerts.
* **Key Dependencies:** `langgraph`, `app.ai.tools.dispatch_tools`

### 📍 `services/app/ai/agents/dispute_resolver.py`
* **Functionality:** Agent 4 — LangGraph Attendance Audit & Dispute Resolution Agent. Resolves student disputes by re-evaluating frame crops with AdaFace and generating SHAP visual explanations.
* **Key Dependencies:** `langgraph`, `app.ai.tools.dispute_tools`

### 📍 `services/app/ai/agents/dpdp_erasure.py`
* **Functionality:** Agent 5 — DPDP Act 2023 Compliance & Erasure Agent. Transactional multi-store erasure manager for student profiles with full state rollback safety.
* **Key Dependencies:** `langgraph`, `app.ai.tools.dpdp_tools`

### 📍 `services/app/ai/agents/student_rag.py`
* **Functionality:** Agent 7 — Student & Parent RAG Conversational Assistant Agent. Answers attendance, condonation, and exam eligibility questions with guardrail sanitization.
* **Key Dependencies:** `langgraph`, `app.ai.tools.rag_tools`

### 📍 `services/app/ai/agents/supervisor.py`
* **Functionality:** Master Supervisor Orchestrator Agent. Enterprise gateway parsing multi-intent queries, delegating sub-tasks to sub-agents (OD Verifier, Dispute Resolver, Student RAG), handling peer handoffs, and invoking native LangGraph `interrupt()` gates.
* **Key Dependencies:** `langgraph`, `app.ai.guardrails`

### 📍 `services/app/ai/core/checkpointer.py`

* **Functionality:** Async connection pooling and checkpointer helper for LangGraph agents (`get_checkpointer()`). Uses `psycopg_pool.AsyncConnectionPool` with `autocommit=True` and `row_factory=dict_row`.
* **Key Dependencies:** `psycopg_pool`, `langgraph.checkpoint.postgres.aio`, `app.core.config`

### 📍 `services/app/ai/checkpointing.py`
* **Functionality:** Backward-compatible wrapper module re-exporting `get_checkpointer()` from `app.ai.core.checkpointer`.
* **Key Dependencies:** `app.ai.core.checkpointer`


---

## 📂 ai/tools/ (New Additions)

### 📍 `services/app/ai/tools/od_tools.py`
* **Functionality:** Tools for Agent 2. PDF OCR text extraction and academic calendar holiday/exam checks.
* **Tool Classes:** `PDFDocumentOCRTool`, `AcademicCalendarTool`

### 📍 `services/app/ai/tools/dispatch_tools.py`
* **Functionality:** Tools for Agent 3. Bridges input parameters to `ORToolsTimetableSolver` to solve substitute assignments using Google OR-Tools CP-SAT models, and handles multi-channel notification sends.
* **Tool Classes:** `ORToolsSolverTool`, `NotificationDispatcherTool`

### 📍 `services/app/ai/tools/dispute_tools.py`
* **Functionality:** Tools for Agent 4. RTSP frame buffer image retriever and SHAP visual explanation map generator.
* **Tool Classes:** `RTSPFrameBufferRetrieverTool`, `SHAPAttributionVisualizerTool`

### 📍 `services/app/ai/tools/dpdp_tools.py`
* **Functionality:** Tools for Agent 5. Personal metadata purgers for PostgreSQL, Redis cache, and FAISS indices.
* **Tool Classes:** `PostgresDataPurgerTool`, `FAISSErasureTool`, `RedisCachePurgerTool`

### 📍 `services/app/ai/tools/rag_tools.py`
* **Functionality:** Tools for Agent 7. Prompt injection/PII guardrail validator and student attendance context loader.

---

## 📂 ai/observability/ (Telemetry & Trace Engine)

### 📍 `services/app/ai/observability/tracer.py`
* **Functionality:** Microsecond-resolution execution step tracer (`AgentExecutionTracer`). Captures the full agent lifecycle (`User Input` $\rightarrow$ `Thought` $\rightarrow$ `Tool Call` $\rightarrow$ `Tool Output` $\rightarrow$ `Final Answer`), calculates TTFT, token usage, and enforces step runaway loop budgets.
* **Classes:** `TraceStep`, `AgentExecutionTracer`

### 📍 `services/app/ai/observability/evaluator.py`
* **Functionality:** Faithfulness & Hallucination Evaluator (`FaithfulnessEvaluator`). Scores generated agent responses against retrieved grounding vector context chunks.
* **Classes:** `FaithfulnessEvaluator`

---

## 📂 ai/guardrails/ & ai/memory/ (Governance, Safety, & Episodic Memory)

### 📍 `services/app/ai/guardrails/relevance.py`
* **Functionality:** Prompt Injection & Relevance Classifiers (`PromptInjectionBlocker`, `RelevanceGuard`). Detects system prompt override attempts, jailbreaks, and off-topic domain queries.
* **Classes:** `PromptInjectionBlocker`, `RelevanceGuard`

### 📍 `services/app/ai/guardrails/pii_redactor.py`
* **Functionality:** Bi-directional PII Redaction Middleware (`PIIRedactionMiddleware`). Replaces sensitive PII tokens (emails, phones, SSNs, credit cards) with deterministic placeholders before LLM execution, and restores them post-generation.
* **Classes:** `PIIRedactionMiddleware`

### 📍 `services/app/ai/guardrails/rbac_guard.py`
* **Functionality:** Runtime Tool RBAC Guard & Tool Risk Control (`ToolRBACGuard`, `ToolRiskLevel`). Categorizes tools into `LOW_READ`, `MEDIUM_NOTIFY`, and `HIGH_MUTATE` risk levels, enforcing role permissions and approval tokens.
* **Classes:** `ToolRBACGuard`, `ToolRiskLevel`

### 📍 `services/app/ai/memory/episodic_memory.py`
* **Functionality:** Episodic Memory & ReAct Reflection Engine (`EpisodicMemoryStore`). Logs execution traces, intermediate tool observations, and generates corrective reflection notes for failed tool calls.
* **Classes:** `EpisodicMemoryStore`, `EpisodeTrace`


---

## 📂 ai/cache/ & ai/mcp/ (Semantic Caching & Protocol Adapters)

### 📍 `services/app/ai/cache/semantic_cache.py`
* **Functionality:** Vector Cosine Similarity Semantic Query Cache (`SemanticCacheManager`). Intercepts agent queries and returns cached responses for semantically equivalent queries ($S \ge 0.92$).
* **Classes:** `SemanticCacheManager`

### 📍 `services/app/ai/mcp/mcp_adapter.py`
* **Functionality:** Model Context Protocol Adapter & Registry (`MCPToolAdapter`, `MCPRegistry`). Provides standardized MCP JSON schema definitions for tool inter-operability.
* **Classes:** `MCPToolAdapter`, `MCPRegistry`

---

## 📂 ai/evals/ (Golden-Set CI/CD Evaluation Harness)

### 📍 `services/app/ai/evals/golden_set_runner.py`
* **Functionality:** CI/CD Golden Set Evaluation Harness (`GoldenSetRunner`). Runs standard Q&A benchmark suites against the agent ecosystem to measure accuracy and prevent regression before deployment.
* **Classes:** `GoldenSetRunner`

* **Tool Classes:** `PIIGuardrailSanitizerTool`, `StudentAttendanceContextTool`

