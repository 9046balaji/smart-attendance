# SmartClass — Database Audit Report

**Audit date:** 21 August 2026
**Scope:** Every database artifact — 4 SQL files, 17 Alembic migrations, the Alembic environment, the connection layer, runtime DDL embedded in application code, and the live PostgreSQL 16 instance.
**Engine:** PostgreSQL 16-alpine (`sc_postgres`, `127.0.0.1:5433`) · SQLAlchemy async (asyncpg) · Alembic

**Status legend:** ✅ Working · ⚠️ Partial · ❌ Broken · 🔲 Untested · 🔴 Critical Security Issue · 🔍 Needs Clarification

---

## 1. Evidence base

Every claim below is drawn from live introspection of the running database, not from reading DDL alone.

| Check | Method | Result |
|---|---|---|
| Migration head | `SELECT version_num FROM alembic_version` | `0016_langgraph_checkpointing_and_agent_tables` — **at head** |
| Live tables | `information_schema.tables` | **39** |
| Live columns | `information_schema.columns` | 359 across 39 tables |
| Foreign keys | `information_schema.referential_constraints` | **40** |
| Indexes | `pg_indexes` | 118 total |
| Unindexed FK columns | `pg_constraint` ⋈ `pg_index` | **19** |
| CHECK constraints | `pg_constraint WHERE contype='c'` | 7 (non-null) |
| Row counts | `pg_stat_user_tables` | 5 core tables **empty** |
| Schema dump | `pg_dump --schema-only` | 2,691 lines |
| Database size | `pg_database_size` | 10 MB |
| ORM models | grep `__tablename__` / `declarative_base` | **none — no ORM layer** |
| Raw SQL call sites | grep `text(` in `services/app` | **313** |

---

## 2. Database artifact inventory

| File | Lines | Role | Status |
|---|---:|---|---|
| `services/postgres/init.sql` | 433 | Main schema bootstrap — mounted at `/docker-entrypoint-initdb.d/init.sql`; creates 23 tables + seed data | ⚠️ Partial |
| `services/alembic/versions/*.py` | 1,974 | 17 migrations, `0000` → `0016`, linear chain | ✅ Working |
| `services/alembic/env.py` | 95 | Alembic environment; async→sync URL rewriting | ⚠️ Partial |
| `services/alembic/script.py.mako` | — | Migration template | ✅ Working |
| `services/app/core/database.py` | 36 | Async engine + session factory + `get_db` dependency | ✅ Working |
| `services/app/api/routers/student_portal/student_portal_routes.py` | (1,259) | **Runtime DDL** — `init_student_portal_db()` creates 9 tables at startup | ❌ Broken (as a schema practice) |
| `smartclass_enrollment_augmentation/docker/init-db/01-init-db.sql` | 26 | EAP database + `eap_admin` user | 🔴 Partial |
| `smartclass_enrollment_augmentation/docker/init-db/02-extensions.sql` | 24 | EAP extensions — `vector`, `uuid-ossp`, `pgcrypto`, `pg_trgm` | 🔲 Untested |
| `smartclass_enrollment_augmentation/docker/init-db/03-schema.sql` | 141 | EAP schema — 5 tables, 3 ENUM types, 16 indexes, `VECTOR(512)` | 🔲 Untested |

---

## 3. 🔴 Finding D-1 — Three competing schema authorities

The schema has **no single owner**. Three independent mechanisms create tables, and they overlap:

| Source | Tables | When it runs |
|---|---:|---|
| `services/postgres/init.sql` | 23 | Postgres first-boot only (empty data dir) |
| Alembic migrations `0000`–`0016` | 31 | `alembic upgrade head` |
| **Application runtime DDL** | 9 | **Every API startup** |

**All 23 `init.sql` tables are also created by migrations.** Both paths use `CREATE TABLE IF NOT EXISTS`, so whichever runs first wins and the other silently no-ops. The migrations are hand-written raw SQL (`op.execute`) precisely so they can tolerate this.

### Consequences

- **The live schema depends on boot order.** A fresh volume runs `init.sql` first; an existing volume runs only migrations. Two deployments of the same commit can diverge.
- **Duplicate constraints get created** — see Finding D-2.
- **No authoritative reference** for what the schema *should* be.

### 3.1 Eight tables live entirely outside migration control

