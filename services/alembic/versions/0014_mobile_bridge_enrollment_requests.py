"""Add mobile bridge enrollment requests

Revision ID: 0014_mobile_bridge_enrollment_requests
Revises: 0013_add_password_hash_to_students
Create Date: 2026-07-07
"""
from collections.abc import Sequence
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0014_mobile_bridge_enrollment_requests"
down_revision: str | None = "0013_add_password_hash_to_students"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Create enrollment_requests table
    op.create_table(
        "enrollment_requests",
        sa.Column("id", sa.String(), primary_key=True, index=True),
        sa.Column("roll_number", sa.String(), index=True, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("branch", sa.String(), nullable=False),
        sa.Column("year", sa.String(), nullable=False),
        sa.Column("section", sa.String(), nullable=False),
        sa.Column("mobile_number", sa.String(), nullable=True),
        sa.Column("date_of_birth", sa.String(), nullable=True),
        sa.Column("status", sa.String(), server_default="pending", nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_comments", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # Create enrollment_notifications table
    op.create_table(
        "enrollment_notifications",
        sa.Column("id", sa.String(), primary_key=True, index=True),
        sa.Column("request_id", sa.String(), sa.ForeignKey("enrollment_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message", sa.String(), nullable=False),
        sa.Column("is_read", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("enrollment_notifications")
    op.drop_table("enrollment_requests")
