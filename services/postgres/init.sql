-- services/postgres/init.sql — Central Database Schema
-- SmartClass Attendance System v2.1
-- Ref: 06_MASTER_IMPROVEMENT_PLAN.md §5 Database Schema Changes
--
-- SAFETY:
--   • Every statement uses IF NOT EXISTS / IF NOT EXISTS so the script is
--     safe to re-run on an existing database without data loss.
--   • No DROP TABLE / DROP COLUMN statements.

-- ═══════════════════════════════════════════════════════════════════════════════
-- §1  CORE TABLES (existing)
-- ═══════════════════════════════════════════════════════════════════════════════

-- ── Students ────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS students (
    id          VARCHAR(20)  PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    department  VARCHAR(50),
    year        SMALLINT,
    section     VARCHAR(10),
    enrolled_at TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    is_active   BOOLEAN      NOT NULL DEFAULT TRUE
);

-- ── Edge Nodes ───────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS edge_nodes (
    device_id   VARCHAR(50)  PRIMARY KEY,
    room_id     VARCHAR(20)  NOT NULL,
    building    VARCHAR(50),
    floor       SMALLINT,
    ip_address  INET,
    last_seen   TIMESTAMPTZ,
    model_version VARCHAR(20),
    is_active   BOOLEAN      NOT NULL DEFAULT TRUE,
    registered_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── Sessions ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS sessions (
    id          UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    room_id     VARCHAR(20)  NOT NULL,
    class_id    VARCHAR(50)  NOT NULL,
    subject     VARCHAR(100),
    started_at  TIMESTAMPTZ  NOT NULL,
    ended_at    TIMESTAMPTZ,
    posted_to_erp BOOLEAN    NOT NULL DEFAULT FALSE,
    erp_post_time TIMESTAMPTZ
);

-- ── Attendance Events (raw from edge) ────────────────────────────────────────
-- Partitioned by month for query performance
CREATE TABLE IF NOT EXISTS attendance_events (
    id          BIGSERIAL,
    device_id   VARCHAR(50)  NOT NULL,
    room_id     VARCHAR(20)  NOT NULL,
    student_id  VARCHAR(20)  NOT NULL,
    session_id  VARCHAR(200) NOT NULL,
    confidence  FLOAT,
    camera_id   VARCHAR(50),
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);

-- Create partitions for current + next 6 months
DO $$
DECLARE
    start_date DATE := DATE_TRUNC('month', CURRENT_DATE);
    end_date   DATE;
    part_name  TEXT;
BEGIN
    FOR i IN 0..5 LOOP
        start_date := DATE_TRUNC('month', CURRENT_DATE) + (i || ' months')::INTERVAL;
        end_date   := start_date + '1 month'::INTERVAL;
        part_name  := 'attendance_events_' || TO_CHAR(start_date, 'YYYY_MM');

        EXECUTE format(
            'CREATE TABLE IF NOT EXISTS %I PARTITION OF attendance_events
             FOR VALUES FROM (%L) TO (%L)',
            part_name, start_date, end_date
        );
    END LOOP;
END $$;

-- ── Final Attendance (deduplicated, posted to ERP) ───────────────────────────
CREATE TABLE IF NOT EXISTS final_attendance (
    id          BIGSERIAL    PRIMARY KEY,
    student_id  VARCHAR(20)  NOT NULL,
    session_id  UUID         NOT NULL REFERENCES sessions(id),
    status      VARCHAR(10)  NOT NULL DEFAULT 'present',   -- present | absent
    source      VARCHAR(20)  NOT NULL DEFAULT 'auto',      -- auto | teacher_override
    marked_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- Add reason column for teacher overrides (Doc 09 / GAP-009)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'final_attendance' AND column_name = 'reason'
    ) THEN
        ALTER TABLE final_attendance ADD COLUMN reason VARCHAR(200);
    END IF;
END $$;

-- ═══════════════════════════════════════════════════════════════════════════════
-- §2  INDEXES ON EXISTING TABLES
-- ═══════════════════════════════════════════════════════════════════════════════

CREATE INDEX IF NOT EXISTS idx_att_evt_student_date
    ON attendance_events(student_id, created_at);

CREATE INDEX IF NOT EXISTS idx_att_evt_room_session
    ON attendance_events(room_id, session_id);

CREATE INDEX IF NOT EXISTS idx_final_att_student
    ON final_attendance(student_id);

CREATE INDEX IF NOT EXISTS idx_final_att_session
    ON final_attendance(session_id);

-- Ensure one attendance record per student per session (GAP-010)
CREATE UNIQUE INDEX IF NOT EXISTS uq_final_att_student_session
    ON final_attendance (student_id, session_id);

CREATE INDEX IF NOT EXISTS idx_sessions_room_time
    ON sessions(room_id, started_at);

CREATE INDEX IF NOT EXISTS idx_students_active
    ON students(is_active, department);

-- ═══════════════════════════════════════════════════════════════════════════════
-- §3  NEW TABLES — v2.1 (Doc 07: Timetable & Session Automation)
-- ═══════════════════════════════════════════════════════════════════════════════

-- ── Timetable Slots ──────────────────────────────────────────────────────────
-- Represents one period for a given department/year/section on a specific day.
-- effective_from/effective_to allow versioned timetables without deleting history.
CREATE TABLE IF NOT EXISTS timetable_slots (
    id              SERIAL       PRIMARY KEY,
    department      VARCHAR(50)  NOT NULL,
    year            SMALLINT     NOT NULL,
    section         VARCHAR(10)  NOT NULL,
    day_of_week     SMALLINT     NOT NULL,          -- 0=Mon … 5=Sat
    period          SMALLINT     NOT NULL,           -- 1–8
    start_time      TIME         NOT NULL,
    end_time        TIME         NOT NULL,
    subject_code    VARCHAR(20),
    subject_name    VARCHAR(100) NOT NULL,
    room_id         VARCHAR(20),
    faculty_name    VARCHAR(100),
    is_lab          BOOLEAN      NOT NULL DEFAULT FALSE,
    effective_from  DATE         NOT NULL,
    effective_to    DATE,                            -- NULL = currently active
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_timetable_slot
        UNIQUE (department, year, section, day_of_week, period, effective_from),

    CONSTRAINT ck_timetable_day   CHECK (day_of_week BETWEEN 0 AND 6),
    CONSTRAINT ck_timetable_period CHECK (period BETWEEN 1 AND 10),
    CONSTRAINT ck_timetable_year  CHECK (year BETWEEN 1 AND 6),
    CONSTRAINT ck_timetable_times CHECK (end_time > start_time)
);

CREATE INDEX IF NOT EXISTS idx_timetable_lookup
    ON timetable_slots (department, year, section, day_of_week)
    WHERE effective_to IS NULL;

CREATE INDEX IF NOT EXISTS idx_timetable_room
    ON timetable_slots (room_id, day_of_week, start_time)
    WHERE effective_to IS NULL;

-- ═══════════════════════════════════════════════════════════════════════════════
-- §4  NEW TABLES — v2.1 (Doc 10: Authentication & Security)
-- ═══════════════════════════════════════════════════════════════════════════════

-- ── Users ────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id           UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    username     VARCHAR(50)  UNIQUE NOT NULL,
    email        VARCHAR(255) UNIQUE NOT NULL,
    full_name    VARCHAR(100) NOT NULL,
    hashed_pwd   VARCHAR(256) NOT NULL,
    role         VARCHAR(20)  NOT NULL DEFAULT 'viewer',
    department   VARCHAR(50),
    is_active    BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT ck_users_role CHECK (role IN ('superadmin', 'admin', 'faculty', 'viewer'))
);

