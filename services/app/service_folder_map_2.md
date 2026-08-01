# Repository Map — API Routers

> **Part 2 of 3** — This file documents all API router modules under `services/app/api/routers/`.
> See `service_folder_map.md` for core configuration, data models, workers, utility modules, and core attendance/FAISS/reporting/timetable services.
> See `service_folder_map_3.md` for AI agent modules (`services/app/ai/`) and enrollment services (`services/app/services/enrollment/`).

---

## 📂 api/routers/agents/

### 📍 `services/app/api/routers/agents/agent_routes.py`
* **Functionality:** Exposes a photo quality verification endpoint using a smolagents `ToolCallingAgent` (backed by GPT-4o or Qwen VL) to evaluate student enrollment photos across 6 quality tools (resolution, face detection, blur, brightness, pose, occlusion) and return natural-language feedback with an ACCEPTED/REJECTED verdict. Includes rule-based fallback if no LLM API key is present.
* **Key Dependencies:** `fastapi`, `PIL`, `smolagents`, `app.ai.audit`, `app.ai.tool_registry`, `app.ai.tools.reporting.quality_tools`, `app.core.security`, `app.core.database`
* **Routes / Functions:**
  * `create_quality_agent(api_key, model_provider) -> ToolCallingAgent`: Factory assembling quality assessment tools into an LLM tool-calling agent.
  * `POST /api/v1/agent/photo-quality` → `analyze_photo_quality(...)`: Endpoint receiving photo uploads, invoking LLM or fallback analysis, writing audit logs, and returning `PhotoQualityResponse`.
  * `run_rule_based_quality(image) -> PhotoQualityResponse`: Direct tool-execution fallback when LLM keys are absent.

### 📍 `services/app/api/routers/agents/diagnostics_agent_routes.py`
* **Functionality:** REST API router for the System Diagnostics Agent. Exposes immediate health check and GPU diagnostic endpoints, alongside async deep-troubleshooting tasks dispatched to background threadpools tracked in the `agent_jobs` PostgreSQL table. Restricted to `superadmin`.
* **Key Dependencies:** `fastapi`, `smolagents`, `app.ai.audit`, `app.ai.jobs`, `app.core.security`, `app.core.database`, `app.ai.tool_registry`, `app.ai.tools.ops.*`
* **Routes / Functions:**
  * `_create_diagnostics_agent(api_key, model_provider)`: Assembles system health, docker, troubleshooting, and edge metric tools into a diagnostics agent.
  * `_run_diag_task(job_id, prompt, db_url)`: Threadpool execution target running background troubleshooting tasks.
  * `GET /api/v1/agent/diagnose/health` → `agent_diagnose_health(...)`: Immediately executes `HealthCheckTool`.
  * `GET /api/v1/agent/diagnose/gpu` → `agent_diagnose_gpu(...)`: Runs GPU and CUDA status diagnostic checks.
  * `POST /api/v1/agent/diagnose/troubleshoot` → `agent_troubleshoot(...)`: Enqueues an async troubleshooting job.
  * `GET /api/v1/agent/diagnose/task/{task_id}` → `get_diag_task_status(...)`: Polls status of a diagnostics job.
  * `GET /api/v1/agent/diagnose/task/{task_id}/stream` → `stream_diag_task_status(...)`: Streams real-time diagnostics task status updates via SSE.

