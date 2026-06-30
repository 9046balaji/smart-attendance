"""Phase 2 — Attendance recording, OD/condonation, review cycles, notifications,
MOOC tracking, and performance indexes.

Revision ID: 0002_phase2_attendance
Revises: 0001_phase1_vfstr
Create Date: 2026-03-12
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_phase2_attendance"
down_revision: str | None = "0001_phase1_vfstr"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ── 1. attendance_status_enum ────────────────────────────────────────
    op.execute(
        """
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'attendance_status_enum') THEN
                CREATE TYPE attendance_status_enum AS ENUM (
                    'present', 'absent', 'od_present', 'medical_leave', 'late', 'excused'
                );
            END IF;
        END $$;
    """
    )

    # ── 2. attendance_records ────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS attendance_records (
            id SERIAL PRIMARY KEY,
            session_id UUID REFERENCES sessions(id) ON DELETE CASCADE,
            student_id VARCHAR(20) REFERENCES students(id) ON DELETE CASCADE,
            status attendance_status_enum NOT NULL DEFAULT 'absent',
            marked_by UUID REFERENCES users(id),
            marked_at TIMESTAMPTZ,
            face_confidence FLOAT,
            marked_via VARCHAR(20) CHECK (marked_via IN ('face_recognition','manual','qr_code','bulk')),
            override_reason TEXT,
            is_overridden BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(session_id, student_id)
        );
    """
    )

    # ── 3. od_requests ───────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS od_requests (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(20) REFERENCES students(id),
            session_ids UUID[] NOT NULL,
            reason TEXT NOT NULL,
            event_name VARCHAR(200),
            event_type VARCHAR(50) CHECK (event_type IN (
                'hackathon','sports','cultural','industrial_visit',
                'internship','competition','university_activity','other'
            )),
            applied_on TIMESTAMPTZ DEFAULT NOW(),
            faculty_approved_by UUID REFERENCES users(id),
            hod_approved_by UUID REFERENCES users(id),
            status VARCHAR(20) DEFAULT 'pending' CHECK (status IN (
                'pending','faculty_approved','hod_approved','rejected'
            )),
            rejection_reason TEXT,
            supporting_doc_path VARCHAR(500),
            resolved_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
    """
    )

    # ── 4. condonation_requests ──────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS condonation_requests (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(20) REFERENCES students(id),
            subject_id INT REFERENCES subjects(id),
            session_ids UUID[],
            reason TEXT NOT NULL,
            supporting_doc_path VARCHAR(500),
            applied_on TIMESTAMPTZ DEFAULT NOW(),
            hod_id UUID REFERENCES users(id),
            hod_decision VARCHAR(20) DEFAULT 'pending'
                CHECK (hod_decision IN ('pending','approved','rejected')),
            hod_remarks TEXT,
            sessions_condoned INT DEFAULT 0,
            resolved_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
    """
    )

    # ── 5. review_cycles ─────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS review_cycles (
            id SERIAL PRIMARY KEY,
            semester_start DATE NOT NULL,
            review_week INT CHECK (review_week IN (4, 8, 12, 15)),
            review_date DATE NOT NULL,
            department_id INT REFERENCES departments(id),
            generated_at TIMESTAMPTZ DEFAULT NOW(),
            report_path VARCHAR(500),
            notifications_sent INT DEFAULT 0
        );
    """
    )

    # ── 6. notification_log ──────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS notification_log (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(20) REFERENCES students(id),
            guardian_id INT REFERENCES guardians(id),
            notification_type VARCHAR(20) CHECK (notification_type IN ('email','sms','whatsapp')),
            trigger_event VARCHAR(50),
            message_content TEXT,
            sent_at TIMESTAMPTZ DEFAULT NOW(),
            delivery_status VARCHAR(20) DEFAULT 'pending'
                CHECK (delivery_status IN ('pending','sent','failed','delivered')),
            provider_message_id VARCHAR(200),
            error_message TEXT
        );
    """
    )

    # ── 7. mooc_enrollments ──────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mooc_enrollments (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(20) REFERENCES students(id),
            course_name VARCHAR(300) NOT NULL,
            platform VARCHAR(50) CHECK (platform IN ('Swayam','NPTEL','Coursera','edX','other')),
            course_code VARCHAR(100),
            credits INT,
            enrollment_date DATE,
            completion_date DATE,
            completion_status VARCHAR(20) DEFAULT 'enrolled'
                CHECK (completion_status IN ('enrolled','in_progress','completed','failed')),
            certificate_path VARCHAR(500),
            verified_by UUID REFERENCES users(id),
            verified_at TIMESTAMPTZ,
            semester INT,
            academic_year VARCHAR(10),
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
    """
    )

    # ── 8. Performance indexes ───────────────────────────────────────────
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_attendance_records_session_student
            ON attendance_records (session_id, student_id);
        CREATE INDEX IF NOT EXISTS idx_attendance_records_student
            ON attendance_records (student_id);
        CREATE INDEX IF NOT EXISTS idx_attendance_records_status
            ON attendance_records (status);

        CREATE INDEX IF NOT EXISTS idx_sessions_date_dept_section
            ON sessions (session_date, department_id, section);
        CREATE INDEX IF NOT EXISTS idx_sessions_subject_type
            ON sessions (subject_id, session_type);
        CREATE INDEX IF NOT EXISTS idx_sessions_faculty
            ON sessions (faculty_id);

        CREATE INDEX IF NOT EXISTS idx_od_requests_student
            ON od_requests (student_id);
        CREATE INDEX IF NOT EXISTS idx_od_requests_status
            ON od_requests (status);

        CREATE INDEX IF NOT EXISTS idx_condonation_student_subject
            ON condonation_requests (student_id, subject_id);

        CREATE INDEX IF NOT EXISTS idx_notification_student
            ON notification_log (student_id);
        CREATE INDEX IF NOT EXISTS idx_notification_trigger
            ON notification_log (trigger_event);

        CREATE INDEX IF NOT EXISTS idx_mooc_student
            ON mooc_enrollments (student_id);
        CREATE INDEX IF NOT EXISTS idx_mooc_platform
            ON mooc_enrollments (platform);

        CREATE INDEX IF NOT EXISTS idx_review_cycles_dept
            ON review_cycles (department_id, review_week);
    """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS mooc_enrollments CASCADE;")
    op.execute("DROP TABLE IF EXISTS notification_log CASCADE;")
    op.execute("DROP TABLE IF EXISTS review_cycles CASCADE;")
    op.execute("DROP TABLE IF EXISTS condonation_requests CASCADE;")
    op.execute("DROP TABLE IF EXISTS od_requests CASCADE;")
    op.execute("DROP TABLE IF EXISTS attendance_records CASCADE;")
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_type WHERE typname = 'attendance_status_enum') THEN
                DROP TYPE attendance_status_enum;
            END IF;
        END $$;
    """
    )
