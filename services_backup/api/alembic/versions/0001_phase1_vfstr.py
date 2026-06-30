"""Phase 1 — VFSTR normalized schema: campuses, departments, rooms, subjects,
holidays, guardians, session_type enum, timetable & session v2 columns.

Revision ID: 0001_phase1_vfstr
Revises: None
Create Date: 2026-03-12
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_phase1_vfstr"
down_revision: str | None = "0000_core_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ── 1. Campuses ──────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS campuses (
            id SERIAL PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            code VARCHAR(20) UNIQUE NOT NULL,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
    """
    )

    # ── 2. Departments ───────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS departments (
            id SERIAL PRIMARY KEY,
            campus_id INT REFERENCES campuses(id),
            school_name VARCHAR(100),
            name VARCHAR(100) NOT NULL,
            code VARCHAR(10) UNIQUE NOT NULL,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
    """
    )

    # ── 3. Rooms ─────────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS rooms (
            id SERIAL PRIMARY KEY,
            campus_id INT REFERENCES campuses(id),
            building VARCHAR(100),
            room_number VARCHAR(50),
            capacity INT,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
    """
    )

    # ── 4. Subjects ──────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS subjects (
            id SERIAL PRIMARY KEY,
            code VARCHAR(30) UNIQUE NOT NULL,
            name VARCHAR(200) NOT NULL,
            department_id INT REFERENCES departments(id),
            year INT CHECK (year BETWEEN 1 AND 4),
            semester INT CHECK (semester BETWEEN 1 AND 8),
            credits INT,
            has_lecture BOOLEAN DEFAULT TRUE,
            has_tutorial BOOLEAN DEFAULT FALSE,
            has_practical BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
    """
    )

    # ── 5. session_type_enum ─────────────────────────────────────────────
    op.execute(
        """
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'session_type_enum') THEN
                CREATE TYPE session_type_enum AS ENUM ('L', 'T', 'P');
            END IF;
        END $$;
    """
    )

    # ── 6. Holidays ──────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS holidays (
            id SERIAL PRIMARY KEY,
            campus_id INT REFERENCES campuses(id),
            holiday_date DATE NOT NULL,
            name VARCHAR(200) NOT NULL,
            type VARCHAR(50) CHECK (type IN ('national', 'state', 'university', 'exam_suspension')),
            created_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE (campus_id, holiday_date)
        );
    """
    )

    # ── 7. Add v2 columns to timetable_slots ─────────────────────────────
    op.execute(
        """
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'timetable_slots' AND column_name = 'department_id'
            ) THEN
                ALTER TABLE timetable_slots ADD COLUMN department_id INT REFERENCES departments(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'timetable_slots' AND column_name = 'subject_id'
            ) THEN
                ALTER TABLE timetable_slots ADD COLUMN subject_id INT REFERENCES subjects(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'timetable_slots' AND column_name = 'faculty_id'
            ) THEN
                ALTER TABLE timetable_slots ADD COLUMN faculty_id UUID REFERENCES users(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'timetable_slots' AND column_name = 'room_id_fk'
            ) THEN
                ALTER TABLE timetable_slots ADD COLUMN room_id_fk INT REFERENCES rooms(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'timetable_slots' AND column_name = 'session_type'
            ) THEN
                ALTER TABLE timetable_slots ADD COLUMN session_type session_type_enum NOT NULL DEFAULT 'L';
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'timetable_slots' AND column_name = 'campus_id'
            ) THEN
                ALTER TABLE timetable_slots ADD COLUMN campus_id INT REFERENCES campuses(id);
            END IF;
        END $$;
    """
    )

    # ── 8. Add v2 columns to sessions ────────────────────────────────────
    op.execute(
        """
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'subject_id'
            ) THEN
                ALTER TABLE sessions ADD COLUMN subject_id INT REFERENCES subjects(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'faculty_id'
            ) THEN
                ALTER TABLE sessions ADD COLUMN faculty_id UUID REFERENCES users(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'room_id_fk'
            ) THEN
                ALTER TABLE sessions ADD COLUMN room_id_fk INT REFERENCES rooms(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'department_id'
            ) THEN
                ALTER TABLE sessions ADD COLUMN department_id INT REFERENCES departments(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'year'
            ) THEN
                ALTER TABLE sessions ADD COLUMN year SMALLINT;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'section'
            ) THEN
                ALTER TABLE sessions ADD COLUMN section VARCHAR(5);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'session_date'
            ) THEN
                ALTER TABLE sessions ADD COLUMN session_date DATE;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'start_time'
            ) THEN
                ALTER TABLE sessions ADD COLUMN start_time TIME;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'end_time'
            ) THEN
                ALTER TABLE sessions ADD COLUMN end_time TIME;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'session_type'
            ) THEN
                ALTER TABLE sessions ADD COLUMN session_type session_type_enum DEFAULT 'L';
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'campus_id'
            ) THEN
                ALTER TABLE sessions ADD COLUMN campus_id INT REFERENCES campuses(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'status'
            ) THEN
                ALTER TABLE sessions ADD COLUMN status VARCHAR(20) DEFAULT 'scheduled'
                    CHECK (status IN ('scheduled','ongoing','completed','cancelled'));
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'is_substitute'
            ) THEN
                ALTER TABLE sessions ADD COLUMN is_substitute BOOLEAN DEFAULT FALSE;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'substitute_faculty_id'
            ) THEN
                ALTER TABLE sessions ADD COLUMN substitute_faculty_id UUID REFERENCES users(id);
            END IF;
        END $$;
    """
    )

    # ── 9. Unique constraint on sessions (timetable_slot_id, session_date)
    op.execute(
        """
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_indexes
                WHERE schemaname = 'public' AND indexname = 'uq_session_slot_date'
            )
            AND EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'timetable_slot_id'
            )
            AND EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'sessions' AND column_name = 'session_date'
            ) THEN
                CREATE UNIQUE INDEX uq_session_slot_date
                    ON sessions (timetable_slot_id, session_date)
                    WHERE timetable_slot_id IS NOT NULL AND session_date IS NOT NULL;
            END IF;
        END $$;
    """
    )

    # ── 10. Add v2 columns to students ───────────────────────────────────
    op.execute(
        """
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'students' AND column_name = 'email'
            ) THEN
                ALTER TABLE students ADD COLUMN email VARCHAR(200);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'students' AND column_name = 'phone'
            ) THEN
                ALTER TABLE students ADD COLUMN phone VARCHAR(20);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'students' AND column_name = 'department_id'
            ) THEN
                ALTER TABLE students ADD COLUMN department_id INT REFERENCES departments(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'students' AND column_name = 'campus_id'
            ) THEN
                ALTER TABLE students ADD COLUMN campus_id INT REFERENCES campuses(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'students' AND column_name = 'is_lateral_entry'
            ) THEN
                ALTER TABLE students ADD COLUMN is_lateral_entry BOOLEAN DEFAULT FALSE;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'students' AND column_name = 'enrollment_date'
            ) THEN
                ALTER TABLE students ADD COLUMN enrollment_date DATE;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'students' AND column_name = 'dob'
            ) THEN
                ALTER TABLE students ADD COLUMN dob DATE;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'students' AND column_name = 'face_encoding'
            ) THEN
                ALTER TABLE students ADD COLUMN face_encoding JSONB;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'students' AND column_name = 'face_image_path'
            ) THEN
                ALTER TABLE students ADD COLUMN face_image_path VARCHAR(500);
            END IF;
        END $$;
    """
    )

    # ── 11. Guardians ────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS guardians (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(20) REFERENCES students(id) ON DELETE CASCADE,
            name VARCHAR(200) NOT NULL,
            relationship VARCHAR(50) CHECK (relationship IN ('father','mother','guardian','spouse')),
            phone VARCHAR(20),
            email VARCHAR(200),
            whatsapp_number VARCHAR(20),
            preferred_language VARCHAR(10) DEFAULT 'en' CHECK (preferred_language IN ('en','te')),
            opt_out_sms BOOLEAN DEFAULT FALSE,
            opt_out_email BOOLEAN DEFAULT FALSE,
            opt_out_whatsapp BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
    """
    )

    # ── Indexes ──────────────────────────────────────────────────────────
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_holidays_campus_date
            ON holidays (campus_id, holiday_date);
        CREATE INDEX IF NOT EXISTS idx_guardians_student
            ON guardians (student_id);
        CREATE INDEX IF NOT EXISTS idx_departments_campus
            ON departments (campus_id);
        CREATE INDEX IF NOT EXISTS idx_rooms_campus
            ON rooms (campus_id);
        CREATE INDEX IF NOT EXISTS idx_subjects_dept
            ON subjects (department_id);
        CREATE INDEX IF NOT EXISTS idx_sessions_date
            ON sessions (session_date);
    """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS guardians CASCADE;")
    op.execute("DROP TABLE IF EXISTS holidays CASCADE;")
    op.execute("DROP TABLE IF EXISTS subjects CASCADE;")
    op.execute("DROP TABLE IF EXISTS rooms CASCADE;")
    op.execute("DROP TABLE IF EXISTS departments CASCADE;")
    op.execute("DROP TABLE IF EXISTS campuses CASCADE;")
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_type WHERE typname = 'session_type_enum') THEN
                DROP TYPE session_type_enum;
            END IF;
        END $$;
    """
    )
