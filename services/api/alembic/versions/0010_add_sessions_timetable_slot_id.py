"""Add missing sessions.timetable_slot_id and related unique index.

Revision ID: 0010_add_sessions_timetable_slot_id
Revises: 0009_attendance_events_event_hash_dedupe
Create Date: 2026-03-27
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0010_add_sessions_timetable_slot_id"
down_revision: Union[str, None] = "0009_attendance_events_event_hash_dedupe"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'sessions'
                  AND column_name = 'timetable_slot_id'
            ) THEN
                ALTER TABLE sessions
                ADD COLUMN timetable_slot_id INT REFERENCES timetable_slots(id);
            END IF;

            IF EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'sessions'
                  AND column_name = 'timetable_slot_id'
            )
            AND EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'sessions'
                  AND column_name = 'session_date'
            )
            AND NOT EXISTS (
                SELECT 1
                FROM pg_indexes
                WHERE schemaname = 'public'
                  AND indexname = 'uq_session_slot_date'
            ) THEN
                CREATE UNIQUE INDEX uq_session_slot_date
                    ON sessions (timetable_slot_id, session_date)
                    WHERE timetable_slot_id IS NOT NULL AND session_date IS NOT NULL;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_session_slot_date;")
    op.execute("ALTER TABLE sessions DROP COLUMN IF EXISTS timetable_slot_id;")
