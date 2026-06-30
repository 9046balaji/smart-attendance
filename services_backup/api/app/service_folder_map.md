# Repository Map — services/api/app

### 📍 `services/api/app/config.py`
* **Functionality:** Loads and validates the application settings from environment variables and `.env` files using Pydantic.
* **Key Dependencies:** `typing`, `pydantic`, `pydantic_settings`
* **Functions:**
  * `_fix_db_url(v: str) -> str`: Validates and normalizes database connection URLs to ensure compatibility with PostgreSQL and the asyncpg driver.

### 📍 `services/api/app/database.py`
* **Functionality:** Configures the asynchronous SQLAlchemy database engine and session factory for database communication.
* **Key Dependencies:** `sqlalchemy`, `.config`
* **Functions:**
  * `get_db() -> AsyncGenerator[AsyncSession, None]`: Yields an async SQLAlchemy database session to be used as a FastAPI dependency.

### 📍 `services/api/app/rate_limiter.py`
* **Functionality:** Provides a shared SlowAPI limiter instance to restrict client request rates based on IP address.
* **Key Dependencies:** `slowapi`
* **Functions:** None

### 📍 `services/api/app/crypto_utils.py`
* **Functionality:** Implements helper utilities using AES-256-GCM encryption and decryption to secure FAISS artifacts in-memory and on-disk.
* **Key Dependencies:** `os`, `cryptography`
* **Functions:**
  * `encrypt_bytes(plaintext: bytes, key: bytes) -> bytes`: Encrypts a plaintext byte string using AES-256-GCM and prepends a randomly generated nonce.
  * `decrypt_bytes(payload: bytes, key: bytes) -> bytes`: Decrypts a nonce-prefixed ciphertext byte string using AES-256-GCM.
  * `encrypt_file(input_path: str, output_path: str, key: bytes) -> None`: Encrypts the contents of a file on disk and writes the nonce-prefixed ciphertext to an output path.
  * `decrypt_to_memory(file_path: str, key: bytes) -> bytes`: Reads an encrypted file and decrypts its contents directly into memory as bytes.

### 📍 `services/api/app/face_align.py`
* **Functionality:** Resolves the project paths dynamically to re-export the face alignment function from the shared source folder.
* **Key Dependencies:** `sys`, `pathlib`, `src`
* **Functions:** None

### 📍 `services/api/app/runtime.py`
* **Functionality:** Manages the process-wide lifecycle and lazy initialization of the async Redis connection pool.
* **Key Dependencies:** `redis.asyncio`, `.config`
* **Functions:**
  * `get_redis() -> aioredis.Redis`: Lazily initializes and returns the shared async Redis connection.
  * `close_redis() -> None`: Closes the shared Redis connection pool if it has been initialized.

### 📍 `services/api/app/constants.py`
* **Functionality:** Holds schedule timings, program branch mappings, timezone definitions, and parse tools for student registration codes.
* **Key Dependencies:** `re`, `datetime`
* **Functions:**
  * `python_weekday_to_dow(weekday: int) -> int`: Maps standard Python weekdays to academic database slot day indices.
  * `parse_student_id(student_id: str) -> dict`: Validates and parses VFSTR student IDs into their constituent components such as admission year, branch, and section.

