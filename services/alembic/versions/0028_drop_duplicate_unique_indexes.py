"""drop duplicate unique indexes

Revision ID: 0028_drop_duplicate_unique_indexes
Revises: 0027_hostel_sync
Create Date: 2026-08-21 21:18:00.000000

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '0028_drop_duplicate_unique_indexes'
down_revision = '0027_hostel_sync'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Drop duplicate index on attendance_events if independent index (not constraint)
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_indexes 
                WHERE indexname = 'uq_attendance_events_event_hash' 
                  AND indexname NOT IN (SELECT conname FROM pg_constraint)
            ) THEN
                EXECUTE 'DROP INDEX uq_attendance_events_event_hash';
            END IF;
        END $$;
    """)

    # 2. Drop duplicate index on attendance_records if independent index (not constraint)
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_indexes 
                WHERE indexname = 'uq_attendance_records_session_student' 
                  AND indexname NOT IN (SELECT conname FROM pg_constraint)
            ) THEN
                EXECUTE 'DROP INDEX uq_attendance_records_session_student';
            END IF;
        END $$;
    """)

    # 3. Drop duplicate index on guardians if independent index (not constraint)
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_indexes 
                WHERE indexname = 'uq_guardian_student_relationship' 
                  AND indexname NOT IN (SELECT conname FROM pg_constraint)
            ) THEN
                EXECUTE 'DROP INDEX uq_guardian_student_relationship';
            END IF;
        END $$;
    """)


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
