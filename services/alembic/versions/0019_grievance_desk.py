"""Add grievances table for Grievance Desk admin console.

Revision ID: 0019_grievance_desk
Revises: 0018_student_portal_tables
Create Date: 2026-08-21
"""

from collections.abc import Sequence
from alembic import op

revision: str = "0019_grievance_desk"
down_revision: str | None = "0018_student_portal_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS grievances (
            id SERIAL PRIMARY KEY,
            ticket_no VARCHAR(30) NOT NULL UNIQUE,
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            category VARCHAR(50) NOT NULL DEFAULT 'General',
            subject_code VARCHAR(20),
            description TEXT NOT NULL,
            status VARCHAR(30) NOT NULL DEFAULT 'OPEN',
            priority VARCHAR(20) NOT NULL DEFAULT 'MEDIUM',
            assigned_to UUID REFERENCES users(id),
            resolution TEXT,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            resolved_at TIMESTAMPTZ
        );
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_grievances_student_id ON grievances(student_id);
        CREATE INDEX IF NOT EXISTS idx_grievances_status ON grievances(status);
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_grievances_status;")
    op.execute("DROP INDEX IF EXISTS idx_grievances_student_id;")
    op.execute("DROP TABLE IF EXISTS grievances;")
