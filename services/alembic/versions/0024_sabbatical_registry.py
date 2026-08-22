"""Add tables for Sabbatical & Credit Ledger Console.

Revision ID: 0024_sabbatical_registry
Revises: 0023_curriculum_registry
Create Date: 2026-08-21
"""

from collections.abc import Sequence
from alembic import op

revision: str = "0024_sabbatical_registry"
down_revision: str | None = "0023_curriculum_registry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS sabbatical_requests (
            id SERIAL PRIMARY KEY,
            faculty_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            leave_type VARCHAR(50) NOT NULL DEFAULT 'Research Sabbatical',
            start_date DATE NOT NULL,
            end_date DATE NOT NULL,
            institution_host VARCHAR(150),
            research_title TEXT,
            status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
            approved_by UUID REFERENCES users(id),
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS faculty_credit_ledger (
            id SERIAL PRIMARY KEY,
            faculty_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            credit_type VARCHAR(50) NOT NULL DEFAULT 'RESEARCH_PUBLICATION',
            credits_earned FLOAT NOT NULL DEFAULT 0.0,
            description TEXT,
            earned_date DATE DEFAULT CURRENT_DATE
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS faculty_credit_ledger;")
    op.execute("DROP TABLE IF EXISTS sabbatical_requests;")
