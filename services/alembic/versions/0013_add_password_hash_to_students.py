"""Add password_hash to students

Revision ID: 0013_add_password_hash_to_students
Revises: 0012_add_model_registry
Create Date: 2026-07-05
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0013_add_password_hash_to_students"
down_revision: str | None = "0012_add_model_registry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("students", sa.Column("password_hash", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("students", "password_hash")
