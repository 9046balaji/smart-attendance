"""Add tables for Campus Configuration Console.

Revision ID: 0022_campus_config
Revises: 0021_timetable_authoring
Create Date: 2026-08-21
"""

from collections.abc import Sequence
from alembic import op

revision: str = "0022_campus_config"
down_revision: str | None = "0021_timetable_authoring"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS campuses (
            id SERIAL PRIMARY KEY,
            code VARCHAR(50) NOT NULL UNIQUE,
            name VARCHAR(150) NOT NULL,
            address TEXT,
            status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS campus_configs (
            id SERIAL PRIMARY KEY,
            campus_id INT NOT NULL REFERENCES campuses(id) ON DELETE CASCADE,
            key VARCHAR(100) NOT NULL,
            value TEXT NOT NULL,
            CONSTRAINT uq_campus_config_key UNIQUE (campus_id, key)
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS campus_configs;")
    op.execute("DROP TABLE IF EXISTS campuses;")