### 📍 `services/app/api/routers/agents/enrollment_agent_routes.py`
* **Functionality:** REST API router for the Student Enrollment Operations Agent. Handles bulk enrollment orchestration, retry tasks for failed enrollments, job polling, and enrollment status queries. Uses DB-backed `agent_jobs` with idempotency key deduplication.
* **Key Dependencies:** `fastapi`, `smolagents`, `app.ai.audit`, `app.ai.jobs`, `app.core.security`, `app.core.database`, `app.ai.tool_registry`, `app.ai.tools.enrollment.*`, `app.ai.tools.face.*`, `app.ai.tools.reporting.*`
* **Routes / Functions:**
  * `_create_enrollment_agent(api_key, model_provider)`: Wires enrollment, face processing, and validation tools into an agent.
  * `_run_enrollment_task(job_id, prompt, db_url)`: Background worker executing enrollment tasks in threadpools.
  * `POST /api/v1/agent/enroll` → `agent_enroll(...)`: Initiates a bulk section enrollment job. Includes path traversal guards and concurrency limits.
  * `POST /api/v1/agent/retry` → `agent_retry(...)`: Re-executes failed enrollment tasks for a section.
  * `GET /api/v1/agent/task/{task_id}` → `get_agent_task_status(...)`: Returns async enrollment job status.
  * `GET /api/v1/agent/task/{task_id}/stream` → `stream_agent_task_status(...)`: Streams real-time task status updates via SSE.
  * `POST /api/v1/agent/task/{task_id}/cancel` → `cancel_agent_task(...)`: Cancels a queued or running enrollment job.
  * `GET /api/v1/agent/jobs` → `list_agent_jobs(...)`: Lists recent agent jobs for the current user.
  * `GET /api/v1/agent/enroll-status` → `agent_get_enroll_status(...)`: Queries agent for section enrollment statistics.

### 📍 `services/app/api/routers/agents/faiss_agent_routes.py`
* **Functionality:** REST API router for the FAISS Vector Index Lifecycle Agent. Provides endpoints for index status inspection, structural validation, DPDP Right-to-Erasure student deletions, encrypted backups, restores, full rebuilds, and index compaction.
* **Key Dependencies:** `fastapi`, `app.ai.audit`, `app.ai.jobs`, `app.core.security`, `app.core.database`, `app.ai.tool_registry`, `app.ai.tools.face.faiss_tools`
* **Routes / Functions:**
  * `GET /api/v1/agent/faiss/status` → `faiss_status(...)`: Inspects FAISS index stats and student mapping details.
  * `POST /api/v1/agent/faiss/validate` → `faiss_validate(...)`: Validates FAISS vector dimension and integrity.
  * `DELETE /api/v1/agent/faiss/student/{student_id}` → `faiss_erase_student(...)`: DPDP Right-to-Erasure endpoint deleting student face embeddings.
  * `GET /api/v1/agent/faiss/student/{student_id}/erasure-status` → `faiss_erasure_status(...)`: Checks if student embeddings are erased.
  * `POST /api/v1/agent/faiss/backup` → `faiss_backup(...)`: Dispatches async FAISS index backup job.
  * `POST /api/v1/agent/faiss/restore` → `faiss_restore(...)`: Dispatches async FAISS index restore job.
  * `POST /api/v1/agent/faiss/rebuild` → `faiss_rebuild(...)`: Dispatches async full index rebuild job.
  * `POST /api/v1/agent/faiss/compact` → `faiss_compact(...)`: Dispatches index compaction to reclaim erased vector space.
  * `GET /api/v1/agent/faiss/job/{task_id}` → `faiss_job_status(...)`: Polls status of async FAISS lifecycle jobs.
  * `GET /api/v1/agent/faiss/job/{task_id}/stream` → `stream_faiss_job_status(...)`: Streams real-time FAISS job status updates via SSE.

### 📍 `services/app/api/routers/agents/langgraph_router.py`
* **Functionality:** REST API router for stateful LangGraph Multi-Agent workflows. Provides HTTP endpoints to trigger the autonomous agents (VLM Judge, OD Verifier, Substitute Faculty Dispatcher, Dispute Resolver, DPDP Erasure, and RAG Assistant) and to resume execution of threads paused at Human-in-the-Loop (HITL) checkpoints.
* **Key Dependencies:** `fastapi`, `pydantic`, `app.core.security`, `app.ai.agents.*`, `app.ai.checkpointing`
* **Routes / Functions:**
  * `POST /api/v1/agents/trigger` → `trigger_agent(...)`: Triggers graph execution for any registered agent.
  * `POST /api/v1/agents/resume/{thread_id}` → `resume_hitl_agent(...)`: Resumes execution of a paused HITL agent checkpoint thread.

---


## 📂 api/routers/attendance/