CREATE INDEX IF NOT EXISTS idx_users_username
    ON users (username);

CREATE INDEX IF NOT EXISTS idx_users_role
    ON users (role)
    WHERE is_active = TRUE;

-- ── Audit Log ────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS audit_log (
    id           UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      UUID         REFERENCES users(id),
    action       VARCHAR(50)  NOT NULL,
    resource     VARCHAR(100) NOT NULL,
    resource_id  VARCHAR(50),
    details      JSONB,
    ip_address   INET,
    user_agent   VARCHAR(500),
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_log_user
    ON audit_log (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_log_action
    ON audit_log (action, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_log_resource
    ON audit_log (resource, resource_id);

-- ── Edge API Keys ────────────────────────────────────────────────────────────
-- Each edge node authenticates via a pre-shared API key (SHA-256 stored).
CREATE TABLE IF NOT EXISTS edge_api_keys (
    id           UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id    VARCHAR(100) UNIQUE NOT NULL,
    api_key      VARCHAR(64)  UNIQUE NOT NULL,   -- hex-encoded SHA-256 of raw key
    description  VARCHAR(200),
    is_active    BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    last_used    TIMESTAMPTZ,
    expires_at   TIMESTAMPTZ
);

-- ═══════════════════════════════════════════════════════════════════════════════
-- §5  ALTER EXISTING TABLES — v2.1 (Docs 07, 08)
-- ═══════════════════════════════════════════════════════════════════════════════

-- ── students: face-enrollment columns (Doc 08) ──────────────────────────────
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'students' AND column_name = 'photo_path'
    ) THEN
        ALTER TABLE students ADD COLUMN photo_path VARCHAR(256);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'students' AND column_name = 'embedding'
    ) THEN
        ALTER TABLE students ADD COLUMN embedding BYTEA;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'students' AND column_name = 'embedding_updated_at'
    ) THEN
        ALTER TABLE students ADD COLUMN embedding_updated_at TIMESTAMPTZ;
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_students_section
    ON students (department, year, section)
    WHERE is_active = TRUE;

