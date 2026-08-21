"""Add formal DDL migration for student portal tables with Foreign Key constraints and standardized TEXT student_id.

Revision ID: 0018_student_portal_tables
Revises: 0017_unique_email_indexes
Create Date: 2026-08-21
"""

from collections.abc import Sequence
from alembic import op

revision: str = "0018_student_portal_tables"
down_revision: str | None = "0017_unique_email_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ── 1. internal_marks ──────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS internal_marks (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            subject_code VARCHAR(20) NOT NULL,
            subject_name VARCHAR(100) NOT NULL,
            semester VARCHAR(20) NOT NULL,
            mid1 REAL,
            mid2 REAL,
            assignment REAL,
            attendance REAL,
            total_obtained REAL,
            total_max REAL DEFAULT 30.0
        );
        """
    )

    # ── 2. semester_results ────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS semester_results (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            semester VARCHAR(20) NOT NULL,
            sgpa REAL NOT NULL,
            cgpa REAL NOT NULL
        );
        """
    )

    # ── 3. semester_result_subjects ────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS semester_result_subjects (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            semester VARCHAR(20) NOT NULL,
            subject_code VARCHAR(20) NOT NULL,
            subject_name VARCHAR(100) NOT NULL,
            grade VARCHAR(5) NOT NULL,
            credits INT NOT NULL,
            grade_points INT NOT NULL
        );
        """
    )

    # ── 4. backlogs ────────────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS backlogs (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            subject_code VARCHAR(20) NOT NULL,
            subject_name VARCHAR(100) NOT NULL,
            semester_failed VARCHAR(20) NOT NULL,
            attempts INT NOT NULL DEFAULT 1,
            next_exam_window VARCHAR(20) NOT NULL,
            status VARCHAR(30) NOT NULL DEFAULT 'PENDING_REAPPEARANCE'
        );
        """
    )

    # ── 5. student_mentors ─────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS student_mentors (
            student_id TEXT PRIMARY KEY REFERENCES students(id) ON DELETE CASCADE,
            mentor_name VARCHAR(100) NOT NULL,
            mentor_email VARCHAR(100) NOT NULL,
            mentor_phone VARCHAR(20) NOT NULL,
            office_hours VARCHAR(100) NOT NULL,
            department VARCHAR(50) NOT NULL,
            designation VARCHAR(100) NOT NULL DEFAULT 'Assistant Professor'
        );
        """
    )

    # ── 6. student_fee_dues ────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS student_fee_dues (
            student_id TEXT PRIMARY KEY REFERENCES students(id) ON DELETE CASCADE,
            tuition_fee REAL NOT NULL,
            exam_fee REAL NOT NULL,
            other_fee REAL NOT NULL,
            paid_amount REAL NOT NULL DEFAULT 0.0
        );
        """
    )

    # ── 7. fee_ledger ──────────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fee_ledger (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            receipt_no VARCHAR(50) NOT NULL,
            payment_date VARCHAR(20) NOT NULL,
            amount REAL NOT NULL,
            payment_mode VARCHAR(30) NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'SUCCESS'
        );
        """
    )

    # ── 8. circulars ───────────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS circulars (
            id SERIAL PRIMARY KEY,
            title VARCHAR(200) NOT NULL,
            description TEXT NOT NULL,
            publish_date VARCHAR(20) NOT NULL,
            category VARCHAR(50) NOT NULL DEFAULT 'General'
        );
        """
    )

    # ── 9. notification_log ────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS notification_log (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            notification_type VARCHAR(20) NOT NULL,
            trigger_event VARCHAR(50) NOT NULL,
            message_content TEXT NOT NULL,
            sent_at TIMESTAMPTZ DEFAULT NOW(),
            delivery_status VARCHAR(20) DEFAULT 'delivered'
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS notification_log;")
    op.execute("DROP TABLE IF EXISTS circulars;")
    op.execute("DROP TABLE IF EXISTS fee_ledger;")
    op.execute("DROP TABLE IF EXISTS student_fee_dues;")
    op.execute("DROP TABLE IF EXISTS student_mentors;")
    op.execute("DROP TABLE IF EXISTS backlogs;")
    op.execute("DROP TABLE IF EXISTS semester_result_subjects;")
    op.execute("DROP TABLE IF EXISTS semester_results;")
    op.execute("DROP TABLE IF EXISTS internal_marks;")
