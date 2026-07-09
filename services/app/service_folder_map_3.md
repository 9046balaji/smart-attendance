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

### 📍 `services/app/ai/audit.py`
* **Functionality:** Compliance audit trail writer for AI agent tool invocations. Persists invocation logs to `agent_audit_log` while enforcing strict privacy safeguards: raw image bytes and face embedding vectors are **never** logged; text summaries are capped at 500 characters; arguments are sanitized.
* **Key Dependencies:** `sqlalchemy`, `json`, `logging`
* **Functions:**
  * `_sanitise_args(args: dict) -> str`: Sanitizes arguments, replacing byte arrays and embedding vectors with placeholders.
  * `write_audit_log(db, *, user_id, role, agent, tool_called, prompt, args, duration_ms, result_status, result_summary, job_id)`: Async helper writing audit log rows. Never crashes request execution.

### 📍 `services/app/ai/jobs.py`
* **Functionality:** DB-backed persistent task lifecycle manager. Replaces in-memory job dicts with PostgreSQL storage (`agent_jobs` table) so async agent jobs survive server restarts and Docker container deployments. Supports idempotency keys to prevent duplicate task execution.
* **Key Dependencies:** `sqlalchemy`, `uuid`, `logging`, `datetime`
* **Functions:**
  * `create_job(db, *, agent, prompt, section, created_by, idempotency_key, timeout_minutes) -> str`: Inserts a new `QUEUED` job (with `timeout_at = NOW() + timeout_minutes`) or returns existing non-failed job matching idempotency key.
  * `mark_running(db, job_id)`: Updates job status to `RUNNING`.
  * `mark_completed(db, job_id, result_summary)`: Updates job status to `COMPLETED` with result text.
  * `mark_failed(db, job_id, error_detail)`: Updates job status to `FAILED` with error details.
  * `mark_cancelled(db, job_id, reason) -> bool`: Transitions QUEUED/RUNNING jobs to `CANCELLED`. Returns True if updated.
  * `reap_timed_out_jobs(db) -> int`: Bulk-fails all jobs where `timeout_at < NOW()` and status is QUEUED/RUNNING. Called by background reaper.
  * `get_job(db, job_id) -> Optional[dict]`: Queries full job state by UUID including `timeout_at` and `created_by`.
  * `list_jobs_for_user(db, user_id, *, agent, status, limit) -> list[dict]`: Lists recent jobs for a user with optional agent/status filters.

### 📍 `services/app/ai/tool_registry.py`
* **Functionality:** Central RBAC and capability registry for all agent tools. Defines `TOOL_REGISTRY` dict mapping tool names to permitted roles, GPU requirements, environment feature flags, and human-readable summaries.
* **Key Dependencies:** `fastapi`
* **Functions:**
  * `check_tool_permission(tool_name: str, user_role: str) -> None`: Validates user role permissions and feature flag status; raises HTTP 403 or 404.
  * `list_tools_for_role(user_role: str) -> list[dict]`: Returns available tools and descriptions for a specified role.

### 📍 `services/app/ai/callbacks.py`
* **Functionality:** Smolagents synchronous step execution callback. Saves episodic execution traces (thoughts, tool calls, status, durations) directly to database tables (`agent_audit_log` and `agent_jobs`) at the end of each multi-step iteration.
* **Key Dependencies:** `sqlalchemy`, `json`, `smolagents`
* **Functions:**
  * `create_agent_step_callback(job_id: str, db_url: str, agent_name: str) -> Callable`: Configures and returns a custom step callback function.

### 📍 `services/app/ai/prompts/agent_prompts.py`
* **Functionality:** Decoupled prompt engineering registry holding base system instructions for bulk enrollment, diagnostics, and quality analysis.
* **Constants:** `ENROLLMENT_AGENT_INSTRUCTIONS`, `DIAGNOSTICS_AGENT_INSTRUCTIONS`, `PHOTO_QUALITY_AGENT_INSTRUCTIONS`

### 📍 `services/app/ai/models/llm_client.py`
* **Functionality:** Unified LLM model client factory, managing InferenceClientModel and OpenAIServerModel connections.
* **Functions:**
  * `get_llm_model(model_provider, api_key, is_vision)`: Generates correct backend model bindings.

### 📍 `services/app/ai/agent/executor.py`
* **Functionality:** Decoupled agent orchestration engine. Houses background task executor loops and local event loops, removing operational setup blocks from web routing controllers.
* **Functions:**
  * `_create_enrollment_agent(...)`, `_create_diagnostics_agent(...)`, `_create_quality_agent(...)`: Instantiates domain-specific agent models.
  * `run_enrollment_task(...)`, `run_diagnostics_task(...)`: Executes execution routines within separate threadpools.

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
