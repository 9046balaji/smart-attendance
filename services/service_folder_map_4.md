# Repository Map — Infrastructure, Database Migrations, & Scripts

> **Part 4 of 4** — This file documents all infrastructure configuration, container entrypoints, PostgreSQL initialization scripts, database migrations (`services/alembic/`), and operational scripts in the `services/` repository root.
> See `app/service_folder_map.md` for core application code, data models, workers, utility modules, and core services (`services/app/`).
> See `app/service_folder_map_2.md` for all API router modules (`services/app/api/routers/`).
> See `app/service_folder_map_3.md` for AI agent modules (`services/app/ai/`) and enrollment services (`services/app/services/enrollment/`).

---

## 📂 Root Infrastructure & Configuration

### 📍 `services/docker-entrypoint.py`
* **Functionality:** Container entrypoint startup script for Docker container deployments. Supports direct CLI arguments or inspects the `WORKER_MODE` environment variable: if `"true"`, launches the Redis stream consumer worker (`app.workers.redis_consumer`); otherwise runs Alembic database migrations (`alembic upgrade head`) and launches the Uvicorn ASGI server (`uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4`).
* **Key Dependencies:** `os`, `subprocess`, `sys`
* **Functions:**
  * `main()`: Resolves execution mode from CLI arguments or environment variables and execs either Uvicorn or the Redis consumer worker.

### 📍 `services/Dockerfile.prod`
* **Functionality:** Multi-stage production Dockerfile for building the Python backend service and worker images using `python:3.11-slim-bookworm`. Configures apt download retries for build reliability, installs compilation build tools, compiles requirements and `smartclass_common`, provides runtime C libraries (`libgomp1`, `libglib2.0-0`, `libpq5`), creates an unprivileged `smartclass` user (uid: 65532), and configures healthchecks and entrypoints.
* **Key Dependencies:** `python:3.11-slim-bookworm` base image, `pip`, `uvicorn`, `curl`

### 📍 `services/.dockerignore`
* **Functionality:** Specifies file and directory patterns excluded from the Docker build context (e.g. `__pycache__`, `.git`, `.venv`, `.env`, temporary build artifacts, local SQLite databases) to minimize container image size.
* **Key Dependencies:** None

### 📍 `services/alembic.ini`
* **Functionality:** Configuration file for Alembic database migration tool. Configures script directory location (`services/alembic`), file template formatting, logging handlers, and default database URL options.
* **Key Dependencies:** `alembic`

### 📍 `services/requirements.txt`
* **Functionality:** Specifies third-party Python package dependencies for the SmartClass services stack, including FastAPI, Uvicorn, SQLAlchemy, AsyncPG, Pydantic, SlowAPI, PyJWT, Cryptography, OpenCV, NumPy, OpenPyXL, FAISS-CPU, Redis, SmolAgents, and HTTPX.
* **Key Dependencies:** None

### 📍 `services/smartclass.sqlite`
* **Functionality:** Local SQLite database file used for development testing and lightweight offline compliance agent storage.
* **Key Dependencies:** None

### 📍 `services/__init__.py`
* **Functionality:** Root package initialization file marking `services` as a Python package.
* **Key Dependencies:** None

---

## 📂 Database Migrations (`services/alembic/`)

### 📍 `services/alembic/env.py`
* **Functionality:** Alembic environment runner script. Configures and executes database migrations in both offline (SQL script generation) and online (direct DB connection) modes using SQLAlchemy engines. Converts `postgresql+asyncpg://` connection strings to synchronous `postgresql://` URLs for migration execution. Creates and widens the `alembic_version` table `version_num` column.
* **Key Dependencies:** `alembic`, `sqlalchemy`, `logging.config`
* **Functions:**
  * `_get_sync_url() -> str`: Converts async database URL to a synchronous driver URL for Alembic.
  * `run_migrations_offline() -> None`: Configures Alembic context for offline migration generation.
  * `run_migrations_online() -> None`: Establishes DB connection and runs pending migrations in a transaction.

### 📍 `services/alembic/script.py.mako`
* **Functionality:** Mako template used by `alembic revision --autogenerate` to generate new Python migration revision files with standardized header blocks, `upgrade()`, and `downgrade()` function stubs.
* **Key Dependencies:** `mako`

---

## 📂 Migration Revisions (`services/alembic/versions/`)

### 📍 `services/alembic/versions/0000_core_schema.py`
* **Functionality:** Initial Alembic migration revision creating core schema tables: `campuses`, `departments`, `users`, `rooms`, `subjects`, `students`, `guardians`, `timetable_slots`, `sessions`, `attendance_events`, and `attendance_records`.

### 📍 `services/alembic/versions/0001_phase1_vfstr.py`
* **Functionality:** Migration adding VFSTR Phase 1 specific columns, indices, foreign keys, and default reference values for VFSTR department structures.

### 📍 `services/alembic/versions/0002_phase2_attendance_engine.py`
* **Functionality:** Migration adding Phase 2 tables and columns: On-Duty (`od_requests`), condonation requests (`condonation_requests`), MOOC enrollments (`mooc_enrollments`), and review cycles.

### 📍 `services/alembic/versions/0003_fix_day_of_week.py`
* **Functionality:** Migration fixing day-of-week integer mapping in `timetable_slots` to ensure consistent 1–7 weekday indexing.