`student_portal_routes.py::init_student_portal_db()` issues `CREATE TABLE IF NOT EXISTS` for nine tables at every API startup. Eight of them exist in **no** migration and in **no** SQL file:

| Table | Rows | FKs | Owner |
|---|---:|---:|---|
| `internal_marks` | 12 | **0** | runtime DDL only |
| `semester_results` | 12 | **0** | runtime DDL only |
| `semester_result_subjects` | 18 | **0** | runtime DDL only |
| `backlogs` | 4 | **0** | runtime DDL only |
| `student_mentors` | 2 | **0** | runtime DDL only |
| `student_fee_dues` | 2 | **0** | runtime DDL only |
| `fee_ledger` | 4 | **0** | runtime DDL only |
| `circulars` | 3 | **0** | runtime DDL only |
| `notification_log` | 4 | 2 | migration-managed *(correct)* |

**Impact:**
- No version history, no rollback, no review gate — schema changes ship as ordinary code edits
- Alembic's `alembic_version` is a **lie** about the real schema state
- These tables can never be altered safely (`CREATE TABLE IF NOT EXISTS` will not apply column changes to an existing table, so edits to the DDL are silently ignored on any environment where the table already exists)

---

## 4. 🔴 Finding D-2 — Referential integrity gap in academic and financial records

The eight runtime-created tables carry **zero foreign keys**. They store `student_id` as a loose string with no reference to `students`:

```
students.id                        = text          ← primary key
internal_marks.student_id          = varchar(50)   ← no FK, type mismatch
semester_results.student_id        = varchar(50)   ← no FK, type mismatch
backlogs.student_id                = varchar(50)   ← no FK, type mismatch
fee_ledger.student_id              = varchar(50)   ← no FK, type mismatch
student_mentors.student_id         = varchar(50)   ← no FK, type mismatch
student_fee_dues.student_id        = varchar(50)   ← no FK, type mismatch

attendance_records.student_id      = text          ← FK ✅ (migration-managed)
od_requests.student_id             = text          ← FK ✅ (migration-managed)
```

**Two distinct defects:**

1. **No referential integrity.** Deleting a student leaves their marks, results, backlogs, fee ledger, mentor assignment and fee dues behind as orphans. Nothing prevents writing marks for a student ID that does not exist.

2. **Type mismatch.** `students.id` is `text`; these columns are `varchar(50)`. A student ID longer than 50 characters would be rejected here but accepted in `students`. The mismatch also blocks adding the FKs later without first running a type-changing migration.

**DPDP Act 2023 implication.** The system ships a `dpdp_erasure` agent for right-to-erasure compliance. Because these tables have no `ON DELETE CASCADE` — indeed no FK at all — erasing a student from `students` leaves their academic and financial history intact and unreferenced. Any erasure routine must delete from all eight tables explicitly; nothing in the schema enforces or documents that.

*Current state: 0 orphan rows across all eight tables — but only because all 3 students are still present.*

---

## 5. Finding D-3 — Duplicate unique indexes

Three constraint pairs index identical columns, a direct consequence of Finding D-1 (both `init.sql` and a migration adding the same constraint under different names):

| Table | Columns | Index A | Index B |
|---|---|---|---|
| `attendance_events` | `(event_hash)` | `attendance_events_event_hash_key` | `uq_attendance_events_event_hash` |
| `attendance_records` | `(session_id, student_id)` | `attendance_records_session_id_student_id_key` | `uq_attendance_records_session_student` |
| `guardians` | `(student_id, relationship)` | `guardians_student_id_relationship_key` | `uq_guardian_student_relationship` |

**Impact.** Every insert and update to these tables maintains two identical B-trees — doubled write amplification and index storage on `attendance_records` and `attendance_events`, the two highest-volume tables in the system.

**Status:** ⚠️ Partial — functionally correct, measurably wasteful.

---

## 6. Finding D-4 — 19 foreign keys without a supporting index

PostgreSQL does not auto-index foreign keys. Nineteen FK columns have no index, which slows every join and — for `ON DELETE CASCADE` FKs — forces a sequential scan of the child table on each parent delete.