### 📍 `services/api/app/auth.py`
* **Functionality:** Handles JWT access/refresh token operations, role-based access control, edge API key validation, canonical event payload HMAC signing, and writes action logs to the database audit trails.
* **Key Dependencies:** `hashlib`, `hmac`, `json`, `logging`, `secrets`, `datetime`, `typing`, `jwt`, `fastapi`, `pwdlib`, `sqlalchemy`
* **Functions:**
  * `hash_password(plain: str) -> str`: Hashes a plain password using Argon2id algorithm.
  * `verify_password(plain: str, hashed: str) -> bool`: Verifies a plain password against an Argon2id hash.
  * `create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str`: Generates a JWT access token containing a custom expiry time, token ID, and subject.
  * `create_refresh_token(data: dict) -> str`: Generates a long-lived JWT refresh token.
  * `decode_token(token: str) -> dict`: Decodes and validates a JWT token; raises HTTP 401 exceptions on expiration or signature invalidation.
  * `get_jti_remaining_ttl(payload: dict) -> int`: Computes the remaining lifetime of a token in seconds for caching blacklist entries.
  * `blacklist_token(jti: str, ttl_seconds: int) -> None`: Revokes a token ID by storing it in the Redis blacklist.
  * `is_token_blacklisted(jti: str) -> bool`: Checks if a token ID exists in the Redis blacklist.
  * `get_current_user(token: str = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db))`: FastAPI dependency that decodes JWT, verifies it is not revoked, and fetches the matching user.
  * `require_role(*roles: str)`: FastAPI dependency factory that restricts route access to specific roles.
  * `enforce_department_scope(current_user, requested_dept: str)`: Raises HTTP 403 if user department restrictions are violated.
  * `verify_edge_api_key(api_key: Optional[str] = Security(api_key_header), db: AsyncSession = Depends(get_db))`: Validates and registers last-used access from edge node requests.
  * `canonical_event_payload(payload: dict) -> bytes`: Generates a canonical representation of an event payload for signing.
  * `compute_event_signature(payload: dict, key_material: str) -> str`: Computes HMAC-SHA256 signature for a payload.
  * `verify_event_signature(payload: dict, key_material: str, signature: str) -> bool`: Verifies whether an incoming event signature matches expectations.
  * `write_audit_log(db: AsyncSession, user_id, action: str, resource: str, resource_id=None, details: Optional[dict] = None, request: Optional[Request] = None)`: Writes an audit row into the database table detailing the execution event.

### 📍 `services/api/app/attendance_calculator.py`
* **Functionality:** Implements the R22 attendance calculation engine, adjusting student attendance metrics for lateral-entry enrollment dates, HOD-approved On-Duty (OD) records, and approved condonation sessions.
* **Key Dependencies:** `logging`, `collections`, `datetime`, `decimal`, `typing`, `sqlalchemy`, `.schemas_phase2`
* **Functions:**
  * `_pct(attended: int, total: int) -> Decimal`: Computes percentage rounded to two decimal places using standard mathematical rounding (ROUND_HALF_UP).
  * `_bulk_section_stats(dept_id: int, year: int, section: str, from_date: Optional[date] = None, to_date: Optional[date] = None, semester: Optional[int] = None, student_ids: Optional[list[str]] = None) -> list`: Queries the database for student, subject, session-type, and session counts matching filters.
  * `_build_subject_summary_from_rows(student_id: str, subject_id: int, rows: list, condoned_sessions: int = 0) -> SubjectAttendanceSummary`: Aggregates database session/attendance counts into lecture/tutorial/practical breakdown totals.
  * `get_student_subject_summary(student_id: str, subject_id: int, from_date: Optional[date] = None, to_date: Optional[date] = None, include_od: bool = True, include_condonation: bool = True) -> SubjectAttendanceSummary`: Resolves attendance summary details for a single student and subject.
  * `get_student_full_summary(student_id: str, semester: int, from_date: Optional[date] = None, to_date: Optional[date] = None) -> list[SubjectAttendanceSummary]`: Computes attendance summaries across all enrolled subjects for a student within a given semester.
  * `get_section_summary(department_code: str, year: int, section: str, semester: int, from_date: Optional[date] = None, to_date: Optional[date] = None) -> list[StudentSectionRow]`: Summarizes student and subject attendance breakdown rows for an entire academic class section.
  * `get_defaulter_list(department_code: Optional[str] = None, year: Optional[int] = None, section: Optional[str] = None, threshold: float = 75.0, semester: Optional[int] = None) -> list[DefaulterRecord]`: Identifies all active students with overall or subject-specific attendance percentages below the specified threshold.
  * `calculate_exam_eligibility(student_id: str, subject_id: int, semester: int) -> EligibilityResult`: Evaluates exam eligibility status (eligible, conditional, or barred) and calculates any shortfall session quantities.

### 📍 `services/api/app/holidays.py`
* **Functionality:** Provides CRUD operations for managing the campus holiday calendar, including bulk imports from CSV and XLSX formats, validation of holiday types, and cancellation of conflicting class sessions.
* **Key Dependencies:** `io`, `logging`, `datetime`, `sqlalchemy`, `openpyxl`
* **Functions:**
  * `create_holiday(db: AsyncSession, campus_id: int, holiday_date: date, name: str, holiday_type: str, cancel_sessions: bool = False) -> tuple[dict, list[str]]`: Inserts or updates a single holiday record, optionally marking existing campus sessions on that date as cancelled.
  * `import_holidays_bulk(db: AsyncSession, file_bytes: bytes, filename: str) -> tuple[int, list[dict]]`: Processes bulk holiday imports from file formats, checking dates and campus code relationships.
  * `_parse_holidays_csv(file_bytes: bytes) -> list[dict]`: Helper that decodes and parses CSV formatted holiday schedules.
  * `_parse_holidays_xlsx(file_bytes: bytes) -> list[dict]`: Helper that reads active worksheet data in a streaming format from Excel files.
  * `list_holidays(db: AsyncSession, campus_id: int | None = None, from_date: date | None = None, to_date: date | None = None) -> list[dict]`: Retrieves holiday records matching campus, start, or end date filters.
  * `delete_holiday(db: AsyncSession, holiday_id: int) -> bool`: Deletes a holiday record by its database ID, returning whether a deletion occurred.

