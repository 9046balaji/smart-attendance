# Repository Map — Core, Models, Workers, Utils, & Services

> **Part 1 of 3** — This file documents core configuration, data models, workers, utility modules, and core attendance, FAISS, reporting, and timetable service components in `services/app/`.
> See `service_folder_map_2.md` for all API router modules (`services/app/api/routers/`).
> See `service_folder_map_3.md` for AI agent modules (`services/app/ai/`) and enrollment services (`services/app/services/enrollment/`).

---

## 📂 Core & Application Entry

### 📍 `services/app/__init__.py`
* **Functionality:** Package initialization file marking `services/app` as a Python package.
* **Key Dependencies:** None
* **Functions:** None

### 📍 `services/app/main.py`
* **Functionality:** Central FastAPI application entry point. Configures application lifecycle (lifespan), CORS and security headers middleware, rate limiting, Prometheus instrumentation, route registrations across all submodules, and lightweight Docker health check endpoints.
* **Key Dependencies:** `fastapi`, `slowapi`, `sqlalchemy`, `asyncio`, `logging`, `contextlib`
* **Functions:**
  * `lifespan(app: FastAPI)`: Async context manager running at startup and shutdown to preload models, start the Redis stream consumer and timetable scheduler, subscribe to FAISS updates, and clean up connection pools.
  * `security_headers(request: Request, call_next)`: Middleware injecting HTTP security headers (e.g. X-Content-Type-Options, X-Frame-Options).
  * `list_devices(current_user, db)`: Retrieves active edge device indicators.

### 📍 `services/app/core/config.py`
* **Functionality:** Loads and validates application settings from environment variables and `.env` files using Pydantic Settings.
* **Key Dependencies:** `pydantic`, `pydantic_settings`, `typing`
* **Functions:**
  * `_fix_db_url(v: str) -> str`: Normalizes database connection URLs to ensure compatibility with PostgreSQL and the asyncpg driver.

### 📍 `services/app/core/constants.py`
* **Functionality:** Defines academic constants, timetable slot timing structures, branch code mappings, timezone settings, and VFSTR student registration code parsers.
* **Key Dependencies:** `re`, `datetime`
* **Functions:**
  * `python_weekday_to_dow(weekday: int) -> int`: Maps Python standard weekday integers to academic database day indices.
  * `parse_student_id(student_id: str) -> dict`: Validates and parses VFSTR student IDs into admission year, branch, and section components.

### 📍 `services/app/core/crypto.py`
* **Functionality:** Provides AES-256-GCM encryption and decryption utilities to secure FAISS vector index artifacts and sensitive files both in memory and on disk.
* **Key Dependencies:** `cryptography`, `os`
* **Functions:**
  * `encrypt_bytes(plaintext: bytes, key: bytes) -> bytes`: Encrypts plaintext bytes using AES-256-GCM with a random nonce.
  * `decrypt_bytes(payload: bytes, key: bytes) -> bytes`: Decrypts a nonce-prefixed ciphertext byte string.
  * `encrypt_file(input_path: str, output_path: str, key: bytes) -> None`: Encrypts a file on disk and writes ciphertext.
  * `decrypt_to_memory(file_path: str, key: bytes) -> bytes`: Reads an encrypted file and returns decrypted plaintext bytes in memory.

### 📍 `services/app/core/database.py`
* **Functionality:** Configures the asynchronous SQLAlchemy database engine, session factory (`async_sessionmaker`), and FastAPI session dependency.
* **Key Dependencies:** `sqlalchemy.ext.asyncio`, `app.core.config`
* **Functions:**
  * `get_db() -> AsyncGenerator[AsyncSession, None]`: Async generator yielding a database session for FastAPI endpoints.

### 📍 `services/app/core/lazy.py`
* **Functionality:** Provides thread-safe deferred module loading proxies (`lazy_import`) and callable stubs (`lazy_callable`) to prevent heavy native libraries (`cv2`, `faiss`, `pandas`, `openpyxl`) from allocating memory at startup across Uvicorn worker processes.
* **Key Dependencies:** `importlib`, `types`, `threading`
* **Functions:**
  * `lazy_import(name: str)`: Wraps a module in a `_LazyModuleProxy` loaded upon first attribute lookup.
  * `lazy_callable(module_name: str, callable_name: str)`: Returns a wrapper deferring callable resolution until execution.

