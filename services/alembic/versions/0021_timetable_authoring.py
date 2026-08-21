"""Add tables for Timetable Slot Authoring & Bulk Publish.

Revision ID: 0021_timetable_authoring
Revises: 0020_exam_console
Create Date: 2026-08-21
"""

from collections.abc import Sequence
from alembic import op

revision: str = "0021_timetable_authoring"
down_revision: str | None = "0020_exam_console"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS timetable_draft_slots (
            id SERIAL PRIMARY KEY,
            draft_name VARCHAR(100) NOT NULL DEFAULT 'Draft 1',
            day_of_week VARCHAR(20) NOT NULL,
            start_time TIME NOT NULL,
            end_time TIME NOT NULL,
            subject_code VARCHAR(20) NOT NULL,
            faculty_id TEXT REFERENCES users(id) ON DELETE SET NULL,
            room_no VARCHAR(50),
            section VARCHAR(50) NOT NULL DEFAULT 'AIML-3-A',
            year VARCHAR(10) NOT NULL DEFAULT '2',
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_timetable_draft_slots_day ON timetable_draft_slots(day_of_week);
        CREATE INDEX IF NOT EXISTS idx_timetable_draft_slots_section ON timetable_draft_slots(section);
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_timetable_draft_slots_section;")
    op.execute("DROP INDEX IF EXISTS idx_timetable_draft_slots_day;")
    op.execute("DROP TABLE IF EXISTS timetable_draft_slots;")
