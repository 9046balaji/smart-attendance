"""Add attendance_events.event_hash with dedupe cleanup and unique index.

Revision ID: 0009_attendance_events_event_hash_dedupe
Revises: 0008_missing_indexes
Create Date: 2026-03-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009_attendance_events_event_hash_dedupe"
down_revision: str | None = "0008_missing_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE attendance_events
        ADD COLUMN IF NOT EXISTS event_hash VARCHAR(64);
        """
    )

    # Backfill deterministic hash for pre-existing rows.
    op.execute(
        """
        UPDATE attendance_events
        SET event_hash = encode(
            digest(
                concat_ws(
                    '|',
                    COALESCE(device_id, ''),
                    COALESCE(room_id, ''),
                    COALESCE(student_id, ''),
                    COALESCE(session_id, ''),
                    COALESCE(camera_id, ''),
                    to_char(EXTRACT(EPOCH FROM created_at), 'FM999999999999990.000000')
                ),
                'sha256'
            ),
            'hex'
        )
        WHERE event_hash IS NULL;
        """
    )

    # Merge duplicates by keeping highest-confidence / latest row per event_hash.
    op.execute(
        """
        WITH ranked AS (
            SELECT
                id,
                ROW_NUMBER() OVER (
                    PARTITION BY event_hash
                    ORDER BY COALESCE(confidence, -1) DESC, created_at DESC, id DESC
                ) AS rn
            FROM attendance_events
            WHERE event_hash IS NOT NULL
        )
        DELETE FROM attendance_events ae
        USING ranked r
        WHERE ae.id = r.id
          AND r.rn > 1;
        """
    )

    op.execute(
        """
        ALTER TABLE attendance_events
        ALTER COLUMN event_hash SET NOT NULL;
        """
    )

    # Partitioned attendance_events cannot enforce uniqueness on event_hash alone.
    with op.get_context().autocommit_block():
        op.execute(
            """
            DO $$
            DECLARE is_partitioned BOOLEAN;
            BEGIN
                SELECT (c.relkind = 'p')
                INTO is_partitioned
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relname = 'attendance_events';

                IF is_partitioned THEN
                    CREATE INDEX IF NOT EXISTS idx_attendance_events_event_hash
                        ON attendance_events (event_hash);
                ELSE
                    CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_events_event_hash
                        ON attendance_events (event_hash);
                END IF;
            END $$;
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS uq_attendance_events_event_hash;")
        op.execute(
            "DROP INDEX CONCURRENTLY IF EXISTS idx_attendance_events_event_hash;"
        )

    op.execute(
        """
        ALTER TABLE attendance_events
        DROP COLUMN IF EXISTS event_hash;
        """
    )