| Table | Unindexed FK columns | Notes |
|---|---|---|
| `timetable_slots` | `campus_id`, `department_id`, `faculty_id`, `room_id`, `room_id_fk`, `subject_id` | **6 columns** — heavily joined by session generation |
| `sessions` | `campus_id`, `room_id_fk`, `substitute_faculty_id` | Core attendance join path |
| `od_requests` | `faculty_approved_by`, `hod_approved_by` | Approval-queue filters |
| `condonation_requests` | `hod_id`, `subject_id` | |
| `od_documents` | `od_request_id` | **`ON DELETE CASCADE`** — unindexed cascade |
| `enrollment_notifications` | `request_id` | **`ON DELETE CASCADE`** — unindexed cascade |
| `attendance_records` | `marked_by` | |
| `mooc_enrollments` | `verified_by` | |
| `notification_log` | `guardian_id` | |
| `students` | `campus_id` | |

Migration `0008_missing_indexes.py` performed an index pass (12 operations), so this was partially addressed — but 19 gaps remain, concentrated in `timetable_slots`.

**Status:** ⚠️ Partial — currently invisible at 10 MB / 0 rows in the affected tables; becomes a real problem at production volume.

---

## 7. 🔴 Finding D-5 — No unique constraint on either email column

```
users.email    → UNIQUE constraints: 0
students.email → UNIQUE constraints: 0
```

`users` has `users_username_key`; `students` has only its primary key. Neither email column is protected.

**This is an authentication correctness defect, not merely a hygiene issue.** The student login query resolves an identifier against *either* the roll number or the email:

```sql
SELECT id, name, department, year, section, is_active, dob, password_hash
FROM students
WHERE UPPER(id) = :sid OR (email IS NOT NULL AND LOWER(email) = LOWER(:raw))
```

The result is consumed with `.first()`. If two students share an email address — which the schema permits — the row returned is **arbitrary and unordered**. A user could authenticate against a different student's date of birth and receive a token minted for whichever row PostgreSQL happened to return first.

**Recommended constraint:** a case-insensitive partial unique index, e.g. `CREATE UNIQUE INDEX ... ON students (LOWER(email)) WHERE email IS NOT NULL`, on both tables.

---

## 8. Finding D-6 — Inconsistent enforcement of status/enum columns

Seven CHECK constraints exist, but they cover only a minority of the status-bearing columns:

| Column | Type | CHECK? |
|---|---|---|
| `attendance_records.marked_via` | varchar | ✅ `face_recognition, manual, qr_code, bulk, auto` |
| `mooc_enrollments.completion_status` | varchar | ✅ `enrolled, in_progress, completed, failed` |
| `mooc_enrollments.platform` | varchar | ✅ `Swayam, NPTEL, Coursera, edX, other` |
| `notification_log.notification_type` | varchar | ✅ `email, sms, whatsapp` |
| `notification_log.delivery_status` | varchar | ✅ `pending, sent, failed, delivered` |
| `review_cycles.review_week` | integer | ✅ `4, 8, 12, 15` |
| `timetable_slots.day_of_week` | integer | ⚠️ `1..6` — **`NOT VALID`** |
| **`users.role`** | varchar | ❌ **none** |
| `od_requests.status` | varchar | ❌ none |
| `condonation_requests.status` | varchar | ❌ none |
| `sessions.status` | varchar | ❌ none |
| `enrollment_requests.status` | varchar | ❌ none |
| `attendance_records.status` | varchar | ❌ none |
| `agent_jobs.status` | text | ❌ none |
| `backlogs.status` | varchar | ❌ none |
| `fee_ledger.status` | varchar | ❌ none |
| `holidays.type` | varchar | ❌ none |
| `agent_audit_log.role` | varchar | ❌ none |

**`users.role` is the significant one.** Any string can be written into the column that drives the entire RBAC model. The application now fails closed on unrecognised roles (`_load_staff` rejects anything outside `STAFF_ROLES` with a 403 and an error log), so this is defence-in-depth rather than an open hole — but the database itself imposes no constraint, and a direct SQL write or a future code path could introduce a role that no policy covers.

**`ck_timetable_day` is `NOT VALID`**, meaning it was added without validating existing rows. It constrains future writes only; pre-existing violations remain.

*Comparison:* the EAP schema (§11) uses proper PostgreSQL `ENUM` types for exactly this purpose — a better pattern the main schema does not adopt.

---

## 9. Finding D-7 — Face embeddings stored four different ways

The `students` table carries **three** independent representations of face data, and a fourth exists in a separate database:

