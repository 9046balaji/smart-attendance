"""Add tables for Library Gating Console.

Revision ID: 0025_library_gating
Revises: 0024_sabbatical_registry
Create Date: 2026-08-21
"""

from collections.abc import Sequence
from alembic import op

revision: str = "0025_library_gating"
down_revision: str | None = "0024_sabbatical_registry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS library_access_rules (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE UNIQUE,
            access_status VARCHAR(20) NOT NULL DEFAULT 'ALLOWED',
            allowed_hours TEXT DEFAULT '08:00 - 22:00',
            max_books_allowed INT DEFAULT 4,
            updated_at TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS library_turnstile_logs (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            event_type VARCHAR(20) NOT NULL DEFAULT 'ENTRY',
            turnstile_gate VARCHAR(50) DEFAULT 'Gate-1',
            timestamp TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS library_turnstile_logs;")
    op.execute("DROP TABLE IF EXISTS library_access_rules;")