### 📍 `services/api/app/redis_consumer.py`
* **Functionality:** Implements a background stream consumer loop that reads edge attendance events from a Redis stream, validates event hashes and HMAC signatures, and writes events to PostgreSQL.
* **Key Dependencies:** `asyncio`, `hashlib`, `json`, `logging`, `.config`, `redis.asyncio`
* **Functions:**
  * `_build_event_hash(evt: dict) -> str`: Generates a unique SHA-256 hash identifying an event using device, room, student, session, camera, and timestamp attributes.
  * `_consume(pool: aioredis.Redis) -> None`: The main consumption loop reading event entries from Redis (`XREADGROUP`/`XACK`) and committing them to PostgreSQL database sessions.
  * `start_redis_consumer() -> None`: Initializes the background consumer connection and kicks off the stream parsing loop if not already running.
  * `stop_redis_consumer() -> None`: Instructs the background execution loop to terminate by setting the loop state flag to false.

### 📍 `services/api/app/main.py`
* **Functionality:** Central FastAPI entry point configuring app lifecycle management, middleware hooks for CORS and security headers, Prometheus instrumentation, rate limiting, route registration, and edge device endpoints.
* **Key Dependencies:** `asyncio`, `importlib`, `logging`, `contextlib`, `typing`, `fastapi`, `slowapi`, `sqlalchemy`, `.config`, `.database`, `.redis_consumer`, `.runtime`, `.timetable`
* **Functions:**
  * `lifespan(app: FastAPI)`: Context manager running at startup and shutdown to preload models, initiate the Redis stream consumer and timetable scheduler, subscribe to FAISS updates, and clean up connection pools.
  * `security_headers(request: Request, call_next)`: HTTP middleware injecting secure header policies (e.g. X-Content-Type-Options, X-Frame-Options) on response objects.
  * `list_devices(current_user=Depends(require_role(...)), db: AsyncSession = Depends(get_db)) -> list[DeviceOut]`: Lists active edge devices and their last-seen status indicators.

### 📍 `services/api/app/report.py`
* **Functionality:** Formats and generates custom styled Excel spreadsheet files (.xlsx) in-memory for attendance logs and subject-wise academic rosters using OpenPyXL.
* **Key Dependencies:** `io`, `datetime`, `typing`, `openpyxl`
* **Functions:**
  * `generate_xlsx(rows: list[dict], title: str = "Attendance Report") -> bytes`: Builds a styled table listing individual attendance events with column widths, borders, and color fills.
  * `generate_summary_report(summary_data: AttendanceSummaryData, institution_name: str = "...") -> bytes`: Creates a complex multi-header matrix report showing student-subject totals, class averages, and count alerts.
  * `_pct_fill(pct: float) -> PatternFill`: Returns cell coloring (red, yellow, or green) corresponding to specified threshold levels.

### 📍 `services/api/app/__init__.py`
* **Functionality:** Empty initialization file marking the app directory as a Python package.
* **Key Dependencies:** None
* **Functions:** None

### 📍 `services/api/app/schemas.py`
* **Functionality:** Defines Pydantic validation models (schemas) for attendance events, sessions, manual overrides, students, devices, dashboard stats, timetable import, and authentication.
* **Key Dependencies:** `re`, `datetime`, `typing`, `uuid`, `pydantic`
* **Functions:**
  * `validate_password_strength(cls, v: str) -> str`: Validates password complexity requirements (uppercase, lowercase, digit, special character).
  * `validate_new_password_strength(cls, v: str) -> str`: Validates the new password string for strength requirements.