### 📍 `services/app/core/model_registry.py`
* **Functionality:** Manages process-local in-memory lifecycle for deep learning models (ONNX Runtime sessions for SCRFD and MobileFaceNet/AdaFace) with reference-counted active leases, automated idle TTL eviction (600s), and glibc heap defragmentation (`malloc_trim`).
* **Key Dependencies:** `asyncio`, `time`, `logging`, `ctypes`
* **Functions:**
  * `get_model_registry()`: Singleton getter for the active process model registry.
  * `acquire(model_id: str)`: Increments lease count and retrieves active model instance.
  * `release(model_id: str)`: Decrements lease count and marks last used timestamp for eviction sweeper.
  * `start_idle_sweeper()`: Background task periodically evicting expired models and trimming native heap.

### 📍 `services/app/core/rate_limiter.py`
* **Functionality:** Configures the application-wide SlowAPI rate limiter instance using remote client IP addressing.
* **Key Dependencies:** `slowapi`
* **Functions:** None

### 📍 `services/app/core/runtime.py`
* **Functionality:** Manages the process-wide lifecycle and lazy initialization of the async Redis connection pool (`redis.asyncio`).
* **Key Dependencies:** `redis.asyncio`, `app.core.config`
* **Functions:**
  * `get_redis() -> aioredis.Redis`: Lazily initializes and returns the shared async Redis client.
  * `close_redis() -> None`: Gracefully closes the Redis connection pool.

### 📍 `services/app/core/security.py`
* **Functionality:** Handles Argon2id password hashing, JWT access/refresh token generation and verification, Redis token blacklisting, brute-force login lockout throttling, role-based access control (RBAC), department scope enforcement, edge API key validation, HMAC signature signing for events, and audit logging.
* **Key Dependencies:** `jwt`, `fastapi`, `pwdlib`, `sqlalchemy`, `hashlib`, `hmac`, `secrets`, `redis.asyncio`
* **Functions:**
  * `hash_password(plain: str) -> str`: Hashes plain passwords using Argon2id.
  * `verify_password(plain: str, hashed: str) -> bool`: Verifies a password against an Argon2id hash.
  * `create_access_token(data: dict, expires_delta=None) -> str`: Issues signed JWT access tokens.
  * `create_refresh_token(data: dict) -> str`: Issues long-lived refresh tokens.
  * `decode_token(token: str) -> dict`: Validates JWT signature and expiry.
  * `blacklist_token(jti: str, ttl_seconds: int)`: Adds revoked JWT JTI to Redis blacklist.
  * `is_token_blacklisted(jti: str) -> bool`: Checks if a JWT JTI is revoked.
  * `get_current_user(...)`: Dependency that resolves current user from JWT.
  * `require_role(*roles: str)`: Dependency factory for RBAC role verification with strict role normalization and aliasing.
  * `enforce_department_scope(...)`: Enforces department access permissions with fail-closed checks.
  * `assert_not_locked_out(scope, identity, request)`: Redis-backed rate check raising 429 after exceeding max failed login budget.
  * `record_login_failure(scope, identity, request)`: Increments failed attempt counter with expiration.
  * `clear_login_failures(scope, identity, request)`: Clears failed attempt counters upon successful authentication.
  * `verify_edge_api_key(...)`: Validates incoming edge device API keys.
  * `write_audit_log(...)`: Writes security and administrative audit records to PostgreSQL.

---

## 📂 Models & Schemas

### 📍 `services/app/models/schemas.py`
* **Functionality:** Pydantic validation schemas for core entity operations, attendance events, sessions, devices, users, dashboard statistics, timetable imports, and authentication requests.
* **Key Dependencies:** `pydantic`, `datetime`, `typing`, `uuid`
* **Functions / Schemas:**
  * `validate_password_strength(cls, v: str) -> str`: Enforces password complexity rules.
  * `AuditLogOut`: Pydantic model for audit log API responses (configured with `id: int` to match PostgreSQL `bigserial`).
  * `SessionOut`: Updated with `substitute_faculty_id` to include substitute faculty mapping in session responses.
  * `SessionSubstituteIn`: Schema validating input for substitute faculty assignment.

### 📍 `services/app/models/schemas_phase2.py`
* **Functionality:** Pydantic models and Enums for Phase 2 feature extensions: On-Duty (OD) approvals, condonation requests, MOOC credit tracking, exam eligibility reports, and student portal request payloads.
* **Key Dependencies:** `pydantic`, `datetime`, `decimal`, `enum`, `typing`
* **Functions / Schemas:**
  * `StudentODRequestIn`: Input schema for student portal OD request submission.
  * `require_reason_on_reject(self)`: Validates rejection reason presence on OD requests.
  * `CondonationRequestCreate`: Extended with `condonation_ground` selection (ill-health, social, sports, placement, other).
  * `CondonationRequestOut`: Updated with `condonation_ground` to track structured application reasons.