### 📍 `services/app/api/routers/attendance/legacy_summary.py`
* **Functionality:** Legacy v1 attendance endpoints providing subject-wise attendance summaries, Excel summary report downloads, threshold alert lists, and synchronous FAISS index/map downloads for edge device synchronization.
* **Key Dependencies:** `fastapi`, `app.core.security`, `app.core.database`, `app.core.rate_limiter`, `app.core.runtime`, `app.services.reporting.report`, `app.services.attendance.summary`
* **Routes / Functions:**
  * `GET /api/v1/attendance/summary` → `attendance_summary(...)`: Returns subject-wise attendance percentages for a section with Redis caching.
  * `GET /api/v1/attendance/report/export` → `export_summary_report(...)`: Exports section attendance summary as an XLSX spreadsheet.
  * `GET /api/v1/attendance/alerts` → `attendance_alerts(...)`: Lists students whose overall attendance falls below a threshold.
  * `GET /api/v1/faiss/index` → `download_faiss_index(...)`: Streams raw `faiss_index.bin` file to edge nodes.
  * `GET /api/v1/faiss/student-map` → `download_student_map(...)`: Returns `student_map.json` mapping payload.

### 📍 `services/app/api/routers/attendance/phase2_routes.py`
* **Functionality:** Phase 2 attendance engine endpoints. Supports single and bulk attendance marking, manual overrides, student and section summaries, defaulters calculation, exam eligibility reports, On-Duty (OD) request submission and approvals, condonation requests, and multi-sheet XLSX report exports.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `app.core.security`, `app.services.attendance.calculator`, `app.services.reporting.report_phase2`, `app.core.database`
* **Routes / Functions:**
  * `POST /api/v1/attendance/mark` → `mark_attendance(...)`: Marks attendance for a session.
  * `POST /api/v1/attendance/mark-bulk` → `mark_attendance_bulk(...)`: Bulk records attendance.
  * `POST /api/v1/attendance/override` → `override_attendance(...)`: Overrides existing attendance records with audit logging.
  * `GET /api/v1/attendance/student-summary` → `get_student_summary(...)`: Detailed student attendance summary.
  * `GET /api/v1/attendance/section-summary` → `get_section_summary(...)`: Full section attendance matrix.
  * `GET /api/v1/attendance/defaulters` → `get_defaulters(...)`: Returns defaulters list below percentage threshold.
  * `GET /api/v1/attendance/exam-eligibility` → `get_exam_eligibility(...)`: Computes exam eligibility status.
  * `POST /api/v1/od-requests` → `create_od_request(...)`: Submits student On-Duty request.
  * `PATCH /api/v1/od-requests/{od_id}/approve` → `approve_od_request(...)`: Approves/rejects OD request (HOD approval performs upsert to attendance_records).
  * `POST /api/v1/od-requests/{od_id}/review` → `review_od_request(...)`: Alias endpoint for client frontend reviewing OD requests.
  * `POST /api/v1/condonation-requests` → `create_condonation_request(...)`: Submits condonation request.
  * `PATCH /api/v1/condonation-requests/{cond_id}/decide` → `decide_condonation(...)`: Decides condonation request.
  * `POST /api/v1/condonation-requests/{cond_id}/review` → `review_condonation(...)`: Alias endpoint for client frontend deciding condonations.
  * `GET /api/v1/attendance/reports/section` → `report_section_attendance(...)`: Downloads multi-sheet section XLSX report.
  * `GET /api/v1/attendance/reports/defaulters` → `report_defaulter_list(...)`: Downloads defaulters XLSX report.
  * `GET /api/v1/attendance/reports/faculty-load` → `report_faculty_load(...)`: Downloads faculty workload XLSX report.
  * `GET /api/v1/attendance/reports/semester-summary` → `report_semester_summary(...)`: Downloads semester summary report for Exam Cell.

