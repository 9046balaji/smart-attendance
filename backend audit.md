PHASE 2 — BACKEND AUDIT
Evidence base: 230 Python files / 44,679 lines / 626 functions / 215 routes parsed via AST. Verified by: pytest (479 passed, 10 skipped), ruff (clean on changed files), live /openapi.json (165 routes), authenticated curl probes, container logs, and live PostgreSQL introspection (39 tables).

2.1 Core — services/app/core/
File	Role & Responsibility	Functions / Classes	Security Notes	Status
security.py (594, 27f)	Auth/RBAC nucleus	Principal, get_current_principal, get_current_user, get_current_student, require_role, enforce_department_scope, decode_token, create_access/refresh_token, blacklist_token, is_token_blacklisted, verify_edge_api_key, HMAC event signing, write_audit_log, lockout helpers	Argon2id; JTI blacklist fails closed; role re-read from DB; token type pinned	✅ Working — 24/24 live RBAC tests
config.py (95)	Pydantic settings	Settings, prod-hardening validator	🔴 was: default JWT secret + * CORS shipped — now blocked at boot in production	✅ Working
database.py (37)	Async SQLAlchemy engine/session	get_db	—	✅ Working
runtime.py (25)	Process-wide Redis handle	get_redis	—	✅ Working
crypto.py (42, 4f)	AES-256-GCM for FAISS artifacts	encrypt/decrypt	—	🔲 Untested
constants.py (170, 2f)	VFSTR periods, branch codes, roll parser	—	—	✅ Working
rate_limiter.py (7)	SlowAPI limiter	—	⚠️ Keyed on remote IP — every user behind a proxy shares one bucket	⚠️ Partial
2.2 Application Entry — services/app/main.py (234)
Aspect	Detail	Status
Role	FastAPI app, router mounting, lifespan, middleware	✅ Working
Features	27 routers mounted, Prometheus instrumentation, SlowAPI handler, CORS, security headers, startup portal-table init, edge-node bootstrap	✅ Working
Security	🔴 was allow_origin_regex=r"https?://.*" + allow_credentials=True (reflects any origin) — now dev-only localhost regex	✅ Working
2.3 API Routers — services/app/api/routers/ (27 files, 182 routes)
Auth & Audit
File	Routes	Guards	Status
auth/auth_routes.py (361, 8f)	POST /auth/token, /refresh, /logout; GET /auth/me, /users; POST /auth/users; PUT /auth/users/{id}; POST /auth/change-password	require_role("superadmin"), get_current_user	✅ Working — lockout + single-use refresh rotation added
auth/audit_routes.py (79, 2f)	POST /api/v1/audit/frontend-events, GET /api/v1/audit	superadmin	⚠️ Partial — telemetry endpoint accepts and discards all events (no persistence)
auth/compliance_routes.py (83, 1f)	5× /{path:path} proxy	require_role(...,"student")	❌ Broken — upstream not deployed (502); "student" in allow-list is dead (students have no users row)
Attendance (core domain)
File	Routes	Guards	Status
attendance/phase2_routes.py (1699, 22f)	Largest router — 19 routes: mark, mark-bulk, override, summaries, defaulters, exam-eligibility, OD + condonation lifecycles, 4 report endpoints	require_role staff tiers	✅ Working — condonation_committee alias normalised to admin
attendance/section_attendance_routes.py (829, 13f)	mark / verify / recognize / today / active-session	faculty+	🔲 Untested — needs camera
attendance/webhook_routes.py (509, 7f)	POST /attendance/event (edge ingest), events, report, override ×2	verify_edge_api_key + require_role	⚠️ Partial — HMAC-signed edge ingest correct, but no events flowing (edge camera down)
attendance/v2_routes.py (487, 10f)	timetable upload, session generate, student import, face-enroll, holidays CRUD	admin/faculty	✅ Working
attendance/legacy_summary.py (203, 5f)	summary, report export, alerts, faiss index/student-map	staff tiers	⚠️ Partial — legacy duplicate of phase2 summary
Student Portal
File	Routes	Guards	Status
student_portal/student_portal_routes.py (1259, 34f)	25 routes: login/logout/refresh, me, attendance, OD, eligibility, report, change-password, MOOC, BLE check-in, marks, results, backlogs, mentor, hall-ticket, fees(+pay), circulars, notifications, RAG chat	get_current_student	✅ Working — auth bypass removed; 11 endpoints verified 200 live
student_portal/mooc_routes.py (368, 6f)	admin enroll/complete, student MOOC, summary report	admin / get_current_user	✅ Working
System / Enrollment / Timetable / Agents
File	Routes	Guards	Status
system/frontend_integration.py (859, 18f)	analytics ×4, compliance ×4, device metrics, guardians CRUD, MOOC, mark-appeals, semester-trend	staff tiers	✅ Working
system/system_ops.py (397, 13f)	health ×2, stats ×2, events, edge heartbeat, FAISS key/index/student-map, backup, restore	superadmin + verify_edge_api_key	⚠️ Partial — restore interpolates column names from uploaded JSON (superadmin-only, low risk)
system/dashboard_routes.py (94, 1f)	GET /dashboard/stats	all staff	✅ Working
system/filters.py (129, 6f)	6 filter dropdowns	get_current_user (any staff)	✅ Working
system/health_routes.py (110, 1f)	/health/detailed	admin+	✅ Working
system/notifications.py (156, 3f)	send, sms-credits	require_role("faculty","hod","principal","admin")	⚠️ Partial — hod/principal aren't real roles; now aliased
enrollment/enrollment_requests_routes.py (323, 11f)	11 routes: request CRUD, approve/reject/revise, notifications, stats, reactivate	admin+	✅ Working — 3 PII endpoints closed this session
enrollment/section_enrollment_routes.py (395, 5f)	enroll-face, roster, validate, sync-index	faculty+	🔲 Untested
enrollment/student_enrollment_routes.py (308, 5f)	import, enroll-face(+batch), stats, list	admin/faculty	✅ Working
timetable/timetable_routes.py (177, 4f)	import, get, today, sync-sessions	admin/faculty	✅ Working
timetable/sessions_routes.py (308, 6f)	list, create, start, end, attendance, substitute	staff tiers	✅ Working (e2e)
agents/agent_routes.py (178, 2f)	photo-quality	admin+	✅ Working
agents/enrollment_agent_routes.py (316, 7f)	enroll, retry, task, stream, status, cancel, jobs	admin+	🔲 Untested
agents/faiss_agent_routes.py (322, 10f)	status, validate, erase, backup, restore, rebuild, compact, job(+stream)	superadmin	⚠️ Partial — frontend calls /api/v1/faiss/*, backend serves /api/v1/agent/faiss/* → path mismatch
agents/diagnostics_agent_routes.py (195, 5f)	health, gpu, troubleshoot, task(+stream)	superadmin	🔲 Untested
agents/langgraph_router.py (98, 2f)	trigger, resume	staff (+dead "student")	🔲 Untested
2.4 Domain Services — services/app/services/
File	Role	Key Classes/Functions	Status
attendance/calculator.py (677, 2f)	Attendance calculation engine — % per subject, condonation-adjusted	AttendanceCalculator, _bulk_section_stats	✅ Working (tested)
attendance/summary.py (477, 9f)	Summary/alerts engine, Redis-cached	6 dataclasses	✅ Working
enrollment/enrollment.py (928, 18f)	Largest service — face enrolment pipeline, FAISS publish	Redis publish on index update	🔲 Untested
enrollment/students_v2.py (617, 5f)	Bulk XLSX student import	dept/guardian resolution	✅ Working (tested)
enrollment/face_augmentation.py (102, 2f)	Augmentation fallback	—	✅ Working (tested)
faiss/section_faiss.py (615, 19f)	Section-scoped FAISS index mgmt, Redis pub/sub subscriber	—	⚠️ Partial — logs reconnect warnings when Redis blips
timetable/timetable.py (711, 10f)	Timetable import + auto-session automation	—	✅ Working
timetable/timetable_v2.py (723, 9f)	v2 XLSX import + session generation	holiday-aware	✅ Working
timetable/holidays.py (288, 7f)	Holiday calendar	—	✅ Working
timetable/solver.py (181)	OR-Tools CP-SAT timetable solver	ORToolsTimetableSolver	🔲 Untested — no route reaches it
reporting/report_phase2.py (850, 14f)	XLSX report generation	openpyxl	✅ Working
reporting/report.py (408, 3f)	Legacy XLSX reports	—	⚠️ Partial — superseded
2.5 Worker & Models
File	Role	Findings	Status
workers/redis_consumer.py (288, 4f)	Redis Streams consumer — attendance_stream → attendance_records	xgroup_create(mkstream=True) runs only at startup; the retry loop never re-creates the group, so a lost group error-loops indefinitely until manual restart	⚠️ Partial
models/schemas.py (406)	Core Pydantic schemas	AuditLogOut.id was UUID vs integer column → 500 (fixed)	✅ Working
models/schemas_phase2.py (587)	Phase-2 schemas, 8 enums	—	✅ Working
models/schemas_v2.py (188)	Phase-1 timetable/student schemas	—	✅ Working
utils/face_align.py (31)	Bridge re-export to src/	—	✅ Working
2.6 Recognition Pipeline — src/ (28 files, 7,618 lines)
File	Role	Status
main_pipeline.py (841)	Edge orchestrator — EdgePipeline, CameraPipeline, TimetableSession	❌ Broken (environmental) — /dev/video0 unavailable in container; 60s reconnect backoff loop
vision/faiss_search.py (776)	FAISS index search, batch search	✅ Working (tested)
vision/detector.py (456)	SCRFD face detection	✅ Working (tested)
vision/quality.py (227)	Face quality scoring	✅ Working (tested)
vision/enhancement.py (221, 10f)	Illumination normalisation	✅ Working (tested)
vision/liveness.py (96)	Temporal liveness	✅ Working (tested)
vision/alignment.py (96, 3f)	5-point similarity alignment	✅ Working
vision/engagement.py (104)	RTMPose engagement analysis	🔲 Untested
recognition/ensemble.py (444)	Dual-model ensemble matcher	✅ Working (tested)
recognition/farl.py (176)	FaRL ONNX backbone	✅ Working (tested)
recognition/recognizer.py (154)	InsightFace / MobileFaceNet / ArcFace	✅ Working
tracking/tracker.py (368)	ByteTrack MOT	✅ Working (tested)
tracking/capture.py (187)	Multi-camera RTSP capture	❌ Broken (environmental)
tracking/multi_cam_fusion.py (81)	Cross-camera re-ID	🔲 Untested
core/event_sender.py (429)	Redis xadd event producer	⚠️ Partial — correct, but no events produced
core/sync.py (514)	Edge sync client, FAISS OTA	🔲 Untested
core/metrics.py (434, 11f)	Prometheus exporter + health server	✅ Working — :9100/metrics healthy
core/mobile_bridge.py (606, 4f)	Mobile selfie attendance HTTP bridge	🔲 Untested
core/edge_daemon.py (111, 8f), edge_tools.py (44)	Self-healing daemon	🔲 Untested
core/attestation.py (67)	Ed25519 device attestation	🔲 Untested
core/crypto.py (42), ota_index_manager.py (101)	AES-GCM, atomic OTA + rollback	🔲 Untested
decision/evidence.py (252), evidence_logger.py (111), review_queue.py (248), vlm_reviewer.py (379)	Evidence engine, structured logger, borderline review queue, VLM judge	✅ Working (evidence/review tested) · VLM 🔲
benchmark.py (53)	Benchmark stub	⚠️ Partial — explicit stub
2.7 AI/Agent Subsystem — services/app/ai/ (62 files, 10,298 lines)
Group	Files	Role	Status
agents/ (7)	supervisor, vlm_judge, od_verifier, substitute_dispatcher, dispute_resolver, dpdp_erasure, student_rag	LangGraph state machines (Agents 1–7)	🔲 Untested — no route coverage
agent/ (5)	executor (450), state, memory, recovery, scheduler	Job orchestration, DB-backed state, orphan reaper	⚠️ Partial
tools/face/ (4)	tools_face (1062), face_processor (749), faiss_tools (601), faiss_backend_tools	Face/FAISS tool suite	🔲 Untested
tools/enrollment/ (4)	enrollment_pipeline (627), csv_importer (428), tools_enrollment, macro_tools	Enrolment tooling	⚠️ Partial
tools/reporting/ (4)	quality_tools (499), tools_validation, tools_reporting, macro_quality	Quality/validation tools	✅ Working (tested)
tools/ops/ (9)	cicd, docker_compose, edge_deployment, environment, health_check, prometheus, troubleshooting, database, edge_metrics	Ops agent tools that can run Docker/CI/migrations	⚠️ Partial — 🔴 powerful side-effecting tools; gated only by ToolRBACGuard
guardrails/ (3)	rbac_guard, pii_redactor, relevance (prompt-injection blocker)	Agent safety layer	⚠️ Partial — untested guardrails
observability/, memory/, cache/, evals/, mcp/, models/, utils/ (14)	Tracer, evaluator, episodic memory, semantic cache, golden-set runner, MCP adapter, LLM client, sanitizer, validators	Support layer	🔲 Untested
tools/od_tools.py (76)	OD document OCR	⚠️ Partial — marked STUB: /Production fallbacks for PDF parsing	
2.8 Standalone Compliance Agent — agents/attendance-compliance-agent/ (38 files)
File	Routes	Guards	Status
routers/attendance.py (97, 5f)	mark, session, calculate, calculate-section, defaulters	NONE	❌ Broken — not deployed
routers/od_routes.py (116, 7f)	6 OD workflow routes	NONE	❌ Broken
routers/condonation_routes.py (113, 7f)	6 condonation routes	NONE	❌ Broken
routers/timetable_routes.py (163, 7f)	5 slot/session routes	NONE	❌ Broken
routers/students.py (67), subjects.py (61), holidays_routes.py (77), reports_routes.py (55)	14 routes	NONE	❌ Broken
🔴 Critical Security Issue — all 38 endpoints are entirely unauthenticated. The service is absent from both compose files, so it is not currently reachable; the main API's proxy injects X-User-Id/X-User-Role headers that the upstream never validates. Deploying this service on any reachable port exposes full attendance/OD/condonation write access to anonymous callers.

2.9 Database — PostgreSQL (39 tables, 17 migrations)
Aspect	Detail	Status
Migrations	0000_core_schema → 0016_langgraph_checkpointing (17 files, linear)	✅ Working
Live tables	39 incl. students, users, sessions, attendance_events, attendance_records, od_requests, condonation_requests, audit_log, agent_jobs, checkpoints	✅ Working
Seed	init.sql — admin + edge key + rooms; students were never seeded (root cause of the login failure) — now fixed	✅ Working
SQL safety	27 f-string SQL sites reviewed — all parameterised (:named) or hardcoded allowlists. No SQL injection found.	✅ Working
⚠️ Data integrity	students table has 3 rows; 22CS1A0541 was created by the auth-bypass code, not a seed	⚠️ Partial
2.10 Infrastructure & CI/CD
Docker Compose
Service	Image	Port (all bound to 127.0.0.1 ✅)	Status
sc_api	smartclass/api	8000	✅ Healthy
sc_frontend	smartclass/frontend	5173→3000	✅ Healthy
sc_postgres	postgres:16-alpine	5433	✅ Healthy
sc_redis	redis:7-alpine	6379	✅ Healthy
sc_prometheus	smartclass/prometheus	9090	✅ Healthy
sc_edge	smartclass/edge	9100, 8090	⚠️ Partial — healthy on metrics, camera dead
sc_api_worker	smartclass/api-worker	—	❌ Broken — inherits HEALTHCHECK curl :8000/health from Dockerfile.prod:99 but runs no HTTP server → permanently unhealthy
compliance agent	—	absent	❌ Not deployed — COMPLIANCE_AGENT_URL dangles
GitHub Actions — 12 workflows, all recent runs green
Workflow	Jobs	Status
ci-enhanced.yml (129)	setup-deps → lint, security, test-unit → build → test-integration → report	✅ Passing
reusable-lint.yml (83)	ruff (gating) + bandit || true + eslint || true	⚠️ Partial
reusable-test-unit.yml (61)	pytest + coverage (gating)	✅ Passing
reusable-test-integration.yml (72)	Postgres + Redis integration	✅ Passing
reusable-security.yml (36)	bandit + safety — both || true	❌ Broken as a gate
reusable-build-images.yml (128)	buildx + Trivy continue-on-error: true	⚠️ Partial
reusable-setup-deps.yml (62)	dependency cache	✅ Passing
eap-ci-cd.yml (241)	validate, security-scan, test, build	⚠️ Partial
eap-vv-campaign.yml (129)	lint, vv-test	⚠️ Partial
eap-base-image.yml (74)	GPU base image	✅ Passing
smartclass-enrollment-augmentation.yml (157)	validate, test, build	✅ Passing
cleanup-cache.yml (100)	scheduled cache cleanup	✅ Passing
🔴 Critical finding — CI is green but barely gating:

No TypeScript typecheck exists in any workflow — npm run build is vite build (no tsc), so the 4 type errors sit on main undetected.
Frontend ESLint is npm run lint || true.
Every security scan is non-gating: bandit (×5), safety, Trivy (×2), TruffleHog secret detection, mypy.
eap-ci-cd.yml and eap-vv-campaign.yml lint pipeline/ hub/ utils/ — these directories do not exist; edge/ and monitoring/ contain 0 Python files. Masked by || true, so both workflows perform zero Python analysis while reporting success.
Phase 2 Summary
Status	Files	Notes
✅ Working	84	Auth/RBAC, attendance engine, student portal, timetable, reports
⚠️ Partial	41	Legacy duplicates, non-gating CI, consumer resilience, stubs
❌ Broken	14	Compliance agent (unauth, undeployed), worker healthcheck, edge camera, FAISS path mismatch
🔲 Untested	91	AI/agent subsystem (62), hardware paths, ops tooling
Correction to my own work: while auditing I found my earlier require_role change had (a) broken 3 agent tests by moving the auth seam and (b) silently granted students access to 3 endpoints the original code never allowed. I reverted require_role to a strictly staff-only gate — full suite now 479 passed, live RBAC 24/24. I also caused the attendance_stream consumer group loss via a FLUSHDB during lockout testing at 12:31; the group is restored and verified (1 consumer, 0 pending).

Now writing Phase 3. First let me check the existing README so I don't destroy it: