"""Core schema baseline for SmartClass API.

Revision ID: 0000_core_schema
Revises: None
Create Date: 2026-03-20
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0000_core_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS students (
            id          VARCHAR(20)  PRIMARY KEY,
            name        VARCHAR(100) NOT NULL,
            department  VARCHAR(50),
            year        SMALLINT,
            section     VARCHAR(10),
            enrolled_at TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            is_active   BOOLEAN      NOT NULL DEFAULT TRUE
        );
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS edge_nodes (
            device_id     VARCHAR(50)  PRIMARY KEY,
            room_id       VARCHAR(20)  NOT NULL,
            building      VARCHAR(50),
            floor         SMALLINT,
            ip_address    INET,
            last_seen     TIMESTAMPTZ,
            model_version VARCHAR(20),
            is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
            registered_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            id             UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
            room_id        VARCHAR(20)  NOT NULL,
            class_id       VARCHAR(50)  NOT NULL,
            subject        VARCHAR(100),
            started_at     TIMESTAMPTZ  NOT NULL,
            ended_at       TIMESTAMPTZ,
            posted_to_erp  BOOLEAN      NOT NULL DEFAULT FALSE,
            erp_post_time  TIMESTAMPTZ
        );
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS attendance_events (
            id          BIGSERIAL PRIMARY KEY,
            device_id   VARCHAR(50)  NOT NULL,
            room_id     VARCHAR(20)  NOT NULL,
            student_id  VARCHAR(20)  NOT NULL,
            session_id  VARCHAR(200) NOT NULL,
            confidence  FLOAT,
            camera_id   VARCHAR(50),
            created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS final_attendance (
            id          BIGSERIAL PRIMARY KEY,
            student_id  VARCHAR(20)  NOT NULL,
            session_id  UUID         NOT NULL REFERENCES sessions(id),
            status      VARCHAR(10)  NOT NULL DEFAULT 'present',
            source      VARCHAR(20)  NOT NULL DEFAULT 'auto',
            marked_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            reason      VARCHAR(200)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS timetable_slots (
            id              SERIAL       PRIMARY KEY,
            department      VARCHAR(50)  NOT NULL,
            year            SMALLINT     NOT NULL,
            section         VARCHAR(10)  NOT NULL,
            day_of_week     SMALLINT     NOT NULL,
            period          SMALLINT     NOT NULL,
            start_time      TIME         NOT NULL,
            end_time        TIME         NOT NULL,
            subject_code    VARCHAR(20),
            subject_name    VARCHAR(100) NOT NULL,
            room_id         VARCHAR(20),
            faculty_name    VARCHAR(100),
            is_lab          BOOLEAN      NOT NULL DEFAULT FALSE,
            effective_from  DATE         NOT NULL,
            effective_to    DATE,
            created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_timetable_slot
                UNIQUE (department, year, section, day_of_week, period, effective_from),
            CONSTRAINT ck_timetable_day CHECK (day_of_week BETWEEN 0 AND 6),
            CONSTRAINT ck_timetable_period CHECK (period BETWEEN 1 AND 10),
            CONSTRAINT ck_timetable_year CHECK (year BETWEEN 1 AND 6),
            CONSTRAINT ck_timetable_times CHECK (end_time > start_time)
        );
        """
    )

    op.execute(
        """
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
        """
    )

    op.execute(
        """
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
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS edge_api_keys (
            id           UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
            device_id    VARCHAR(100) UNIQUE NOT NULL,
            api_key      VARCHAR(64)  UNIQUE NOT NULL,
            description  VARCHAR(200),
            is_active    BOOLEAN      NOT NULL DEFAULT TRUE,
            created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            last_used    TIMESTAMPTZ,
            expires_at   TIMESTAMPTZ
        );
        """
    )

    op.execute(
        """
        INSERT INTO users (username, email, full_name, hashed_pwd, role, department)
        VALUES (
            'superadmin',
            'admin@vfstr.ac.in',
            'System Administrator',
            '$argon2id$v=19$m=65536,t=3,p=4$c21hcnRjbGFzc3NhbHQ$XZLpHuVQjiJMCW3HX6ETzg9CFlFqYcWMwJOxPLCbhqY',
            'superadmin',
            NULL
        )
        ON CONFLICT (username) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS edge_api_keys CASCADE;")
    op.execute("DROP TABLE IF EXISTS audit_log CASCADE;")
    op.execute("DROP TABLE IF EXISTS timetable_slots CASCADE;")
    op.execute("DROP TABLE IF EXISTS final_attendance CASCADE;")
    op.execute("DROP TABLE IF EXISTS attendance_events CASCADE;")
    op.execute("DROP TABLE IF EXISTS edge_nodes CASCADE;")
    op.execute("DROP TABLE IF EXISTS students CASCADE;")
    op.execute("DROP TABLE IF EXISTS sessions CASCADE;")
    op.execute("DROP TABLE IF EXISTS users CASCADE;")