### 📍 `services/app/api/routers/attendance/section_attendance_routes.py`
* **Functionality:** Section-scoped attendance routes providing manual attendance marking, face recognition with WGS-84 campus geofence enforcement, per-session attendance listing, active session discovery, and section canonicalization.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `cv2`, `numpy`, `math`, `app.services.faiss.section_faiss`, `app.core.security`, `app.core.database`
* **Routes / Functions:**
  * `POST /api/v1/sections/{section_id}/attendance/mark` → `mark_section_attendance(...)`: Manually marks student attendance in a section.
  * `POST /api/v1/sections/{section_id}/attendance/verify` → `verify_section_attendance(...)`: Checks section membership and attendance status.
  * `POST /api/v1/sections/{section_id}/attendance/recognize` → `recognize_section_attendance(...)`: Full face recognition pipeline (geofence → decode → multi-face detect → embedding → section FAISS search → DB record creation).
  * `GET /api/v1/sections/{section_id}/attendance/today` → `get_section_attendance_today(...)`: Returns section attendance records for current date.
  * `GET /api/v1/sections/{section_id}/sessions/active` → `get_active_session_for_section(...)`: Discovers active open session for a section.

### 📍 `services/app/api/routers/attendance/v2_routes.py`
* **Functionality:** Administrative V2 routes for timetable XLSX uploads, session range generation, weekly timetable listing, bulk student imports, face enrollment, and holiday management endpoints.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `app.services.timetable.timetable_v2`, `app.services.enrollment.students_v2`, `app.services.timetable.holidays`, `app.core.security`
* **Routes / Functions:**
  * `POST /api/v2/timetable/upload` → `upload_timetable(...)`: Uploads and parses V2 timetable spreadsheet.
  * `POST /api/v2/sessions/generate` → `generate_sessions(...)`: Generates session slots for a date range.
  * `GET /api/v2/timetable` → `get_timetable(...)`: Returns weekly timetable schedule.
  * `POST /api/v2/students/import` → `import_students_v2(...)`: Performs bulk student import.
  * `POST /api/v2/students/enroll-face` → `face_enroll_v2(...)`: Enrolls student face with JSONB/BYTEA encodings.
  * `GET /api/v2/students` → `get_students_v2(...)`: Returns paginated student list with filters.
  * `POST/GET/DELETE /api/v2/holidays` → Holiday management endpoints.

### 📍 `services/app/api/routers/attendance/webhook_routes.py`
* **Functionality:** Webhook ingestion router for edge device recognition events. Verifies HMAC signatures, deduplicates via SHA-256 event hashes, records heartbeats, lists raw events, exports event logs to XLSX, resolves custom session IDs to UUIDs, writes present records directly, and handles manual attendance overrides.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `hashlib`, `app.core.security`, `app.core.rate_limiter`, `app.services.reporting.report`, `app.services.attendance.summary`
* **Routes / Functions:**
  * `resolve_session_uuid(...)`: Helper resolving edge session ID strings to database session UUIDs (dynamic session auto-creation).
  * `POST /api/v1/attendance/event` → `receive_event(...)`: Rate-limited webhook receiving edge attendance events, mapping session IDs, and writing present records.
  * `GET /api/v1/attendance/events` → `list_events(...)`: Paginated and filtered query over attendance events.
  * `GET /api/v1/attendance/report` → `download_report(...)`: Streams event log XLSX spreadsheet.
  * `POST /api/v1/attendance/override` → `override_attendance(...)`: Admin override updating attendance record and clearing Redis summary cache.

---

## 📂 api/routers/auth/

### 📍 `services/app/api/routers/auth/audit_routes.py`
* **Functionality:** Audit log ingestion and query router. Accepts frontend telemetry events and provides superadmin query endpoints over the `audit_log` PostgreSQL table with filtering by user, action, resource, and date range.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `app.core.security`, `app.core.database`, `app.models.schemas`
* **Routes / Functions:**
  * `POST /api/v1/audit/frontend-events` → `ingest_frontend_event(...)`: Endpoint acknowledging frontend telemetry events.
  * `GET /api/v1/audit` → `list_audit_logs(...)`: Paginated audit log query endpoint (superadmin only).