### 📍 `services/api/app/schemas_phase2.py`
* **Functionality:** Provides Pydantic models and Enums for Phase 2 operations including attendance marking, condonation requests, MOOC enrollment, review cycles, and complex exam eligibility reports.
* **Key Dependencies:** `datetime`, `decimal`, `enum`, `typing`, `uuid`, `pydantic`
* **Functions:**
  * `require_reason_on_reject(self) -> ODApprovalRequest`: Ensures a rejection reason is provided when an OD request is rejected.

### 📍 `services/api/app/report_phase2.py`
* **Functionality:** Generates multi-sheet Excel workbooks for section attendance, defaulters, faculty load, and semester summaries using openpyxl, formatted with VFSTR letterhead and percentage-based color coding.
* **Key Dependencies:** `io`, `datetime`, `decimal`, `typing`, `openpyxl`, `.schemas_phase2`
* **Functions:**
  * `_pct_fill(pct: Decimal) -> tuple[PatternFill | None, Font | None]`: Returns background fill and font colors based on attendance percentage thresholds.
  * `_write_vfstr_header(ws, max_col: int, dept_code: str, year: int | None, section: str | None, semester: int | None, from_date: date | None = None, to_date: date | None = None, title: str = "") -> int`: Writes the formatted VFSTR college header block at the top of a worksheet.
  * `_apply_cell_style(cell, fill=None, font=None, border=True, align=None)`: Helper to apply openpyxl styles, borders, and alignment to a single worksheet cell.
  * `_auto_width(ws, min_width: int = 8, max_width: int = 30)`: Auto-adjusts all column widths in a worksheet based on the length of their contents.
  * `_to_bytes(wb: Workbook) -> bytes`: Serializes the openpyxl Workbook object into an in-memory byte buffer.
  * `generate_section_attendance_report(students: list[StudentSectionRow], department_code: str, year: int, section: str, semester: int, from_date: date | None = None, to_date: date | None = None) -> bytes`: Generates a multi-sheet XLSX report containing summary and L/T/P breakdown sheets along with a defaulters list.
  * `_write_summary_sheet(ws, students, all_subjects, dept, year, section, semester, from_date, to_date)`: Populates the summary sheet showing student overall percentages across all enrolled subjects.
  * `_write_type_sheet(ws, students, all_subjects, type_code, type_name, dept, year, section, semester, from_date, to_date)`: Populates a session-type sheet (Lecture, Tutorial, or Practical) with relevant percentages.
  * `_write_defaulter_summary_sheet(ws, defaulters, all_subjects, dept, year, section, semester, from_date, to_date)`: Populates a list of students with an overall attendance below 75% within the section report.
  * `generate_defaulter_report(barred: list[DefaulterRecord], at_risk: list[DefaulterRecord], department_code: str, year: int | None = None, section: str | None = None, semester: int | None = None) -> bytes`: Creates a standalone single-sheet XLSX report explicitly segregating barred and at-risk students.
  * `generate_faculty_load_report(data: list[dict[str, Any]], department_code: str, semester: int, from_date: date | None = None, to_date: date | None = None) -> bytes`: Generates a report comparing scheduled versus conducted sessions per faculty, subject, and section.
  * `generate_semester_summary_report(sections_data: dict[str, list[StudentSectionRow]], department_code: str, semester: int) -> bytes`: Generates a multi-sheet XLSX report (one sheet per section) styled for official Exam Cell submission.
  * `generate_exam_eligibility_report(data: ExamEligibilityResponse) -> bytes`: Generates a color-coded spreadsheet indicating each student's exam eligibility status per subject.
### 📍 `services/api/app/students_v2.py`
* **Functionality:** Handles bulk importation of student records from XLSX files and manages V2 face enrollment with JSONB/BYTEA encodings.
* **Key Dependencies:** `sqlalchemy`, `PIL`, `io`, `openpyxl`, `numpy`, `asyncio`, `pathlib`, `cv2`, `sqlalchemy.ext.asyncio`, `.enrollment_sections.enrollment`, `logging`, `datetime`, `json`
* **Functions:**
  * _decode_uploaded_image(...): Decodes image bytes into a BGR image array, applying EXIF orientation.
  * parse_student_import_xlsx(...): Parses student data from an XLSX file, matching aliases and normalizing values.
  * `bulk_import_students_v2(...)`: Performs an upsert of student records into the database.
  * `face_enroll_student_v2(...)`: Processes a face image, extracts embedding, and saves both JSONB and BYTEA representations.
  * list_students_v2(...): Queries and returns paginated student records based on filters.
  * _get(...): Helper to extract cell values.
  * _str(...): Helper to convert cell to string.
  * _date(...): Helper to parse date fields.
  * _bool(...): Helper to parse boolean fields.

