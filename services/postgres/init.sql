-- services/postgres/init.sql — Central Database Schema
-- Ref: PRD §8 Data Model, 02_IMPLEMENTATION_ROADMAP.md
--      03_PERFORMANCE_UPGRADE_PLAN.md §PostgreSQL Tuning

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
-- Ref: 03_PERFORMANCE_UPGRADE_PLAN.md §PostgreSQL Tuning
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

-- ── Indexes — Performance Upgrade Plan §PostgreSQL Tuning ────────────────────
CREATE INDEX IF NOT EXISTS idx_att_evt_student_date
    ON attendance_events(student_id, created_at);

CREATE INDEX IF NOT EXISTS idx_att_evt_room_session
    ON attendance_events(room_id, session_id);

CREATE INDEX IF NOT EXISTS idx_final_att_student
    ON final_attendance(student_id);

CREATE INDEX IF NOT EXISTS idx_final_att_session
    ON final_attendance(session_id);

CREATE INDEX IF NOT EXISTS idx_sessions_room_time
    ON sessions(room_id, started_at);

-- ── Student lookup cache support ─────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_students_active
    ON students(is_active, department);