### 📍 `services/app/api/routers/auth/auth_routes.py`
* **Functionality:** Authentication lifecycle manager. Handles user login (OAuth2 password form), access/refresh token generation and rotation, token revocation (blacklisting), current user info (`/auth/me`), admin user account CRUD, and user password changes with strength validation.
* **Key Dependencies:** `fastapi`, `fastapi.security`, `sqlalchemy`, `app.core.security`, `app.core.database`, `app.core.rate_limiter`, `app.models.schemas`
* **Routes / Functions:**
  * `POST /auth/token` → `login(...)`: Authenticates credentials, issues JWT access and refresh tokens.
  * `POST /auth/refresh` → `refresh_token(...)`: Rotates refresh token and revokes previous token.
  * `POST /auth/logout` → `logout(...)`: Blacklists current user access and refresh tokens in Redis.
  * `GET /auth/me` → `me(...)`: Returns profile of authenticated user.
  * `POST/GET/PUT/DELETE /api/v1/users` → Administrative user account management endpoints.
  * `POST /api/v1/users/change-password` → `change_password(...)`: Updates user password after strength verification.

### 📍 `services/app/api/routers/auth/compliance_routes.py`
* **Functionality:** Transparent reverse proxy router forwarding compliance requests to the standalone `attendance-compliance-agent` microservice. Enforces gateway RBAC and rate limiting, injecting user headers (`X-User-Id`, `X-User-Role`) upstream.
* **Key Dependencies:** `fastapi`, `httpx`, `app.core.security`, `app.core.config`
* **Routes / Functions:**
  * `ANY /api/v1/compliance/{path}` → `proxy_compliance_agent(...)`: Proxies HTTP requests to compliance backend service.

---

## 📂 api/routers/enrollment/

### 📍 `services/app/api/routers/enrollment/section_enrollment_routes.py`
* **Functionality:** Section-scoped face enrollment router. Handles raw section string canonicalization, student face enrollment into section FAISS indices, section student listing with embedding status, section membership validation, and master-to-section FAISS index syncing.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `cv2`, `app.services.faiss.section_faiss`, `app.core.security`, `app.core.database`
* **Routes / Functions:**
  * `_canonicalize_section_id(section_id)`: Normalizes section identifiers (e.g. `"AIANDML-2024-A"` → `"AIML-1-A"`).
  * `POST /api/v1/sections/{section_id}/students/{student_id}/enroll-face` → `enroll_face_section(...)`: Enrolls face image into section FAISS index and database.
  * `GET /api/v1/sections/{section_id}/students` → `list_section_students(...)`: Lists students in section with embedding indicators.
  * `POST /api/v1/sections/{section_id}/attendance/validate` → `validate_section_attendance(...)`: Validates section membership without data mutation.
  * `POST /api/v1/sections/{section_id}/sync-index` → `sync_section_index(...)`: Syncs section FAISS index from master index.

### 📍 `services/app/api/routers/enrollment/enrollment_requests_routes.py`
* **Functionality:** Handles enrollment requests lifecycle from the mobile bridge including submissions, reviews, approval/rejection, and notifications. Also provides mobile student reactivation and global dashboard stats.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `app.core.security`, `app.core.database`, `app.models.schemas_phase2`
* **Routes / Functions:**
  * `GET /api/v1/enrollment-requests` → `get_enrollment_requests(...)`: Paginated list of student enrollment requests.
  * `POST /api/v1/enrollment-requests` → `submit_enrollment_request(...)`: Submits new enrollment request (pending).
  * `GET /api/v1/enrollment-requests/{id}` → `get_enrollment_request(...)`: View single request with notifications.
  * `PUT /api/v1/enrollment-requests/{id}` → `update_enrollment_request(...)`: Updates request details.
  * `PUT /api/v1/enrollment-requests/{id}/approve` → `approve_enrollment_request(...)`: Approves request and sends notification.
  * `PUT /api/v1/enrollment-requests/{id}/reject` → `reject_enrollment_request(...)`: Rejects request and sends notification.
  * `PUT /api/v1/enrollment-requests/{id}/request-revision` → `request_revision_enrollment_request(...)`: Requests revisions for enrollment.
  * `GET /api/v1/enrollment-requests/{id}/notifications` → `get_enrollment_notifications(...)`: Lists notifications for a specific request.
  * `POST /api/v1/enrollment-requests/{id}/notifications/read` → `mark_notifications_read(...)`: Marks notifications as read.
  * `GET /api/v1/students/stats` → `get_student_enrollment_stats(...)`: Dashboard statistics for the mobile app.
  * `POST /api/v1/students/reactivate/{id}` → `reactivate_student(...)`: Mobile app stub to reactivate inactive students.