| Location | Column | Type |
|---|---|---|
| `students` | `embedding` | `bytea` — raw binary |
| `students` | `face_encoding` | `jsonb` — JSON array |
| `students` | `photo_path` | `text` — filesystem path |
| `students` | `face_image_path` | `varchar(500)` — **second** filesystem path |
| `students` | `is_face_placeholder` | `boolean` |
| EAP `face_embeddings` | `embedding` | `VECTOR(512)` — pgvector |

Two redundant embedding columns, two redundant path columns, and no constraint or documentation establishing which is authoritative. Nothing prevents `embedding` and `face_encoding` from disagreeing, or `photo_path` and `face_image_path` from pointing at different files for the same student.

**Status:** ⚠️ Partial — 🔍 Needs Clarification on which column the recognition pipeline treats as canonical.

---

## 10. Finding D-8 — Normalisation abandoned mid-migration

`students` has both a denormalised `department` (varchar) and a normalised `department_id` (FK → `departments`). In the live database:

```
211FA04001 | department=CSE | department_id=NULL | campus_id=NULL
211FA04002 | department=ECE | department_id=NULL | campus_id=NULL
22CS1A0541 | department=CSE | department_id=NULL | campus_id=NULL
```

**All three students populate the text column and leave the FK null.** Consequences:

1. **A dead index.** `idx_students_dept_year_section_active` is defined on `(department_id, year, section, is_active)` — its leading column is null for every row, so the index is never usefully selective.
2. **The `departments` table is bypassed.** It holds 3 rows that nothing in `students` references.
3. **Authorization uses the unnormalised path.** `enforce_department_scope` compares `users.department` (varchar) against a requested department string — never `department_id`. Department scoping therefore depends on exact string matching between two free-text columns with no FK and no CHECK.
4. **Multi-campus support is inert.** `campus_id` is null on every student; `campuses` holds 1 row. `sessions`, `rooms`, `timetable_slots`, `holidays` and `departments` all carry `campus_id` FKs that are effectively unused.

*Verified benign:* the only two users with `department = NULL` are both `superadmin`, who bypass department scoping entirely — so the fail-closed scoping rule introduced during the security work does not lock anyone out.

---

## 11. Finding D-9 — A second, incompatible `students` schema

`smartclass_enrollment_augmentation/docker/init-db/` defines a wholly separate database for the Enrollment Augmentation Pipeline:

| Table | Purpose |
|---|---|
| `students` | **Different shape from the main DB** |
| `face_embeddings` | `VECTOR(512)` + SHA-256 dedup hash + quality scoring |
| `enrollment_events` | Audit trail |
| `batch_metadata` | Batch tracking |
| `section_hierarchy` | Section tree |

5 tables · 16 indexes · 3 ENUM types (`student_status`, `embedding_status`, `quality_status`)

### The two `students` tables are incompatible

| Aspect | Main DB | EAP DB |
|---|---|---|
| Primary key | `id text` (roll number) | `id UUID DEFAULT uuid_generate_v4()` |
| Roll number | *is* the PK | `roll_number varchar(50) UNIQUE` |
| Student ID | — | `student_id varchar(50) UNIQUE` |
| Status | `is_active boolean` | `student_status` ENUM (4 values) |
| Embeddings | `bytea` + `jsonb` in-row | `face_embeddings` table, `VECTOR(512)`, CASCADE |
| Extensions | `pgcrypto`, `uuid-ossp`, `plpgsql` | + `vector`, `pg_trgm` |

There is **no documented synchronisation** between them, and no shared key that maps cleanly (`students.id` in the main DB corresponds to `roll_number` *or* `student_id` in EAP — nothing states which).

### 🔴 Hardcoded credential

`01-init-db.sql:12`:

```sql
CREATE USER eap_admin WITH PASSWORD 'changeme';
```

A hardcoded, well-known password granted `CREATEDB` and `CREATEROLE`, with no environment-variable override and no comment warning to change it — unlike `init.sql`, which does flag its seeded admin password.

**Mitigation:** the EAP database appears in **no** root compose file (`docker-compose.yml`, `docker-compose.integrated.yml`), so it is not currently deployed.

**Status:** 🔲 Untested / 🔴 credential issue on deployment.

---

## 12. Migrations — `services/alembic/versions/` (17 files, 1,974 lines)

