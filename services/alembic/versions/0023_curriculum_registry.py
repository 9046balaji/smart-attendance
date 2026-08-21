"""Add tables for Curriculum Registry Console.

Revision ID: 0023_curriculum_registry
Revises: 0022_campus_config
Create Date: 2026-08-21
"""

from collections.abc import Sequence
from alembic import op

revision: str = "0023_curriculum_registry"
down_revision: str | None = "0022_campus_config"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS curriculum_versions (
            id SERIAL PRIMARY KEY,
            code VARCHAR(50) NOT NULL UNIQUE,
            regulation VARCHAR(50) NOT NULL DEFAULT 'R22',
            title VARCHAR(150) NOT NULL,
            effective_year INT NOT NULL DEFAULT 2022,
            total_credits INT NOT NULL DEFAULT 160,
            status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS curriculum_subjects (
            id SERIAL PRIMARY KEY,
            version_id INT NOT NULL REFERENCES curriculum_versions(id) ON DELETE CASCADE,
            subject_code VARCHAR(20) NOT NULL,
            subject_name VARCHAR(150) NOT NULL,
            semester VARCHAR(10) NOT NULL DEFAULT 'S1',
            category VARCHAR(50) NOT NULL DEFAULT 'PC',
            credits INT NOT NULL DEFAULT 4
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS curriculum_subjects;")
    op.execute("DROP TABLE IF EXISTS curriculum_versions;")