### 📍 `services/app/api/routers/enrollment/student_enrollment_routes.py`
* **Functionality:** Student enrollment management router. Provides bulk student imports from XLSX/CSV files, single and multi-photo face enrollment, paginated student directory queries, single student profile retrieval, and enrollment statistics.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `app.services.enrollment.enrollment`, `app.core.security`, `app.core.database`
* **Routes / Functions:**
  * `POST /api/v1/students/import` → `import_students(...)`: Bulk imports student rosters from XLSX or CSV spreadsheets.
  * `POST /api/v1/students/{student_id}/enroll-face` → `enroll_face(...)`: Enrolls a single face photo into FAISS master index.
  * `POST /api/v1/students/{student_id}/enroll-face-multi` → `enroll_face_multi(...)`: Multi-photo face enrollment with quality centroid calculation.
  * `GET /api/v1/students` → `list_students(...)`: Paginated student list query with filters.
  * `GET /api/v1/students/{student_id}` → `get_student(...)`: Fetches student profile details.
  * `GET /api/v1/students/stats` → `student_stats(...)`: Aggregate student enrollment statistics.

---

## 📂 api/routers/student_portal/

### 📍 `services/app/api/routers/student_portal/mooc_routes.py`
* **Functionality:** Student portal MOOC router. Provides endpoints for MOOC/Swayam course enrollments, completion certificate uploads, student MOOC status queries, summary reports, and XLSX export generation.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `openpyxl`, `app.core.security`, `app.core.database`, `app.core.rate_limiter`
* **Routes / Functions:**
  * `POST /api/v1/admin/mooc/enroll` → `mooc_enroll(...)`: Enrolls student in MOOC course (admin).
  * `POST /api/v1/admin/mooc/{enrollment_id}/complete` → `mooc_complete(...)`: Submits completion certificate (admin).
  * `GET /api/v1/mooc/student/{student_id}` → `get_student_mooc(...)`: Retrieves student MOOC history.
  * `GET /api/v1/reports/mooc-summary` → `mooc_summary_report(...)`: Generates MOOC completion summary report.

### 📍 `services/app/api/routers/student_portal/student_portal_routes.py`
* **Functionality:** Student self-service portal router. Manages student authentication (`student:` prefixed JWT subjects), student profile retrieval, personal attendance event history, subject-wise attendance percentage summaries, BLE check-in token decryption and validation (anti-spoofing proximity checks), password changes, browser extension stub endpoints, and database startup initialization.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `app.core.security`, `app.core.database`, `app.core.rate_limiter`
* **Routes / Functions:**
  * `init_student_portal_db(...)`: Initializes phase 2 student portal database tables once at startup.
  * `get_current_student(...)`: Dependency resolving student identity from JWT.
  * `POST /api/v1/student/login` → `student_login(...)`: Authenticates student ID and password.
  * `POST /api/v1/student/refresh` → `student_refresh(...)`: Refreshes student JWT.
  * `POST /api/v1/student/logout` → `student_logout(...)`: Revokes student JWT.
  * `GET /api/v1/student/me` → `student_me(...)`: Returns student profile.
  * `GET /api/v1/student/attendance` → `student_attendance(...)`: Returns personal attendance events.
  * `GET /api/v1/student/attendance/summary` → `student_attendance_summary(...)`: Returns subject attendance summary.
  * `GET /api/v1/student/attendance/report` → `student_attendance_report(...)`: Returns chronological logs.
  * `POST /api/v1/student/attendance/check-in` → `student_ble_check_in(...)`: Validates BLE token proximity and marks attendance.
  * `GET /api/v1/student/od-requests` → `student_od_requests(...)`: Lists submitted OD requests for the student.
  * `POST /api/v1/student/od-requests` → `create_student_od_request(...)`: Submits new student OD request.
  * `POST /api/v1/student-portal/chat` → `student_portal_rag_chat(...)`: Conversational RAG assistant chat endpoint utilizing Agent 7.
  * `POST /api/v1/student/change-password` → `student_change_password(...)`: Changes student portal password.
  * `GET /api/v1/student/mooc` → `student_mooc_history(...)`: Retrieves student MOOC enrollments.
  * `POST /api/v1/student/mooc/enroll` → `student_mooc_enroll(...)`: Self-enrolls student in a MOOC.
  * `GET /api/v1/student/marks` → `student_marks(...)`: Fetches current or previous semester subject marks.
  * `GET /api/v1/student/results` → `student_results(...)`: Fetches completed semester grades and GPAs.
  * `GET /api/v1/student/backlogs` → `student_backlogs(...)`: Fetches active and cleared backlog courses.
  * `GET /api/v1/student/mentor` → `student_mentor(...)`: Fetches counselor detail card.
  * `GET /api/v1/student/hall-ticket` → `student_hall_ticket(...)`: Generates attendance and fee-gated exam hall ticket.
  * `GET /api/v1/student/fees` → `student_fees(...)`: Fetches tuition, exam, and other fee details with payment ledger.
  * `POST /api/v1/student/fees/pay` → `pay_student_fees(...)`: Processes fee payment with overpayment guards.
  * `GET /api/v1/student/circulars` → `student_circulars(...)`: Fetches recent college announcements.
  * `GET /api/v1/student/notifications` → `student_notifications(...)`: Fetches recent notifications log.