### 📍 `services/api/app/schemas_v2.py`
* **Functionality:** Defines Pydantic v2 data models for timetable slots, student imports, session generation, and holiday management.
* **Key Dependencies:** `pydantic`, `typing`, `datetime`
* **Functions:**
  * SessionGenerateRequest.to_date_after_from(...): Pydantic validator ensuring the target end date occurs after the start date.

### 📍 `services/api/app/routes_mooc.py`
* **Functionality:** Provides endpoints for MOOC/Swayam enrollment, completion with certificates, and generating summary reports including XLSX exports.
* **Key Dependencies:** sqlalchemy, astapi, .auth, os, .schemas_phase2, 	yping, .database, io, openpyxl, .report_phase2, syncio, astapi.responses, sqlalchemy.ext.asyncio, __future__, logging, datetime, .rate_limiter
* **Functions:**
  * _now(...): Returns the current timestamp.
  * mooc_enroll(...): Enrolls a student in a specific MOOC course.
  * mooc_complete(...): Marks a MOOC enrollment as completed and attaches a completion certificate.
  * get_student_mooc(...): Retrieves the MOOC enrollment status and history for a given student.
  * mooc_summary_report(...): Computes MOOC credit completion status for students and supports JSON or XLSX export.
  * _generate_mooc_xlsx(...): Generates an Excel report of MOOC enrollments.

### 📍 `services/api/app/routes_v2.py`
* **Functionality:** Contains administrative endpoints for bulk student imports, timetable uploads, session generation, and holiday management.
* **Key Dependencies:** astapi, .auth, .holidays, .schemas_v2, .timetable_v2, 	yping, .database, .students_v2, sqlalchemy.ext.asyncio, logging, datetime
* **Functions:**
  * upload_timetable(...): Handles upload and parsing of academic timetables via XLSX files.
  * generate_sessions(...): Triggers the generation of academic sessions for a specified date range based on the timetable.
  * get_timetable(...): Retrieves the current weekly timetable for a specific department and section.
  * import_students_v2(...): Processes bulk imports of student data from an uploaded XLSX file.
  * ace_enroll_v2(...): Handles individual student face enrollment.
  * get_students_v2(...): Retrieves a paginated list of students based on filtering criteria.
  * create_holiday_endpoint(...): API endpoint to define a new holiday.
  * import_holidays_endpoint(...): API endpoint to bulk import holidays from a file.
  * get_holidays(...): API endpoint to list currently configured holidays.
  * 
emove_holiday(...): API endpoint to delete a specific holiday.

### 📍 `services/api/app/routes_phase2.py`
* **Functionality:** Contains core attendance engine endpoints for marking attendance, overrides, OD/condonation requests, and generating academic reports.
* **Key Dependencies:** sqlalchemy, astapi, .auth, .attendance_calculator, os, decimal, 	yping, .database, io, .report_phase2, .schemas_phase2, syncio, astapi.responses, sqlalchemy.ext.asyncio, __future__, logging, datetime, .rate_limiter
* **Functions:**
  * _now(...): Returns the current timestamp.
  * _serialize_od_request(...): Converts an OD request database model into a dictionary.
  * _serialize_condonation_request(...): Converts a condonation request database model into a dictionary.
  * mark_attendance(...): Records attendance for a specific session.
  * mark_attendance_bulk(...): Bulk records attendance across multiple sessions or students.
  * override_attendance(...): Manually overrides existing attendance records.
  * get_student_summary(...): Retrieves detailed attendance summaries for a specific student.
  * get_section_summary(...): Retrieves attendance summaries for an entire section.
  * get_defaulters(...): Retrieves the list of students falling below attendance thresholds.
  * get_exam_eligibility(...): Calculates and returns exam eligibility status for students.
  * create_od_request(...): Submits a new On-Duty request for approval.
  * pprove_od_request(...): Approves or rejects a pending On-Duty request.
  * list_od_requests(...): Lists On-Duty requests based on filters.
  * create_condonation_request(...): Submits a condonation request for attendance shortfalls.
  * decide_condonation(...): Approves or rejects a condonation request.
  * list_condonation_requests(...): Lists condonation requests based on filters.
  * 
eport_section_attendance(...): Generates and exports a section attendance report.
  * 
