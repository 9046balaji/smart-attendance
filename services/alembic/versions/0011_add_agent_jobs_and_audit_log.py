"""Add agent_jobs and agent_audit_log tables.

Revision ID: 0011_add_agent_jobs_and_audit_log
Revises: 0010_add_sessions_timetable_slot_id
Create Date: 2026-06-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011_add_agent_jobs_and_audit_log"
down_revision: str | None = "0010_add_sessions_timetable_slot_id"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_jobs (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            agent           TEXT NOT NULL,
            status          TEXT NOT NULL DEFAULT 'QUEUED',
            prompt          TEXT,
            section         TEXT,
            idempotency_key TEXT UNIQUE,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            started_at      TIMESTAMPTZ,
            completed_at    TIMESTAMPTZ,
            result_summary  TEXT,
            error_detail    TEXT,
            created_by      UUID REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE INDEX IF NOT EXISTS ix_agent_jobs_status
            ON agent_jobs(status);

        CREATE INDEX IF NOT EXISTS ix_agent_jobs_created_by
            ON agent_jobs(created_by);

        CREATE INDEX IF NOT EXISTS ix_agent_jobs_idempotency_key
            ON agent_jobs(idempotency_key)
            WHERE idempotency_key IS NOT NULL;

        CREATE TABLE IF NOT EXISTS agent_audit_log (
            id              BIGSERIAL PRIMARY KEY,
            timestamp       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            user_id         UUID REFERENCES users(id) ON DELETE SET NULL,
            role            TEXT NOT NULL,
            agent           TEXT NOT NULL,
            tool_called     TEXT,
            prompt_summary  TEXT,
            args_summary    TEXT,
            duration_ms     INT,
            result_status   TEXT NOT NULL DEFAULT 'SUCCESS',
            result_summary  TEXT,
            job_id          UUID REFERENCES agent_jobs(id) ON DELETE SET NULL
        );

        CREATE INDEX IF NOT EXISTS ix_audit_log_timestamp
            ON agent_audit_log(created_at DESC);

        CREATE INDEX IF NOT EXISTS ix_audit_log_user
            ON agent_audit_log(user_id);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS agent_audit_log;
        DROP TABLE IF EXISTS agent_jobs;
        """
    )