| # | File | Lines | Creates / Does | Downgrade ops | Status |
|---|---|---:|---|---:|---|
| 0000 | `core_schema.py` | 198 | pgcrypto ext; core tables via `op.execute` | 9 | ✅ |
| 0001 | `phase1_vfstr.py` | 382 | **Largest** — VFSTR campus/dept/room/subject/timetable model | 7 | ✅ |
| 0002 | `phase2_attendance_engine.py` | 218 | OD, condonation, MOOC, notifications, review cycles | 7 | ✅ |
| 0003 | `fix_day_of_week.py` | 70 | Corrects day-of-week encoding | 3 | ✅ |
| 0004 | `merge_attendance_tables.py` | 189 | Merges legacy `final_attendance` → `attendance_records` | 5 | ✅ |
| 0005 | `add_students_face_placeholder_flag.py` | 33 | `students.is_face_placeholder` | 1 | ✅ |
| 0006 | `add_students_is_from_edge_event_flag.py` | 33 | `students.is_from_edge_event` | 1 | ✅ |
| 0007 | `guardians_unique_student_relationship.py` | 62 | Unique `(student_id, relationship)` | 1 | ⚠️ duplicates init.sql constraint |
| 0008 | `missing_indexes.py` | 143 | Index pass — 12 operations | 12 | ⚠️ 19 FK gaps remain |
| 0009 | `attendance_events_event_hash_dedupe.py` | 113 | Dedup via `event_hash` unique | 4 | ⚠️ duplicates init.sql constraint |
| 0010 | `add_sessions_timetable_slot_id.py` | 65 | `sessions.timetable_slot_id` + partial unique | 2 | ✅ |
| 0011 | `add_agent_jobs_and_audit_log.py` | 76 | `agent_jobs`, `audit_log` | 1 | ✅ |
| 0012 | `add_model_registry.py` | 53 | `model_registry` | 1 | ✅ |
| 0013 | `add_password_hash_to_students.py` | 23 | `students.password_hash` | 1 | ✅ |
| 0014 | `mobile_bridge_enrollment_requests.py` | 51 | `enrollment_requests`, `enrollment_notifications` — **only migration using `op.create_table`** | 2 | ✅ |
| 0015 | `agent_jobs_timeout_and_audit_index.py` | 97 | Timeout column + audit index | 1 | ✅ |
| 0016 | `langgraph_checkpointing_and_agent_tables.py` | 168 | `checkpoints`, `checkpoint_writes`, `agent_audit_log` | 8 | ✅ |

### Migration health — positive findings

- **Linear chain, no branches or merge points.** `0000` → `0016`, each `down_revision` pointing at its predecessor.
- **Every migration implements a real `downgrade()`** — no stubs. Verified by counting `op.*` calls in each downgrade body (range 1–12).
- **`final_attendance` was retired correctly** — created in `0000`, data migrated into `attendance_records` in `0004` with a guarded `to_regclass` existence check, then dropped. This is the cleanest piece of schema evolution in the project.
- **Live database is at head** (`0016`), matching the newest file.

### ⚠️ Finding D-10 — Autogenerate is disabled

`services/alembic/env.py:13`:

```python
target_metadata = None
```

With no metadata target, `alembic revision --autogenerate` cannot work. Combined with the absence of any ORM layer (§13), this means:

- Every migration must be hand-written raw SQL
- Alembic **cannot detect drift** between the intended schema and the live database
- Nothing mechanically verifies that `init.sql`, the migrations, and the runtime DDL agree

This is the root enabler of Finding D-1.

---

## 13. Data access layer

| Aspect | Detail | Status |
|---|---|---|
| ORM models | **None** — no `declarative_base`, no `__tablename__` anywhere | 🔍 Deliberate design choice |
| Access pattern | **313 raw `text()` call sites** across `services/app` | ⚠️ Partial |
| Session dependency | `get_db` used in 26 modules | ✅ Working |
| Engine | `create_async_engine` (asyncpg), `pool_pre_ping=True`, `pool_recycle=1800` | ✅ Working |
| Pool sizing | `DB_POOL_SIZE` / `DB_POOL_MAX_OVERFLOW`, correctly skipped for SQLite | ✅ Working |
| Session lifecycle | `async_sessionmaker(expire_on_commit=False)`, yielded per-request | ✅ Working |
| SQL injection | **All 27 f-string SQL sites reviewed — none injectable** (see §14) | ✅ Working |