---

## 📂 api/routers/system/

### 📍 `services/app/api/routers/system/dashboard_routes.py`
* **Functionality:** Dashboard telemetry router. Aggregates live system statistics: present students count today, total events today, active ongoing sessions, online/offline edge node devices, total active students count, and recent attendance events feed.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `app.core.security`, `app.core.database`, `app.models.schemas`
* **Routes / Functions:**
  * `GET /api/v1/dashboard/stats` → `dashboard_stats(...)`: Executes aggregated SQL queries returning `DashboardStats`.

### 📍 `services/app/api/routers/system/filters.py`
* **Functionality:** Frontend filter options router. Dynamically queries distinct active departments, academic years, section codes, subject lists, room IDs, and faculty names from current timetable slot records.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `app.core.security`, `app.core.database`
* **Routes / Functions:**
  * `GET /api/v1/filters/departments` → Distinct active department list.
  * `GET /api/v1/filters/years` → Distinct academic years for department.
  * `GET /api/v1/filters/sections` → Distinct sections for department + year.
  * `GET /api/v1/filters/subjects` → Subject codes and names for section.
  * `GET /api/v1/filters/rooms` → Active room IDs list.
  * `GET /api/v1/filters/faculty` → Active faculty names list.

### 📍 `services/app/api/routers/system/frontend_integration.py`
* **Functionality:** Comprehensive frontend integration API router. Exposes analytics (weekly trends, day-of-week attendance, period analysis, faculty load), department CRUD, student management, faculty user administration, room CRUD, edge node registration, and CSV bulk importers.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `csv`, `app.core.security`, `app.core.database`
* **Routes / Functions:**
  * `GET /api/v1/analytics/weekly-trend` → Weekly attendance percentages and breakdown.
  * `GET /api/v1/analytics/day-of-week` → Attendance metrics grouped by weekday.
  * `GET /api/v1/analytics/period-analysis` → Attendance metrics by timetable period.
  * `GET /api/v1/analytics/faculty-load` → Faculty teaching load and attendance rates.
  * CRUD routes for `/api/v1/departments`, `/api/v1/students/management`, `/api/v1/faculty`, `/api/v1/rooms`, and `/api/v1/edge-nodes`.

### 📍 `services/app/api/routers/system/notifications.py`
* **Functionality:** Notification log querying and dispatch API. Provides endpoints for the frontend Notifications UI to list historical alerts, queue SMS/Email alerts for parents of defaulting students, and query remaining mock SMS credits.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `app.core.security`, `app.core.database`, `app.models.schemas_phase2`
* **Routes / Functions:**
  * `GET /api/v1/notifications` → Lists filtered, paginated `notification_log` entries.
  * `POST /api/v1/notifications/send` → Inserts notifications into the database with `pending` status for downstream dispatch.
  * `GET /api/v1/notifications/sms-credits` → Returns static SMS credit allowance.

