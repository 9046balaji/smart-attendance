"""Ensure unique guardian per student+relationship and enable guardian upsert.

Revision ID: 0007_guardians_unique_student_relationship
Revises: 0006_add_students_is_from_edge_event_flag
Create Date: 2026-03-22
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0007_guardians_unique_student_relationship"
down_revision: Union[str, None] = "0006_add_students_is_from_edge_event_flag"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Remove duplicates first so the unique constraint can be created safely.
    op.execute(
        """
        WITH ranked AS (
            SELECT
                id,
                ROW_NUMBER() OVER (
                    PARTITION BY student_id, relationship
                    ORDER BY id DESC
                ) AS rn
            FROM guardians
        )
        DELETE FROM guardians g
        USING ranked r
        WHERE g.id = r.id
          AND r.rn > 1;
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conname = 'uq_guardian_student_relationship'
            ) THEN
                ALTER TABLE guardians
                ADD CONSTRAINT uq_guardian_student_relationship
                UNIQUE (student_id, relationship);
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE guardians
        DROP CONSTRAINT IF EXISTS uq_guardian_student_relationship;
        """
    )
