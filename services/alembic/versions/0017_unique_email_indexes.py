"""Add case-insensitive partial unique indexes on students.email and users.email to prevent ambiguous authentication.

Revision ID: 0017_unique_email_indexes
Revises: 0016_langgraph_checkpointing_and_agent_tables
Create Date: 2026-08-21
"""

from collections.abc import Sequence
from alembic import op

revision: str = "0017_unique_email_indexes"
down_revision: str | None = "0016_langgraph_checkpointing_and_agent_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ── 1. Unique index on students.email ─────────────────────────────────────
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_students_email_lower 
        ON students (LOWER(email)) 
        WHERE email IS NOT NULL AND email != '';
        """
    )

    # ── 2. Unique index on users.email ────────────────────────────────────────
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email_lower 
        ON users (LOWER(email)) 
        WHERE email IS NOT NULL AND email != '';
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_students_email_lower;")
    op.execute("DROP INDEX IF EXISTS uq_users_email_lower;")