The connection layer is well built: pre-ping guards against stale connections, `pool_recycle` avoids server-side timeouts, and the SQLite branch keeps the test suite working on an in-memory database.

The trade-off of the no-ORM approach is that the 359 live columns have **no typed representation anywhere in the codebase** — Pydantic schemas describe API payloads, not tables. Column renames or type changes surface only at runtime.

---

## 14. SQL injection review — negative result

27 sites construct SQL with f-strings. Each was read individually:

| Pattern | Count | Verdict |
|---|---:|---|
| `{where}` / `{where_clause}` / `{where_sql}` clause builders | 24 | **Safe** — conditions are hardcoded literals containing `:named` placeholders; values bound via a separate `params` dict |
| `{", ".join(sets)}` in the user-update path | 1 | **Safe** — column fragments come from a fixed field list; values bound |
| `SELECT * FROM {table}` (backup) | 1 | **Safe** — `table` iterates a hardcoded allowlist |
| `INSERT INTO {table} ({col_str})` (restore) | 1 | **Low risk** — `col_str` derives from uploaded JSON keys; superadmin-only, and a superadmin can already `TRUNCATE` |

Representative safe pattern (`audit_routes.py:44-79`):

```python
conditions.append("action = :action")
params["action"] = action
where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
await db.execute(text(f"... FROM audit_log {where} ORDER BY created_at DESC ..."), params)
```

**No SQL injection vulnerability exists in the database access layer.**

---

## 15. Live schema — full table inventory

| Table | Cols | Rows | Indexes | FKs | Owner | Status |
|---|---:|---:|---:|---:|---|---|
| `students` | 22 | 3 | 2 | 2 | init + migration | ⚠️ `department_id`/`campus_id` unused |
| `users` | 9 | 9 | 2 | 0 | init + migration | ⚠️ no email unique, no role CHECK |
| `sessions` | 22 | **0** | 9 | 7 | init + migration | ⚠️ empty |
| `attendance_events` | 11 | **0** | 10 | 1 | init + migration | ⚠️ empty; duplicate unique idx |
| `attendance_records` | 11 | **0** | 10 | 3 | init + migration | ⚠️ empty; duplicate unique idx |
| `timetable_slots` | 23 | **0** | 3 | 6 | init + migration | ❌ empty; 6 unindexed FKs |
| `subjects` | 7 | **0** | 3 | 1 | init + migration | ❌ empty |
| `departments` | 5 | 3 | 3 | 1 | init + migration | ⚠️ referenced by nothing |
| `campuses` | 4 | 1 | 2 | 0 | init + migration | ⚠️ unused |
| `rooms` | 6 | 3 | 3 | 1 | init + migration | ✅ |
| `holidays` | 6 | 0 | 3 | 1 | init + migration | ✅ |
| `od_requests` | 16 | 0 | 4 | 3 | init + migration | ✅ |
| `od_documents` | 8 | 0 | 1 | 1 | init + migration | ⚠️ unindexed cascade FK |
| `condonation_requests` | 14 | 0 | 2 | 3 | init + migration | ⚠️ 2 unindexed FKs |
| `condonation_outcomes` | 10 | 0 | 1 | 0 | init + migration | ✅ |
| `guardians` | 8 | 0 | 4 | 1 | init + migration | ⚠️ duplicate unique idx |
| `notification_log` | 10 | 4 | 3 | 2 | migration | ✅ |
| `mooc_enrollments` | 15 | 0 | 4 | 2 | migration | ✅ CHECKs present |
| `review_cycles` | 8 | 0 | 2 | 1 | migration | ✅ CHECK present |
| `audit_log` | 9 | 80 | 3 | 1 | migration | ✅ |
| `edge_nodes` | 6 | 1 | 2 | 0 | init + migration | ✅ |
| `edge_api_keys` | 7 | 1 | 2 | 0 | init + migration | ✅ |
| `voice_embeddings` | 6 | 0 | 2 | 1 | init + migration | 🔲 |
| `model_registry` | 9 | 6 | 3 | 0 | migration | ✅ |
| `agent_jobs` | 13 | 0 | 7 | 1 | migration | ✅ |
| `agent_audit_log` | 12 | 0 | 6 | 0 | init + migration | ✅ |
| `checkpoints` | 8 | 0 | 1 | 0 | init + migration | ✅ LangGraph |
| `checkpoint_writes` | 8 | 0 | 1 | 0 | init + migration | ✅ LangGraph |
| `enrollment_requests` | 14 | 0 | 3 | 0 | migration `0014` | ✅ |
| `enrollment_notifications` | 5 | 0 | 2 | 1 | migration `0014` | ⚠️ unindexed cascade FK |
| `internal_marks` | 11 | 12 | 1 | **0** | **runtime DDL** | ❌ |
| `semester_results` | 5 | 12 | 1 | **0** | **runtime DDL** | ❌ |
| `semester_result_subjects` | 8 | 18 | 1 | **0** | **runtime DDL** | ❌ |
| `backlogs` | 8 | 4 | 1 | **0** | **runtime DDL** | ❌ |
| `student_mentors` | 7 | 2 | 1 | **0** | **runtime DDL** | ❌ |
| `student_fee_dues` | 5 | 2 | 1 | **0** | **runtime DDL** | ❌ |
| `fee_ledger` | 7 | 4 | 1 | **0** | **runtime DDL** | ❌ |
| `circulars` | 5 | 3 | 1 | **0** | **runtime DDL** | ❌ |
| `alembic_version` | 1 | 1 | 1 | 0 | Alembic | ✅ |

