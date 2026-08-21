"""drop duplicate unique indexes

Revision ID: 0028_drop_duplicate_unique_indexes
Revises: 0027_hostel_outing_sync
Create Date: 2026-08-21 21:18:00.000000

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '0028_drop_duplicate_unique_indexes'
down_revision = '0027_hostel_outing_sync'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Drop duplicate index on attendance_events
    op.execute("DROP INDEX IF EXISTS uq_attendance_events_event_hash;")

    # 2. Drop duplicate index on attendance_records
    op.execute("DROP INDEX IF EXISTS uq_attendance_records_session_student;")

    # 3. Drop duplicate index on guardians
    op.execute("DROP INDEX IF EXISTS uq_guardian_student_relationship;")


def downgrade() -> None:
    # Re-create index on attendance_events if dropped
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_events_event_hash ON attendance_events (event_hash);"
    )

    # Re-create index on attendance_records if dropped
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_records_session_student ON attendance_records (session_id, student_id);"
    )

    # Re-create index on guardians if dropped
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_guardian_student_relationship ON guardians (student_id, relationship);"
    )