eport_defaulter_list(...): Generates and exports a defaulter list report.
  * 
eport_faculty_load(...): Generates and exports a faculty load report.
  * 
eport_semester_summary(...): Generates and exports a full semester summary report.

### 📍 `services/api/app/section_faiss.py`
* **Functionality:** Manages section-scoped FAISS indices for face recognition, including background synchronization via Redis pub/sub.
* **Key Dependencies:** 	ime, hashlib, os, 	yping, struct, aiss, 
edis, 
umpy, pathlib, 	hreading, logging, json
* **Functions:**
  * _get_section_index_path(...): Resolves the file path for a section's FAISS index.
  * _get_section_map_path(...): Resolves the file path for a section's student mapping.
  * _ensure_section_dir(...): Ensures the directory for section indices exists.
  * _stable_int_id(...): Generates a stable integer ID for a student string identifier.
  * _load_section_student_map(...): Loads the mapping of integer IDs to student identifiers for a section.
  * _save_section_student_map(...): Saves the student identifier mapping to disk.
  * _save_section_faiss_index(...): Saves a constructed FAISS index to disk.
  * dd_to_section_faiss(...): Adds a new face embedding to a specific section's index.
  * search_in_section(...): Performs a nearest-neighbor search within a section's FAISS index.
  * get_section_student_count(...): Returns the number of enrolled students in a section.
  * get_section_student_names(...): Retrieves the names of students enrolled in a section.
  * _parse_section_id(...): Parses a student ID to extract their section assignment.
  * _load_master_map(...): Loads the master student mapping.
  * _search_master_with_section_filter(...): Searches the master index while filtering for a specific section.
  * uild_section_index_from_master(...): Rebuilds a section index using data from the master enrollment index.
  * section_exists(...): Checks if a specific section index is available on disk.
  * delete_section_index(...): Deletes a section's FAISS index and mapping.
  * subscribe_to_faiss_updates(...): Implements a background thread listening to Redis for enrollment updates to trigger index rebuilds.
  * _loop(...): The core event loop for the Redis pub/sub subscriber.

### 📍 `services/api/app/summary.py`
* **Functionality:** Provides utilities for computing attendance summaries, absent insertions, and caching logic using Redis.
* **Key Dependencies:** sqlalchemy, dataclasses, 
edis.asyncio, 	yping, uuid, sqlalchemy.ext.asyncio, __future__, logging, datetime, json
* **Functions:**
  * compute_attendance_summary(...): Computes an aggregated attendance summary for a student.
  * _cache_key(...): Generates a Redis cache key for attendance summaries.
  * _serialize(...): Serializes summary objects to JSON.
  * _deserialize(...): Deserializes JSON payloads into summary objects.
  * get_cached_summary(...): Retrieves a cached attendance summary from Redis.
  * set_cached_summary(...): Stores an attendance summary in the Redis cache.
  * invalidate_summary_cache(...): Clears cached summaries for specific entities.
  * compute_absent_insertions(...): Identifies gaps in attendance and computes absent records.
  * get_attendance_alerts(...): Generates threshold-based alerts for poor attendance.
  * _dc_to_dict(...): Helper to convert dataclasses to dictionaries.

### 📍 services/api/app/timetable.py
* **Functionality:** Parses traditional timetable formats, upserts slots, and schedules background tasks for automated session creation.
* **Key Dependencies:** sqlalchemy, openpyxl.utils, .summary, 	yping, .database, io, openpyxl, .schemas, uuid, syncio, .constants, sqlalchemy.ext.asyncio, logging, 
e, datetime
* **Functions:**
  * _cell_value(...): Extracts and normalizes cell values from openpyxl.
  * _is_merged_multi_period(...): Determines if a spreadsheet cell spans multiple periods.
  * _parse_cell(...): Parses an individual timetable cell for subject, faculty, and room data.
  * parse_timetable_xlsx(...): The main parser for legacy XLSX timetable layouts.
  * _parse_sheet(...): Parses a specific worksheet within a timetable document.
  * upsert_timetable_slots(...): Inserts or updates parsed timetable slots into the database.
  * get_today_schedule(...): Retrieves the current day's active schedule.
  * _int_to_roman(...): Converts an integer to a roman numeral string.
  * create_sessions_from_timetable(...): Generates actionable academic sessions based on current timetable configurations.
  * session_scheduler(...): A background worker loop that automatically schedules daily session generation.