### 📍 `services/app/models/schemas_v2.py`
* **Functionality:** Pydantic v2 data schemas for timetable slot definitions, bulk student imports, session generation ranges, and holiday management.
* **Key Dependencies:** `pydantic`, `datetime`, `typing`
* **Functions:**
  * `SessionGenerateRequest.to_date_after_from(...)`: Ensures date range start precedes end date.

---

## 📂 Utilities & Workers

### 📍 `services/app/utils/face_align.py`
* **Functionality:** Utility module resolving project import paths dynamically to re-export face alignment functions from the shared source tree.
* **Key Dependencies:** `sys`, `pathlib`
* **Functions:** None

### 📍 `services/app/workers/redis_consumer.py`
* **Functionality:** Background worker running a Redis Stream consumer loop. Listens for edge attendance recognition events (`XREADGROUP`), verifies HMAC signatures and event hashes, deduplicates, resolves custom session IDs to UUIDs, inserts present attendance records, and persists events in PostgreSQL.
* **Key Dependencies:** `redis.asyncio`, `asyncio`, `hashlib`, `json`, `logging`, `sqlalchemy`, `app.api.routers.attendance.webhook_routes`
* **Functions:**
  * `_build_event_hash(evt: dict) -> str`: Computes deterministic SHA-256 hash for event deduplication.
  * `_consume(pool: aioredis.Redis) -> None`: Streams events from Redis, maps session IDs to UUIDs, registers edge keys, and commits present/event records to PostgreSQL.
  * `start_redis_consumer() -> None`: Starts the background streaming loop.
  * `stop_redis_consumer() -> None`: Signals the background worker to terminate.

---

## 📂 Core Business Services

### 📍 `services/app/services/attendance/calculator.py`
* **Functionality:** R22 academic attendance calculation engine. Computes student session percentages adjusted for lateral-entry start dates, approved On-Duty (OD) sessions (evaluated via database `'od_present'` records), and condonation records. Determines exam eligibility (Eligible, Conditional, Barred).
* **Key Dependencies:** `sqlalchemy`, `decimal`, `datetime`, `logging`
* **Functions:**
  * `_pct(attended: int, total: int) -> Decimal`: Calculates percentage rounded to 2 decimal places using `ROUND_HALF_UP`.
  * `get_student_subject_summary(...)`: Computes lecture/tutorial/practical attendance breakdown for a single student and subject (utilizes DB records directly for OD).
  * `get_student_full_summary(...)`: Aggregates semester-wide subject attendance for a student.
  * `get_section_summary(...)`: Summarizes section-level student attendance metrics.
  * `get_defaulter_list(...)`: Filters students falling below specific percentage thresholds (e.g. 75%).
  * `calculate_exam_eligibility(...)`: Determines exam eligibility status and session shortfall count.

### 📍 `services/app/services/attendance/summary.py`
* **Functionality:** Provides functions for calculating section attendance summaries (supporting lateral-entry student filtering), computing automatic absent insertions on session conclusion, generating low-attendance alerts, and caching summary results in Redis.
* **Key Dependencies:** `sqlalchemy`, `redis.asyncio`, `dataclasses`, `datetime`
* **Functions:**
  * `compute_attendance_summary(...)`: Queries DB to aggregate subject attendance per student, respecting lateral entry dates.
  * `get_cached_summary(...)` / `set_cached_summary(...)`: Manages Redis caching for section summaries.
  * `invalidate_summary_cache(...)`: Flushes Redis cache entries for a given department, year, and section.
  * `compute_absent_insertions(...)`: Backfills absent records for enrolled students missing recognition events when a session ends.
  * `get_attendance_alerts(...)`: Generates alert lists for students below attendance thresholds.

### 📍 `services/app/services/faiss/section_faiss.py`
* **Functionality:** Manages section-scoped FAISS vector indices for localized face recognition. Supports creating, searching, updating, compacting, and deleting section index files. Subscribes to Redis pub/sub for real-time index rebuilds.
* **Key Dependencies:** `faiss`, `numpy`, `redis`, `sqlalchemy`, `threading`, `logging`
* **Functions:**
  * `add_to_section_faiss(...)`: Adds a 512-D face embedding to a section index.
  * `search_in_section(...)`: Performs k-nearest-neighbor search in a section index.
  * `build_section_index_from_master(...)`: Rebuilds a section FAISS index using vector data from the master enrollment index.
  * `subscribe_to_faiss_updates(...)`: Listens to Redis pub/sub channels for real-time section index updates.

