"""Add agent_jobs.timeout_at + audit_log.created_at index + agent index.

Revision ID: 0015_agent_jobs_timeout_and_audit_index
Revises: 0014_mobile_bridge_enrollment_requests
Create Date: 2026-07-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_agent_jobs_timeout_and_audit_index"
down_revision: str | None = "0014_mobile_bridge_enrollment_requests"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ── agent_jobs: add timeout_at for job reaper enforcement ─────────────────
    op.execute(
        """
        ALTER TABLE agent_jobs
            ADD COLUMN IF NOT EXISTS timeout_at TIMESTAMPTZ;
        """
    )

    # Backfill: mark any currently RUNNING jobs as having a 30-min timeout
    op.execute(
        """
        UPDATE agent_jobs
        SET timeout_at = COALESCE(started_at, created_at) + INTERVAL '30 minutes'
        WHERE timeout_at IS NULL AND status IN ('QUEUED', 'RUNNING');
        """
    )

    # Index for efficient reaper query (WHERE status='RUNNING' AND timeout_at < NOW())
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_agent_jobs_timeout
            ON agent_jobs(timeout_at)
            WHERE timeout_at IS NOT NULL;
        """
    )

    # Index on agent column for filtering by agent type
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_agent_jobs_agent
            ON agent_jobs(agent);
        """
    )

    # ── agent_audit_log: add created_at column (alias to timestamp) ───────────
    # The table uses 'timestamp' but jobs.py queries against 'created_at' pattern.
    # Add a proper created_at column that mirrors timestamp for query compatibility.
    op.execute(
        """
        ALTER TABLE agent_audit_log
            ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
        """
    )

    # Backfill existing rows
    op.execute(
        """
        UPDATE agent_audit_log
        SET created_at = timestamp
        WHERE created_at > NOW() - INTERVAL '1 second';
        """
    )

    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_audit_log_created_at
            ON agent_audit_log(created_at DESC);
        """
    )

    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_audit_log_agent
            ON agent_audit_log(agent);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS ix_audit_log_agent;
        DROP INDEX IF EXISTS ix_audit_log_created_at;
        ALTER TABLE agent_audit_log DROP COLUMN IF EXISTS created_at;
        DROP INDEX IF EXISTS ix_agent_jobs_agent;
        DROP INDEX IF EXISTS ix_agent_jobs_timeout;
        ALTER TABLE agent_jobs DROP COLUMN IF EXISTS timeout_at;
        """
    )