### 📍 services/api/app/timetable_v2.py
* **Functionality:** Parses and processes V2 formatted timetable documents, resolving faculty, subjects, and rooms dynamically during import.
* **Key Dependencies:** sqlalchemy, difflib, 	yping, io, openpyxl, .constants, sqlalchemy.ext.asyncio, logging, 
e, datetime
* **Functions:**
  * _parse_pipe_cell(...): Parses piped or delimited string representations of timetable slots.
  * parse_timetable_xlsx_v2(...): Parses V2 format structured XLSX timetables.
  * _resolve_faculty(...): Dynamically looks up and resolves faculty identifiers.
  * _resolve_or_create_subject(...): Looks up a subject by code, creating it if it doesn't exist.
  * _resolve_room(...): Looks up a room by code.
  * _get_department_id(...): Retrieves the department ID matching a department code.
  * store_timetable_slots_v2(...): Saves parsed V2 timetable slots to the database.
  * generate_sessions_for_range(...): Generates academic sessions for a defined date range based on V2 schedules.
  * get_timetable_week(...): Retrieves the complete weekly schedule for a specified target.

### 📍 `services/api/app/routers/system_ops.py`
* **Functionality:** Provides infrastructure-level endpoints for health checks, quick stats, live event feeds, edge-node heartbeats, and secure distribution of the encrypted FAISS index/key to authenticated edge devices.
* **Key Dependencies:** `fastapi`, `sqlalchemy.ext.asyncio`, `os`, `datetime`, `..auth`, `..database`, `..runtime`
* **Functions / Routes:**
  * `_get_master_key_hex()`: Reads `FAISS_MASTER_KEY` env var (64 hex chars) with a process-stable dev fallback; raises `HTTPException` on invalid format.
  * `_stream_file(path)`: Generator-based `StreamingResponse` helper for serving binary files in 64 KB chunks.
  * `GET /api/v1/health` → `health_detailed`: Checks DB, Redis, and edge-node liveness; reports `"ok"` or `"degraded"`. Requires `admin`/`superadmin`.
  * `GET /health` → `health_legacy`: Lightweight Docker-healthcheck-compatible ping; no auth.
  * `GET /api/v1/stats/attendance-rates` → `attendance_rates`: Returns today/week/month attendance rate percentages via `COUNT(DISTINCT …)` queries.
  * `GET /api/v1/stats` → `stats_overview`: Quick counts for active sessions, students present today, total active students, and online devices.
  * `GET /api/v1/events` → `events_live_feed`: Paginated live feed of recent `attendance_events` joined to student names.
  * `POST /api/v1/edge-nodes/{device_id}/heartbeat` → `edge_heartbeat`: Upserts `last_seen` and IP address for an edge node; requires valid edge API key.
  * `GET /api/v1/system/faiss/key` → `get_faiss_decryption_key`: Delivers the AES-256 master key hex to an authenticated edge node.
  * `GET /api/v1/system/faiss/index.enc` → `download_faiss_index_encrypted`: Streams the encrypted FAISS index binary to authenticated edge nodes.
  * `GET /api/v1/system/faiss/student_map.enc` → `download_student_map_encrypted`: Streams the encrypted student map binary to authenticated edge nodes.

### 📍 `services/api/app/routers/webhook_routes.py`
* **Functionality:** Ingests signed attendance events from edge nodes via webhook, supports filtered event listing/XLSX export, manual attendance overrides with Redis cache invalidation, and audit logging.
* **Key Dependencies:** `fastapi`, `sqlalchemy.ext.asyncio`, `hashlib`, `..auth`, `..rate_limiter`, `..report`, `..runtime`, `..schemas`, `..summary`
* **Functions / Routes:**
  * `_build_event_hash(event)`: Builds a deterministic SHA-256 deduplication hash from device/student/session/timestamp fields.
  * `POST /api/v1/attendance/event` → `receive_event`: Rate-limited webhook; verifies HMAC-SHA256 edge signature, upserts `attendance_events` with conflict-resolution on `event_hash`, and upserts edge node heartbeat.
  * `GET /api/v1/attendance/events` → `list_events`: Filtered, paginated query over `attendance_events` joined to students; supports date range, room, student, and session filters.
  * `GET /api/v1/attendance/report` → `download_report`: Generates and streams an XLSX attendance report for the given filters via `generate_xlsx`.
  * `POST /api/v1/attendance/override` → `override_attendance`: Admin/superadmin upsert of an `attendance_records` row with `is_overridden=TRUE`; invalidates the Redis summary cache and writes an audit log entry.