### 📍 `services/alembic/versions/0004_merge_attendance_tables.py`
* **Functionality:** Migration unifying attendance event logs and final session attendance records for streamlined reporting query performance.

### 📍 `services/alembic/versions/0005_add_students_face_placeholder_flag.py`
* **Functionality:** Migration adding `has_face_placeholder` boolean column to the `students` table to track students awaiting photo enrollment.

### 📍 `services/alembic/versions/0006_add_students_is_from_edge_event_flag.py`
* **Functionality:** Migration adding `is_from_edge_event` column to differentiate student records created dynamically from edge recognition events vs manual imports.

### 📍 `services/alembic/versions/0007_guardians_unique_student_relationship.py`
* **Functionality:** Migration enforcing unique student-guardian relationship constraints in PostgreSQL.

### 📍 `services/alembic/versions/0008_missing_indexes.py`
* **Functionality:** Migration adding missing database indices on high-frequency query columns (`attendance_events.created_at`, `sessions.started_at`, `students.department`, `students.section`).

### 📍 `services/app/alembic/versions/0009_attendance_events_event_hash_dedupe.py`
* **Functionality:** Migration adding `event_hash` unique constraint column to `attendance_events` table for deterministic edge event deduplication.

### 📍 `services/alembic/versions/0010_add_sessions_timetable_slot_id.py`
* **Functionality:** Migration adding `timetable_slot_id` foreign key reference to `sessions` table to link generated academic sessions back to their parent timetable slots.

### 📍 `services/alembic/versions/0011_add_agent_jobs_and_audit_log.py`
* **Functionality:** Migration creating persistent agent task management (`agent_jobs`) and compliance audit trail (`agent_audit_log`) tables.

### 📍 `services/alembic/versions/0012_add_model_registry.py`
* **Functionality:** Migration creating `model_registry` table for tracking active face detection/recognition model versions and configurations.

### 📍 `services/alembic/versions/0013_add_password_hash_to_students.py`
* **Functionality:** Migration adding `hashed_password` column to `students` table to support student self-service portal authentication.

### 📍 `services/alembic/versions/0014_mobile_bridge_enrollment_requests.py`
* **Functionality:** Migration adding `enrollment_requests` and `enrollment_notifications` tables to support the Mobile Bridge enrollment workflows.

### 📍 `services/alembic/versions/0015_agent_jobs_timeout_and_audit_index.py`
* **Functionality:** Migration adding `timeout_at` to `agent_jobs` and `created_at` indices to `agent_audit_log` for reaper loop and performance scaling.

### 📍 `services/alembic/versions/0016_langgraph_checkpointing_and_agent_tables.py`
* **Functionality:** Migration adding persistent LangGraph checkpoint tables, `od_requests` enhancements (`supporting_document_url`, `document_scan_result`, `auto_verified`), `attendance_events` proxy anomaly fields, `condonation_outcomes`, and voice biometric speaker embeddings.

### 📍 `services/alembic/versions/0017_unique_email_indexes.py` to `0031_sync_student_dept_campus_fks.py`
* **Functionality:** System DDL migrations provisioning Student Portal tables, Grievance Desk, Exam Console, Timetable Authoring, Campus Configuration, Curriculum Registry, Sabbatical Registry, Library Gating, Placement Sync, Hostel Outings Sync, FK index performance optimizations, and role check constraints.

### 📍 `services/alembic/versions/0032_add_mark_appeals_and_aux_tables.py`
* **Functionality:** Provisions `mark_appeals`, `fee_status`, `r_grade_ledger`, `faculty_workload`, and `voice_embeddings` tables with demo records.

---


## 📂 PostgreSQL Schema & Seeding Scripts

### 📍 `services/postgres/init.sql`
* **Functionality:** Comprehensive PostgreSQL database bootstrap SQL script. Configures required extensions (`pgcrypto`, `uuid-ossp`), defines complete schema DDL for all system tables (extended with `substitute_faculty_id` in `sessions`, `condonation_ground` in `condonation_requests`, `mark_appeals`, `fee_status`, `r_grade_ledger`, and `faculty_workload`), default values, indices, and seeds initial reference data for campuses, departments, demo edge API keys, and demo mark appeal records.
* **Key Dependencies:** PostgreSQL 14+ / 15+, `pgcrypto`, `uuid-ossp`

### 📍 `services/scripts/seed_demo_data.py`
* **Functionality:** Comprehensive demo data seeding script. Populates mock academic data including students, faculty, sections, timetables, and demo attendance events for development and integration environments.
* **Key Dependencies:** `sqlalchemy.ext.asyncio`, `app.core.database`, `app.models`, `random`, `datetime`

### 📍 `services/scripts/seed_vfstr_data.py`
* **Functionality:** Python data seeding script for VFSTR Phase 1 reference data. Populates standard campus records (Guntur Main `GNT`, Hyderabad `HYD`), inserts all 18 academic department codes, and creates the default superadmin user account.
* **Key Dependencies:** `sqlalchemy.ext.asyncio`, `app.core.constants`, `os`, `sys`, `logging`
* **Functions:**
  * `seed()`: Connects to PostgreSQL via AsyncSession and executes idempotent `ON CONFLICT DO NOTHING` inserts for campuses, departments, and superadmin credentials.