### 📍 `services/app/api/routers/system/health_routes.py`
* **Functionality:** Detailed system health inspection endpoint. Evaluates PostgreSQL connectivity, Redis ping latency, FAISS index file existence and size, active model registry entries, and edge node status.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `redis`, `app.core.security`, `app.core.database`
* **Routes / Functions:**
  * `GET /api/v1/health/detailed` → `detailed_health(...)`: Detailed component health inspection report.

### 📍 `services/app/api/routers/system/system_ops.py`
* **Functionality:** System operations router. Exposes health endpoints, database backup & restore disaster recovery controls, attendance rate statistics, quick stats overview, live event stream feed, edge device heartbeat registration, and secure distribution of the encrypted FAISS index and AES-256 decryption key to authorized edge nodes.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `app.core.security`, `app.core.database`, `app.core.runtime`
* **Routes / Functions:**
  * `GET /api/v1/health` → Detailed health status (DB, Redis, Edge nodes).
  * `GET /health` → Lightweight Docker healthcheck.
  * `GET /api/v1/stats/attendance-rates` → Today/week/month attendance rates.
  * `GET /api/v1/stats` → Overview statistics.
  * `GET /api/v1/events` → Paginated live attendance event feed.
  * `POST /api/v1/edge-nodes/{device_id}/heartbeat` → Edge node heartbeat update.
  * `GET /api/v1/system/faiss/key` → Encrypted FAISS master key distribution.
  * `GET /api/v1/system/faiss/index.enc` → Streams encrypted FAISS index binary.
  * `GET /api/v1/system/faiss/student_map.enc` → Streams encrypted student map binary.
  * `GET /api/v1/system/backup` → `download_backup(...)`: Securely exports relational database tables as a portable JSON file.
  * `POST /api/v1/system/restore` → `restore_backup(...)`: Restores relational database tables in dependency order from an uploaded JSON backup.

---

## 📂 api/routers/timetable/

### 📍 `services/app/api/routers/timetable/sessions_routes.py`
* **Functionality:** Academic sessions management router. Supports querying session lists with filters, manual session creation, starting scheduled sessions (generating dynamic BLE keys), reassigning classes to substitute faculty, concluding active sessions with automated absent-record backfill and cache invalidation, and listing session attendance records.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `app.core.security`, `app.core.database`, `app.core.runtime`, `app.services.attendance.summary`
* **Routes / Functions:**
  * `GET /api/v1/sessions` → `list_sessions(...)`: Lists sessions with room, date, department, year, section filters.
  * `POST /api/v1/sessions` → `create_session(...)`: Creates a new active session.
  * `PATCH /api/v1/sessions/{session_id}/start` → `start_session(...)`: Starts a scheduled session.
  * `PATCH /api/v1/sessions/{session_id}/end` → `end_session(...)`: Ends session, backfills absent records, invalidates summary cache.
  * `GET /api/v1/sessions/{session_id}/attendance` → `session_attendance(...)`: Returns student attendance records for a session.
  * `PATCH /api/v1/sessions/{session_id}/substitute` → `patch_session_substitute(...)`: Allows administrative users or primary faculty owners to assign a substitute faculty member.

### 📍 `services/app/api/routers/timetable/timetable_routes.py`
* **Functionality:** Timetable management router. Supports uploading ACSE-style XLSX timetable files, querying active and historical timetable slots, fetching today's class schedule for a section, and force-creating daily sessions from timetable definitions.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `app.services.timetable.timetable`, `app.core.security`, `app.core.database`
* **Routes / Functions:**
  * `POST /api/v1/timetable/import` → `import_timetable(...)`: Uploads and parses ACSE timetable XLSX.
  * `GET /api/v1/timetable` → `list_timetable(...)`: Queries active or historical timetable slots.
  * `GET /api/v1/timetable/today` → `timetable_today(...)`: Returns today's schedule for a section.
  * `POST /api/v1/timetable/sync-sessions` → `sync_sessions(...)`: Force-creates session slots from timetable for a target date.
