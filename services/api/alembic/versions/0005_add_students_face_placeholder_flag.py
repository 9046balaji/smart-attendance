"""Add students.is_face_placeholder flag to mark placeholder encodings.

Revision ID: 0005_add_students_face_placeholder_flag
Revises: 0004_merge_attendance_tables
Create Date: 2026-03-22
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0005_add_students_face_placeholder_flag"
down_revision: Union[str, None] = "0004_merge_attendance_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE students
        ADD COLUMN IF NOT EXISTS is_face_placeholder BOOLEAN NOT NULL DEFAULT FALSE;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE students
        DROP COLUMN IF EXISTS is_face_placeholder;
        """
    )
