"""Add students.is_from_edge_event flag for edge-discovered student rows.

Revision ID: 0006_add_students_is_from_edge_event_flag
Revises: 0005_add_students_face_placeholder_flag
Create Date: 2026-03-22
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0006_add_students_is_from_edge_event_flag"
down_revision: Union[str, None] = "0005_add_students_face_placeholder_flag"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE students
        ADD COLUMN IF NOT EXISTS is_from_edge_event BOOLEAN NOT NULL DEFAULT FALSE;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE students
        DROP COLUMN IF EXISTS is_from_edge_event;
        """
    )