-- ── sessions: link to timetable (Doc 07) ─────────────────────────────────────
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'sessions' AND column_name = 'timetable_slot_id'
    ) THEN
        ALTER TABLE sessions
            ADD COLUMN timetable_slot_id INTEGER REFERENCES timetable_slots(id);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_sessions_timetable
    ON sessions (timetable_slot_id);

-- ═══════════════════════════════════════════════════════════════════════════════
-- §6  SEED DATA
-- ═══════════════════════════════════════════════════════════════════════════════

-- Initial superadmin account.
-- Password hash below is an Argon2id hash of the placeholder "ChangeMe@First!Login".
-- ⚠  MUST be changed on first login via the admin settings page.
INSERT INTO users (username, email, full_name, hashed_pwd, role, department)
VALUES (
    'superadmin',
    'admin@vfstr.ac.in',
    'System Administrator',
    -- Argon2id hash of "ChangeMe@First!Login"
    '$argon2id$v=19$m=65536,t=3,p=4$c21hcnRjbGFzc3NhbHQ$XZLpHuVQjiJMCW3HX6ETzg9CFlFqYcWMwJOxPLCbhqY',
    'superadmin',
    NULL
)
ON CONFLICT (username) DO NOTHING;

-- ═══════════════════════════════════════════════════════════════════════════════
-- §7  MATERIALIZED VIEW — Attendance Summary
-- ═══════════════════════════════════════════════════════════════════════════════
-- Pre-computed daily attendance percentages per session for fast dashboard queries.
-- Refresh periodically via pg_cron or application-triggered REFRESH MATERIALIZED VIEW.
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_attendance_summary AS
SELECT
    s.id           AS session_id,
    s.session_date,
    s.subject,
    s.department,
    s.year,
    s.section,
    COUNT(fa.id)                                         AS total_records,
    COUNT(fa.id) FILTER (WHERE fa.status = 'present')    AS present_count,
    CASE
        WHEN COUNT(fa.id) = 0 THEN 0
        ELSE ROUND(
            100.0 * COUNT(fa.id) FILTER (WHERE fa.status = 'present')
            / COUNT(fa.id), 2
        )
    END AS attendance_pct
FROM sessions s
LEFT JOIN final_attendance fa ON fa.session_id = s.id
GROUP BY s.id, s.session_date, s.subject, s.department, s.year, s.section
WITH NO DATA;

CREATE UNIQUE INDEX IF NOT EXISTS uq_mv_att_session
    ON mv_attendance_summary (session_id);