### 📍 `services/api/app/routers/section_enrollment_routes.py`
* **Functionality:** Manages section-scoped face enrollment and per-section FAISS index operations, including section ID canonicalization with department alias resolution and batch-year-to-study-year conversion.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `cv2`, `..enrollment_sections.enrollment`, `..section_faiss`, `..auth`, `..schemas`
* **Functions / Routes:**
  * `_canonicalize_section_id(section_id)`: Normalises raw section strings (e.g. `"AIANDML-2024-A"` → `"AIML-1-A"`) by resolving department aliases and mapping admission years to study years.
  * `POST /api/v1/sections/{section_id}/students/{student_id}/enroll-face` → `enroll_face_section`: Validates student-section membership, decodes/detects the uploaded photo (5 MB limit, single face), extracts a 512-D embedding, saves a resized JPEG, updates `students.face_encoding` in DB, and adds the vector to the section FAISS index.
  * `GET /api/v1/sections/{section_id}/students` → `list_section_students`: Lists active students filtered by department/year/section with optional `search` and `has_embedding` filters; appends the section FAISS enrollment count.
  * `POST /api/v1/sections/{section_id}/attendance/validate` → `validate_section_attendance`: Checks whether a given student is a member of the specified section and returns a structured match-detail response without modifying any records.
  * `POST /api/v1/sections/{section_id}/sync-index` → `sync_section_index`: Rebuilds the per-section FAISS index from the master index via `build_section_index_from_master`; writes an audit log on success.

### 📍 `services/api/app/routers/section_attendance_routes.py`
* **Functionality:** Section-scoped attendance marking via manual lookup, face recognition (with geofence enforcement), per-session attendance retrieval, and active-session auto-resolution for a given section.
* **Key Dependencies:** `fastapi`, `sqlalchemy`, `math`, `cv2`, `numpy`, `base64`, `..section_faiss`, `..face_align`, `..enrollment_sections.enrollment`, `..auth`
* **Constants / Helpers:**
  * `GEOFENCE_RADIUS_METERS = 150`; `CAMPUS_LOCATIONS`: five WGS-84 anchor points for VFSTR campus geofencing.
  * `_DEPARTMENT_ALIASES`: Comprehensive alias map covering all known VFSTR department codes (AIML, CSE, ECE, etc.).
  * `_batch_year_to_study_year(admission_year)`: Computes current study year relative to the July-based VFSTR academic year.
  * `_haversine_meters(lat1, lon1, lat2, lon2)`: Great-circle distance in metres.
  * `_is_within_campus(lat, lon)`: Returns `True` if coordinates are within `GEOFENCE_RADIUS_METERS` of any campus anchor.
  * `_nearest_campus_meters(lat, lon)`: Returns distance (m) to the nearest campus anchor for error messages.
  * `_canonicalize_section_id(section_id)`: Normalises section strings with alias resolution and admission-year conversion; logs warnings for unknown department codes.
  * `_parse_section(section_id)`: Splits canonical section ID into `(department, year, section)` tuple.
  * `_resolve_department_id(db, department_code)`: Looks up `departments.id` by code or name.
  * `_resolve_session(db, section_id, provided_session_id)`: Validates a provided session UUID (must be open), or auto-discovers the most recent open session matching the section.
* **Routes:**
  * `POST /api/v1/sections/{section_id}/attendance/mark` → `mark_section_attendance`: Validates section membership, auto-resolves session if omitted, and upserts an `attendance_records` row via `"manual"` channel.
  * `POST /api/v1/sections/{section_id}/attendance/verify` → `verify_section_attendance`: Returns section-membership status and existing attendance record for a student/session pair without modifying data.
  * `POST /api/v1/sections/{section_id}/attendance/recognize` → `recognize_section_attendance`: Full recognition pipeline — geofence check → base64 image decode → face detection (up to 100 faces) → 512-D embedding → section-scoped FAISS search → section membership DB validation → upsert attendance records; returns per-face `scan_details` with deduplication.
  * `GET /api/v1/sections/{section_id}/attendance/today` → `get_section_attendance_today`: Returns all attendance records for the section on the current date, joined to student names.
  * `GET /api/v1/sections/{section_id}/sessions/active` → `get_active_session_for_section`: Returns the currently-open session UUID (and metadata) for a section, or `{"active": false}` if none exists.