### ❌ Finding D-11 — The entire attendance domain is empty

| Table | Rows |
|---|---:|
| `attendance_events` | **0** |
| `attendance_records` | **0** |
| `sessions` | **0** |
| `timetable_slots` | **0** |
| `subjects` | **0** |

No timetable has ever been imported, so no sessions were generated, so no attendance was ever recorded. This is the database-side confirmation of the edge-pipeline finding: the camera cannot open, no events are emitted to `attendance_stream`, and the consumer has nothing to persist.

The system's populated tables are all portal/demo data (`internal_marks`, `semester_results`, `audit_log`) — **the core product has never run end-to-end in this environment.**

---

## 16. Seed data — `services/postgres/init.sql`

| Seed | Rows | Notes |
|---|---:|---|
| `users` — admin | 1 | Argon2id hash of `admin123`; comment warns to change in production ✅ |
| `campuses` | 1 | `GNT` |
| `rooms` | 3 | `A101`, `A102`, `A201` |
| `edge_api_keys` | 1 | SHA-256 of `demo-edge-key-001` |
| `edge_nodes` | 1 | `EDGE-A101` |
| `students` | 3 | **Added during this audit** — see below |

The live `users` table holds 9 accounts (admin, superadmin, 3 HODs, 3 faculty, 1 viewer) but `init.sql` seeds only one. The other 8 were inserted by an undocumented path — 🔍 **Needs Clarification**.

**Seed correction made during the earlier security work:** `students` was never seeded at all, which was the root cause of the student-portal login failure — the roll number the login form defaults to had no row. A documented demo seed for three students was added to `init.sql`. Note that `22CS1A0541` in the *live* database was originally created by the auth-bypass code rather than by a seed, so live data and `init.sql` agree only coincidentally.

---

## 17. Extensions

| Extension | Version | Database | Purpose |
|---|---|---|---|
| `plpgsql` | 1.0 | main | Procedural language (default) |
| `pgcrypto` | 1.3 | main | `digest()` for edge API-key hashing |
| `uuid-ossp` | 1.1 | main | UUID generation |
| `vector` | — | **EAP only** | pgvector similarity search |
| `pg_trgm` | — | **EAP only** | Trigram search on names |

The main database has **no vector extension**, which is why face embeddings live in `bytea`/`jsonb` columns and similarity search runs in FAISS outside the database rather than in SQL.

---

## 18. Findings summary

