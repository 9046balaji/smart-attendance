"""Add tables for Exam Seating & Invigilator Console.

Revision ID: 0020_exam_console
Revises: 0019_grievance_desk
Create Date: 2026-08-21
"""

from collections.abc import Sequence
from alembic import op

revision: str = "0020_exam_console"
down_revision: str | None = "0019_grievance_desk"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS exam_halls (
            id SERIAL PRIMARY KEY,
            room_no VARCHAR(50) NOT NULL UNIQUE,
            building VARCHAR(100) NOT NULL DEFAULT 'Main Block',
            capacity INT NOT NULL DEFAULT 40,
            benches_per_row INT NOT NULL DEFAULT 5,
            rows_count INT NOT NULL DEFAULT 4
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS exam_schedules (
            id SERIAL PRIMARY KEY,
            code VARCHAR(50) NOT NULL UNIQUE,
            subject_code VARCHAR(20) NOT NULL,
            subject_name VARCHAR(150) NOT NULL,
            exam_date DATE NOT NULL,
            session VARCHAR(20) NOT NULL DEFAULT 'FN',
            total_candidates INT NOT NULL DEFAULT 0
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS exam_seating_plans (
            id SERIAL PRIMARY KEY,
            exam_id INT NOT NULL REFERENCES exam_schedules(id) ON DELETE CASCADE,
            room_no VARCHAR(50) NOT NULL,
            bench_no INT NOT NULL,
            seat_position VARCHAR(10) NOT NULL DEFAULT 'LEFT',
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            CONSTRAINT uq_seating_position UNIQUE (exam_id, room_no, bench_no, seat_position)
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS invigilator_duties (
            id SERIAL PRIMARY KEY,
            exam_id INT NOT NULL REFERENCES exam_schedules(id) ON DELETE CASCADE,
            room_no VARCHAR(50) NOT NULL,
            faculty_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role VARCHAR(50) NOT NULL DEFAULT 'INVIGILATOR',
            CONSTRAINT uq_duty_assignment UNIQUE (exam_id, room_no, faculty_id)
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS invigilator_duties;")
    op.execute("DROP TABLE IF EXISTS exam_seating_plans;")
    op.execute("DROP TABLE IF EXISTS exam_schedules;")
    op.execute("DROP TABLE IF EXISTS exam_halls;")
