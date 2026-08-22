-- SmartClass Attendance v2.1 — Full Bootstrap Schema
-- Generated from codebase SQL analysis (2026-04-23)
-- Ref: services/api/app/ — auth.py, routes_phase2.py, webhook_routes.py,
--      sessions_routes.py, timetable_v2.py, students_v2.py, holidays.py,
--      enrollment.py, redis_consumer.py, summary.py

-- ─── Extensions ──────────────────────────────────────────────────────────────

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ─── Campuses ────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS campuses (
    id          SERIAL PRIMARY KEY,
    code        VARCHAR(20)  NOT NULL UNIQUE,
    name        VARCHAR(200) NOT NULL,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- ─── Departments ─────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS departments (
    id          SERIAL PRIMARY KEY,
    code        VARCHAR(20)  NOT NULL UNIQUE,
    name        VARCHAR(200) NOT NULL,
    campus_id   INTEGER REFERENCES campuses(id),
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- ─── Users (auth) ────────────────────────────────────────────────────────────
-- Columns read by auth.py get_current_user:
--   id, username, email, full_name, hashed_pwd, role, department, is_active, created_at

CREATE TABLE IF NOT EXISTS users (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username    VARCHAR(100) NOT NULL UNIQUE,
    email       VARCHAR(255),
    full_name   VARCHAR(255),
    hashed_pwd  TEXT         NOT NULL,
    role        VARCHAR(30)  NOT NULL DEFAULT 'viewer',  -- superadmin | admin | faculty | viewer
    department  VARCHAR(50),
    is_active   BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- ─── Rooms ───────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS rooms (
    id           SERIAL PRIMARY KEY,
    room_number  VARCHAR(30) NOT NULL UNIQUE,
    building     VARCHAR(100),
    capacity     INTEGER,
    campus_id    INTEGER REFERENCES campuses(id),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ─── Subjects ────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS subjects (
    id            SERIAL PRIMARY KEY,
    code          VARCHAR(30)  NOT NULL UNIQUE,
    name          VARCHAR(200) NOT NULL,
    department_id INTEGER REFERENCES departments(id),
    semester      INTEGER,
    credits       INTEGER,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- ─── Students ────────────────────────────────────────────────────────────────
-- Columns aggregated from enrollment.py, students_v2.py, routes_phase2.py, summary.py

CREATE TABLE IF NOT EXISTS students (
    id                TEXT PRIMARY KEY,    -- e.g. '221FA18101'
    name              VARCHAR(255) NOT NULL,
    department        VARCHAR(50),
    department_id     INTEGER REFERENCES departments(id),
    year              INTEGER,
    section           VARCHAR(10),
    enrolled_at       TIMESTAMPTZ DEFAULT NOW(),
    is_active         BOOLEAN     NOT NULL DEFAULT TRUE,
    is_from_edge_event BOOLEAN    DEFAULT FALSE,
    photo_path        TEXT,
    embedding         BYTEA,
    email             VARCHAR(255),
    phone             VARCHAR(30),
    dob               DATE,
    is_lateral_entry  BOOLEAN     DEFAULT FALSE,
    enrollment_date   DATE,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ─── Guardians ───────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS guardians (
    id              SERIAL PRIMARY KEY,
    student_id      TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    name            VARCHAR(255),
    relationship    VARCHAR(50),
    phone           VARCHAR(30),
    email           VARCHAR(255),
    whatsapp_number VARCHAR(30),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(student_id, relationship)
);

-- ─── Timetable Slots ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS timetable_slots (
    id            SERIAL PRIMARY KEY,
    day_of_week   INTEGER NOT NULL,           -- 0=Monday..6=Sunday
    period_number INTEGER NOT NULL,
    start_time    TIME NOT NULL,
    end_time      TIME NOT NULL,
    subject_id    INTEGER REFERENCES subjects(id),
    subject_code  VARCHAR(30),
    subject_name  VARCHAR(200),
    faculty_id    UUID REFERENCES users(id),
    faculty_name  VARCHAR(255),
    room_id       INTEGER REFERENCES rooms(id),
    room_number   VARCHAR(30),
    department    VARCHAR(50),
    department_id INTEGER REFERENCES departments(id),
    year          INTEGER,
    section       VARCHAR(10),
    session_type  VARCHAR(5) DEFAULT 'L',     -- L=Lecture, T=Tutorial, P=Practical
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    effective_from DATE NOT NULL DEFAULT CURRENT_DATE,
    effective_to   DATE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(day_of_week, period_number, department, year, section, effective_from)
);

-- ─── Sessions ────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS sessions (
    id                UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    room_id           VARCHAR(30),
    class_id          VARCHAR(100),
    subject           VARCHAR(200),
    subject_id        INTEGER REFERENCES subjects(id),
    faculty_id        UUID REFERENCES users(id),
    timetable_slot_id INTEGER REFERENCES timetable_slots(id),
    department        VARCHAR(50),
    department_id     INTEGER REFERENCES departments(id),
    year              INTEGER,
    section           VARCHAR(10),
    session_date      DATE,
    session_type      VARCHAR(5) DEFAULT 'L',
    campus_id         INTEGER REFERENCES campuses(id),
    status            VARCHAR(20) DEFAULT 'ongoing',   -- ongoing | completed | cancelled
    started_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at          TIMESTAMPTZ,
    substitute_faculty_id UUID REFERENCES users(id)
);

-- ─── Attendance Events (raw edge events) ─────────────────────────────────────

CREATE TABLE IF NOT EXISTS attendance_events (
    id          SERIAL PRIMARY KEY,
    device_id   VARCHAR(100) NOT NULL,
    room_id     VARCHAR(30)  NOT NULL,
    student_id  TEXT         NOT NULL REFERENCES students(id),
    session_id  TEXT         NOT NULL,
    confidence  REAL,
    camera_id   VARCHAR(50),
    event_hash  VARCHAR(64)  UNIQUE,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ae_session   ON attendance_events(session_id);
CREATE INDEX IF NOT EXISTS idx_ae_student   ON attendance_events(student_id);
CREATE INDEX IF NOT EXISTS idx_ae_created   ON attendance_events(created_at);
CREATE INDEX IF NOT EXISTS idx_ae_device    ON attendance_events(device_id);

-- ─── Attendance Records (consolidated per session × student) ──────────────────

CREATE TABLE IF NOT EXISTS attendance_records (
    id              SERIAL PRIMARY KEY,
    session_id      UUID NOT NULL REFERENCES sessions(id),
    student_id      TEXT NOT NULL REFERENCES students(id),
    status          VARCHAR(20) NOT NULL DEFAULT 'absent',  -- present|absent|late|od_present|excused
    marked_via      VARCHAR(20) DEFAULT 'auto',             -- auto|manual|edge
    marked_by       UUID REFERENCES users(id),
    marked_at       TIMESTAMPTZ DEFAULT NOW(),
    face_confidence REAL,
    is_overridden   BOOLEAN DEFAULT FALSE,
    override_reason TEXT,
    updated_at      TIMESTAMPTZ,
    UNIQUE(session_id, student_id)
);

CREATE INDEX IF NOT EXISTS idx_ar_session  ON attendance_records(session_id);
CREATE INDEX IF NOT EXISTS idx_ar_student  ON attendance_records(student_id);

-- ─── Edge Nodes ──────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS edge_nodes (
    id          SERIAL PRIMARY KEY,
    device_id   VARCHAR(100) NOT NULL UNIQUE,
    room_id     VARCHAR(30),
    last_seen   TIMESTAMPTZ DEFAULT NOW(),
    is_active   BOOLEAN DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ─── Edge API Keys ───────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS edge_api_keys (
    id          SERIAL PRIMARY KEY,
    device_id   VARCHAR(100) NOT NULL,
    api_key     VARCHAR(128) NOT NULL,     -- SHA-256 hash of the actual key
    is_active   BOOLEAN     NOT NULL DEFAULT TRUE,
    expires_at  TIMESTAMPTZ,
    last_used   TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_eak_device ON edge_api_keys(device_id);

-- ─── Audit Log ───────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS audit_log (
    id          SERIAL PRIMARY KEY,
    user_id     UUID REFERENCES users(id),
    action      VARCHAR(100) NOT NULL,
    resource    VARCHAR(100),
    resource_id VARCHAR(255),
    details     JSONB,
    ip_address  INET,
    user_agent  TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_log(action);

-- ─── Holidays ────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS holidays (
    id            SERIAL PRIMARY KEY,
    campus_id     INTEGER NOT NULL REFERENCES campuses(id),
    holiday_date  DATE NOT NULL,
    name          VARCHAR(255) NOT NULL,
    type          VARCHAR(30) DEFAULT 'university',   -- national|state|university|exam_suspension
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(campus_id, holiday_date)
);

-- ─── OD Requests ─────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS od_requests (
    id                  SERIAL PRIMARY KEY,
    student_id          TEXT NOT NULL REFERENCES students(id),
    session_ids         UUID[] NOT NULL DEFAULT '{}',
    reason              TEXT,
    event_name          VARCHAR(255),
    event_type          VARCHAR(50),
    status              VARCHAR(30) NOT NULL DEFAULT 'pending',  -- pending|faculty_approved|hod_approved|rejected
    faculty_approved_by UUID REFERENCES users(id),
    hod_approved_by     UUID REFERENCES users(id),
    rejection_reason    TEXT,
    applied_on          TIMESTAMPTZ DEFAULT NOW(),
    resolved_at         TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ─── Condonation Requests ────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS condonation_requests (
    id                  SERIAL PRIMARY KEY,
    student_id          TEXT NOT NULL REFERENCES students(id),
    subject_id          INTEGER REFERENCES subjects(id),
    session_ids         UUID[] DEFAULT '{}',
    sessions_condoned   INTEGER DEFAULT 0,
    reason              TEXT,
    supporting_doc_path TEXT,
    hod_id              UUID REFERENCES users(id),
    hod_decision        VARCHAR(20) DEFAULT 'pending',   -- pending|approved|rejected
    hod_remarks         TEXT,
    applied_on          TIMESTAMPTZ DEFAULT NOW(),
    resolved_at         TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    condonation_ground  VARCHAR(30) NOT NULL DEFAULT 'other'
);

-- ═══════════════════════════════════════════════════════════════════════════════
--  SEED DATA — Minimal records for hackathon demo
-- ═══════════════════════════════════════════════════════════════════════════════

-- Campus
INSERT INTO campuses (code, name) VALUES ('GNT', 'Guntur Campus')
ON CONFLICT (code) DO NOTHING;

-- Departments
INSERT INTO departments (code, name, campus_id)
VALUES
    ('AIML', 'Artificial Intelligence and Machine Learning', (SELECT id FROM campuses WHERE code='GNT')),
    ('CSE',  'Computer Science and Engineering',              (SELECT id FROM campuses WHERE code='GNT')),
    ('ECE',  'Electronics and Communication Engineering',    (SELECT id FROM campuses WHERE code='GNT'))
ON CONFLICT (code) DO NOTHING;

-- Rooms
INSERT INTO rooms (room_number, building, capacity, campus_id)
VALUES
    ('A101', 'Block A', 70, (SELECT id FROM campuses WHERE code='GNT')),
    ('A102', 'Block A', 70, (SELECT id FROM campuses WHERE code='GNT')),
    ('A201', 'Block A', 70, (SELECT id FROM campuses WHERE code='GNT'))
ON CONFLICT (room_number) DO NOTHING;

-- Admin user (password: admin123 — Argon2id hash)
-- IMPORTANT: Change these passwords immediately in production!
INSERT INTO users (username, email, full_name, hashed_pwd, role, department)
VALUES 
(
    'admin',
    'admin@smartclass.local',
    'System Administrator',
    '$argon2id$v=19$m=65536,t=3,p=4$qd74Jydc3F2GBbzXdPVDNA$4WbEINjXuGkkKbgqsN8sCU5XDefgREtcYP9Wuamn2JA',
    'superadmin',
    NULL
),
(
    'hod_cse',
    'hod_cse@smartclass.local',
    'CSE Department Head',
    '$argon2id$v=19$m=65536,t=3,p=4$qd74Jydc3F2GBbzXdPVDNA$4WbEINjXuGkkKbgqsN8sCU5XDefgREtcYP9Wuamn2JA',
    'hod',
    'CSE'
),
(
    'faculty_john',
    'faculty_john@smartclass.local',
    'Prof. John Doe',
    '$argon2id$v=19$m=65536,t=3,p=4$qd74Jydc3F2GBbzXdPVDNA$4WbEINjXuGkkKbgqsN8sCU5XDefgREtcYP9Wuamn2JA',
    'faculty',
    'CSE'
),
(
    'viewer_demo',
    'viewer_demo@smartclass.local',
    'Auditor Viewer',
    '$argon2id$v=19$m=65536,t=3,p=4$qd74Jydc3F2GBbzXdPVDNA$4WbEINjXuGkkKbgqsN8sCU5XDefgREtcYP9Wuamn2JA',
    'viewer',
    NULL
) ON CONFLICT (username) DO NOTHING;

-- Demo students for the student portal.
-- The portal authenticates on roll number + date of birth, so a student row
-- must exist before anyone can sign in; without this seed a fresh database
-- rejects every portal login with "Invalid student ID or date of birth".
-- IMPORTANT: remove or replace these rows before a production rollout.
INSERT INTO students (id, name, department, year, section, dob, is_active)
VALUES
    ('22CS1A0541', 'Balaji R',     'CSE', 3, 'A', DATE '2004-05-15', TRUE),
    ('211FA04001', 'Rahul Sharma', 'CSE', 3, 'A', DATE '2003-05-15', TRUE),
    ('211FA04002', 'Priya Patel',  'CSE', 3, 'A', DATE '2003-08-22', TRUE)
ON CONFLICT (id) DO NOTHING;

-- Demo edge node API key (unhashed key: demo-edge-key-001)
INSERT INTO edge_api_keys (device_id, api_key, is_active)
VALUES (
    'EDGE-A101',
    -- SHA-256 of 'demo-edge-key-001'
    encode(digest('demo-edge-key-001', 'sha256'), 'hex'),
    TRUE
) ON CONFLICT DO NOTHING;

-- Demo edge node
INSERT INTO edge_nodes (device_id, room_id)
VALUES ('EDGE-A101', 'A101')
ON CONFLICT (device_id) DO UPDATE SET last_seen = NOW();

-- ═══════════════════════════════════════════════════════════════════════════════
--  LANGGRAPH CHECKPOINTER & AI AGENT ECOSYSTEM TABLES (Migration 0016 Sync)
-- ═══════════════════════════════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS checkpoints (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    checkpoint_id TEXT NOT NULL,
    parent_checkpoint_id TEXT,
    type TEXT,
    checkpoint BYTEA NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);

CREATE TABLE IF NOT EXISTS checkpoint_writes (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    checkpoint_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    idx INT NOT NULL,
    channel TEXT NOT NULL,
    type TEXT,
    value BYTEA NOT NULL,
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);

CREATE TABLE IF NOT EXISTS agent_audit_log (
    id BIGSERIAL PRIMARY KEY,
    user_id INT,
    role VARCHAR(50) NOT NULL DEFAULT 'system',
    agent VARCHAR(100) NOT NULL,
    tool_called VARCHAR(100),
    prompt_summary VARCHAR(500),
    args_summary VARCHAR(2048),
    duration_ms INT,
    result_status VARCHAR(50) NOT NULL DEFAULT 'SUCCESS',
    result_summary VARCHAR(500),
    job_id VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS od_documents (
    id SERIAL PRIMARY KEY,
    od_request_id INT REFERENCES od_requests(id) ON DELETE CASCADE,
    document_url TEXT NOT NULL,
    extracted_text TEXT,
    has_official_seal BOOLEAN DEFAULT FALSE,
    has_signature BOOLEAN DEFAULT FALSE,
    scan_confidence FLOAT DEFAULT 0.0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS condonation_outcomes (
    id SERIAL PRIMARY KEY,
    student_id TEXT NOT NULL,
    semester INT,
    category TEXT,
    attendance_pct_at_request DECIMAL(5,2),
    shortfall_sessions INT,
    decision TEXT,
    decided_by TEXT,
    decided_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS voice_embeddings (
    id SERIAL PRIMARY KEY,
    student_id TEXT NOT NULL REFERENCES students(id),
    embedding BYTEA NOT NULL,
    enrolled_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    audio_duration_sec FLOAT,
    snr_db FLOAT,
    UNIQUE(student_id)
);

ALTER TABLE attendance_events
    ADD COLUMN IF NOT EXISTS proxy_flag BOOLEAN DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS proxy_anomaly_score FLOAT;

CREATE INDEX IF NOT EXISTS idx_att_events_proxy_lookup
    ON attendance_events(student_id, created_at DESC);

CREATE TABLE IF NOT EXISTS mark_appeals (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(50) NOT NULL,
    student_name VARCHAR(150),
    subject_code VARCHAR(50) NOT NULL,
    subject_name VARCHAR(150),
    assessment_type VARCHAR(50) NOT NULL,
    original_marks NUMERIC(5,2) NOT NULL,
    max_marks NUMERIC(5,2) NOT NULL DEFAULT 30,
    appeal_reason TEXT NOT NULL,
    evidence_doc TEXT,
    fee_paid BOOLEAN DEFAULT TRUE,
    fee_amount NUMERIC(8,2) DEFAULT 200,
    status VARCHAR(50) NOT NULL DEFAULT 'pending',
    submitted_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP WITH TIME ZONE,
    revised_marks NUMERIC(5,2),
    resolver_notes TEXT,
    sla_deadline TIMESTAMP WITH TIME ZONE
);

INSERT INTO mark_appeals (id, student_id, student_name, subject_code, subject_name, assessment_type, original_marks, max_marks, appeal_reason, fee_paid, fee_amount, status, submitted_at, sla_deadline)
VALUES 
(101, '21B91A0501', 'Balaji G', 'CS301', 'Database Systems', 'mid1', 24, 30, 'Discrepancy in Query Optimization question evaluation (Q4b). Answer matched standard textbook formulation.', TRUE, 200, 'pending', NOW() - INTERVAL '36 hours', NOW() + INTERVAL '36 hours'),
(102, '21B91A0512', 'Ananya Sharma', 'CS302', 'Operating Systems', 'mid2', 21, 30, 'Scheduler algorithm deadlock question partial credit requested due to step-by-step Gantt chart calculation.', TRUE, 200, 'under_review', NOW() - INTERVAL '50 hours', NOW() + INTERVAL '22 hours'),
(103, '21B91A0545', 'Karthik Verma', 'AI301', 'Machine Learning', 'lab', 18, 30, 'Code compilation verified by lab instructor during exam time slot.', TRUE, 200, 'resolved_revised', NOW() - INTERVAL '90 hours', NOW() - INTERVAL '18 hours')
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS fee_status (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(50) NOT NULL,
    student_name VARCHAR(150),
    department VARCHAR(50),
    year INT,
    section VARCHAR(10),
    fee_due NUMERIC(10,2) DEFAULT 0,
    fee_status VARCHAR(50) DEFAULT 'paid',
    exam_barred_due_fee BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS r_grade_ledger (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(50) NOT NULL,
    student_name VARCHAR(150),
    department VARCHAR(50),
    year INT,
    subject_code VARCHAR(50),
    subject_name VARCHAR(150),
    semester_barred VARCHAR(50),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS faculty_workload (
    id SERIAL PRIMARY KEY,
    faculty_id VARCHAR(50) NOT NULL,
    faculty_name VARCHAR(150),
    department VARCHAR(50),
    sessions_this_week INT DEFAULT 0,
    expected_weekly_hours INT DEFAULT 16,
    conducted_hours INT DEFAULT 0,
    variance_pct NUMERIC(5,2) DEFAULT 0.0,
    subjects TEXT[] DEFAULT '{}',
    sessions_this_month INT DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);