| ID | Severity | Finding | Location |
|---|---|---|---|
| D-1 | 🔴 Critical | Three competing schema authorities; 8 tables created by application code at runtime, outside migration control | `init.sql`, migrations, `student_portal_routes.py` |
| D-2 | 🔴 Critical | 8 academic/financial tables have **zero foreign keys** to `students`, plus `varchar(50)` vs `text` type mismatch — orphan risk and DPDP erasure gap | runtime-DDL tables |
| D-5 | 🔴 Critical | No unique constraint on `users.email` or `students.email`; login resolves email with `.first()` → ambiguous authentication | `students`, `users` |
| D-9 | 🔴 High | EAP database ships a hardcoded `eap_admin` / `changeme` credential with `CREATEDB`+`CREATEROLE`; incompatible second `students` schema with no documented sync | `01-init-db.sql:12`, `03-schema.sql` |
| D-11 | ❌ High | Entire attendance domain empty — `sessions`, `subjects`, `timetable_slots`, `attendance_events`, `attendance_records` all 0 rows | live DB |
| D-6 | ⚠️ Medium | `users.role` — the column driving RBAC — has no CHECK constraint; 11 status columns unconstrained; `ck_timetable_day` is `NOT VALID` | schema-wide |
| D-4 | ⚠️ Medium | 19 foreign keys without a supporting index, including 2 unindexed `ON DELETE CASCADE` FKs | `timetable_slots` (6), `sessions` (3), others |
| D-3 | ⚠️ Medium | 3 pairs of duplicate unique indexes — doubled write cost on the highest-volume tables | `attendance_events`, `attendance_records`, `guardians` |
| D-7 | ⚠️ Medium | Face embeddings stored 4 ways (`bytea`, `jsonb`, 2 path columns, plus EAP `VECTOR`) with no authoritative source | `students` |
| D-8 | ⚠️ Medium | Normalisation abandoned — `department_id`/`campus_id` null on every row; `idx_students_dept_year_section_active` is dead; authz compares free-text departments | `students` |
| D-10 | ⚠️ Medium | `target_metadata = None` — Alembic autogenerate disabled, no drift detection | `alembic/env.py:13` |
| D-12 | 🟢 Low | Live `users` holds 9 accounts but `init.sql` seeds only 1 — provenance undocumented | 🔍 Needs Clarification |
| D-13 | 🟢 Low | Main database has no `vector` extension; similarity search is external to SQL | main DB |
| D-14 | 🟢 Low | No ORM layer — 359 live columns have no typed representation in code | `services/app` |

---

## 19. Statistics

| Metric | Value |
|---|---:|
| SQL files | 4 (624 lines) |
| Alembic migrations | 17 (1,974 lines) |
| Live tables | 39 |
| Live columns | 359 |
| Foreign keys | 40 |
| Unindexed FK columns | **19** |
| Indexes | 118 |
| Duplicate unique index pairs | **3** |
| CHECK constraints | 7 (1 `NOT VALID`) |
| Unique constraints | 58 |
| Tables outside migration control | **8** |
| Tables with zero FKs but student data | **8** |
| Empty core-domain tables | **5** |
| Extensions (main / EAP) | 3 / 5 |
| Raw `text()` SQL call sites | 313 |
| ORM models | 0 |
| Database size | 10 MB |
| Migration head | `0016` — at head ✅ |

### Status distribution

| Status | Tables |
|---|---:|
| ✅ Working | 17 |
| ⚠️ Partial | 13 |
| ❌ Broken | 8 |
| 🔲 Untested | 1 |

---

## 20. Assessment

The migration history is the strongest part of this database. Seventeen migrations form a clean linear chain, every one implements a real `downgrade()`, and the retirement of `final_attendance` in `0004` — guarded existence check, data migration, then drop — is textbook. The connection layer is equally sound: async pooling with pre-ping and recycle, and a correct SQLite branch for tests. The SQL-injection review came back **negative across all 27 f-string sites**.

The weaknesses are structural rather than syntactic. The schema has three owners — `init.sql`, Alembic, and DDL executed by the API at every startup — with nothing reconciling them, because `target_metadata = None` disables the one mechanism that could. Eight tables holding real student marks, results and fee records escaped migration control entirely and carry no foreign keys, so the database cannot guarantee that a student's academic history belongs to a student who exists, nor that erasing a student erases their data.

Two defects deserve immediate attention because they affect correctness rather than tidiness: the missing unique constraint on `students.email`, which makes email-based login resolve to an arbitrary row when duplicates exist, and the absence of any CHECK on `users.role`, the single column on which the entire authorization model rests.

Finally, the row counts tell their own story. Five core tables — `sessions`, `subjects`, `timetable_slots`, `attendance_events`, `attendance_records` — are completely empty. No timetable has been imported, no session generated, no attendance recorded. Whatever else this audit found, the database confirms that the system's primary function has never executed end-to-end in this environment.