### 📍 `services/app/services/reporting/report.py`
* **Functionality:** In-memory Excel workbook (.xlsx) generator using OpenPyXL. Builds styled attendance log tables and multi-header summary matrix reports.
* **Key Dependencies:** `openpyxl`, `io`, `datetime`
* **Functions:**
  * `generate_xlsx(rows: list[dict], title: str) -> bytes`: Generates styled XLSX sheet for attendance event logs.
  * `generate_summary_report(summary_data) -> bytes`: Generates matrix summary report with cell formatting and percentage fills.

### 📍 `services/app/services/reporting/report_phase2.py`
* **Functionality:** Generates university-formatted multi-sheet Excel reports (.xlsx) complete with VFSTR letterhead styling, percentage-based color coding (green/yellow/red), section summaries, defaulter lists, faculty load analysis, and exam eligibility rosters.
* **Key Dependencies:** `openpyxl`, `decimal`, `io`, `datetime`
* **Functions:**
  * `generate_section_attendance_report(...)`: Creates multi-sheet section attendance report workbook.
  * `generate_defaulter_report(...)`: Generates report segregating barred and at-risk students.
  * `generate_faculty_load_report(...)`: Compares scheduled vs conducted class hours per faculty.
  * `generate_semester_summary_report(...)`: Generates multi-sheet workbook tailored for Exam Cell submission.
  * `generate_exam_eligibility_report(...)`: Generates exam eligibility rosters.

### 📍 `services/app/services/timetable/holidays.py`
* **Functionality:** CRUD logic for the institutional holiday calendar. Supports individual holiday creation, bulk CSV/XLSX imports, holiday deletion, and automated cancellation of scheduled sessions on holiday dates.
* **Key Dependencies:** `sqlalchemy`, `openpyxl`, `io`, `datetime`
* **Functions:**
  * `create_holiday(...)`: Creates/updates a holiday record and optionally cancels overlapping sessions.
  * `import_holidays_bulk(...)`: Processes bulk holiday imports from CSV or XLSX files.
  * `list_holidays(...)`: Retrieves holidays within date ranges or campus filters.
  * `delete_holiday(...)`: Removes a holiday entry.

### 📍 `services/app/services/timetable/timetable.py`
* **Functionality:** Legacy timetable parser and session generator. Parses ACSE-style XLSX timetables, upserts slot definitions into PostgreSQL, queries daily schedules, and provides background worker functions for daily session creation.
* **Key Dependencies:** `openpyxl`, `sqlalchemy`, `asyncio`, `re`, `datetime`
* **Functions:**
  * `parse_timetable_xlsx(...)`: Parses weekly timetable grids from XLSX files.
  * `upsert_timetable_slots(...)`: Persists parsed timetable slots to the database.
  * `get_today_schedule(...)`: Returns today's active slots for a section.
  * `create_sessions_from_timetable(...)`: Generates session records for a given date.
  * `session_scheduler(...)`: Background loop that periodically triggers session creation.

### 📍 `services/app/services/timetable/timetable_v2.py`
* **Functionality:** V2 structured timetable parser and manager. Parses V2 pipe-delimited and structured XLSX schedules, resolving faculty, subject, and room relations dynamically. Generates multi-day academic session ranges.
* **Key Dependencies:** `openpyxl`, `sqlalchemy`, `difflib`, `datetime`
* **Functions:**
  * `parse_timetable_xlsx_v2(...)`: Parses V2 structured XLSX timetable files.
  * `store_timetable_slots_v2(...)`: Persists V2 slots with dynamic relation resolution.
  * `generate_sessions_for_range(...)`: Generates sessions across arbitrary date ranges.
  * `get_timetable_week(...)`: Retrieves weekly slot matrix for a section.

### 📍 `services/app/services/timetable/solver.py`
* **Functionality:** Google OR-Tools CP-SAT scheduling constraint solver. Solves substitute faculty allocation constraints during unplanned teacher absences, matching workloads, schedule slots, and subject expertise.
* **Key Dependencies:** `ortools.sat.python.cp_model`, `numpy`, `logging`
* **Classes / Functions:**
  * `ORToolsTimetableSolver`: Exposes `solve_substitution(affected_slots, candidate_faculty, weekly_workloads, domain_overlaps) -> dict` returning scheduling verdict and allocations map.

