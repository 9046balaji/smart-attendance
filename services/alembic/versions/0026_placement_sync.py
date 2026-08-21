"""Add tables for Placement Roster Sync Console.

Revision ID: 0026_placement_sync
Revises: 0025_library_gating
Create Date: 2026-08-21
"""

from collections.abc import Sequence
from alembic import op

revision: str = "0026_placement_sync"
down_revision: str | None = "0025_library_gating"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS placement_drives (
            id SERIAL PRIMARY KEY,
            company_name VARCHAR(150) NOT NULL,
            drive_date DATE NOT NULL,
            min_cgpa FLOAT NOT NULL DEFAULT 6.5,
            min_attendance FLOAT NOT NULL DEFAULT 75.0,
            job_role VARCHAR(100) NOT NULL DEFAULT 'Software Engineer',
            package_lpa FLOAT NOT NULL DEFAULT 7.5,
            status VARCHAR(20) NOT NULL DEFAULT 'UPCOMING',
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS placement_rosters (
            id SERIAL PRIMARY KEY,
            drive_id INT NOT NULL REFERENCES placement_drives(id) ON DELETE CASCADE,
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            eligibility_status VARCHAR(30) NOT NULL DEFAULT 'ELIGIBLE',
            od_generated BOOLEAN NOT NULL DEFAULT FALSE,
            CONSTRAINT uq_drive_student UNIQUE (drive_id, student_id)
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS placement_rosters;")
    op.execute("DROP TABLE IF EXISTS placement_drives;")
