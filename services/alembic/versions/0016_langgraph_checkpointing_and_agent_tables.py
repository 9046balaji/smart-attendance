"""Add langgraph checkpointing support, agent_audit_log, od_documents, condonation_outcomes, proxy flags, and indexes.

Revision ID: 0016_langgraph_checkpointing_and_agent_tables
Revises: 0015_agent_jobs_timeout_and_audit_index
Create Date: 2026-07-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016_langgraph_checkpointing_and_agent_tables"
down_revision: str | None = "0015_agent_jobs_timeout_and_audit_index"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ── 1. LangGraph Checkpointer Tables (AsyncPostgresSaver) ────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS checkpoints (
            thread_id TEXT NOT NULL,
            checkpoint_ns TEXT NOT NULL DEFAULT '',
            checkpoint_id TEXT NOT NULL,
            parent_checkpoint_id TEXT,
            type TEXT,
            checkpoint BYTEA NOT NULL,
            metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS checkpoint_writes (
            thread_id TEXT NOT NULL,
            checkpoint_ns TEXT NOT NULL DEFAULT '',
            checkpoint_id TEXT NOT NULL,
            task_id TEXT NOT NULL,
            idx INT NOT NULL,
            channel TEXT NOT NULL,
            type TEXT,
            value BYTEA NOT NULL,
            PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
        );
        """
    )

    # ── 2. Agent Execution Audit Log Table ─────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_audit_log (
            id BIGSERIAL PRIMARY KEY,
            user_id INT,
            role VARCHAR(50) NOT NULL DEFAULT 'system',
            agent VARCHAR(100) NOT NULL,
            tool_called VARCHAR(100),
            prompt_summary VARCHAR(500),
            args_summary VARCHAR(2048),
            duration_ms INT,
            result_status VARCHAR(50) NOT NULL DEFAULT 'SUCCESS',
            result_summary VARCHAR(500),
            job_id VARCHAR(100),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_agent_audit_log_created_at ON agent_audit_log(created_at);
        """
    )

    # ── 3. OD Requests Enhancements & OD Documents Table ───────────────────────
    op.execute(
        """
        ALTER TABLE od_requests
            ADD COLUMN IF NOT EXISTS supporting_document_url TEXT,
            ADD COLUMN IF NOT EXISTS document_scan_result JSONB,
            ADD COLUMN IF NOT EXISTS auto_verified BOOLEAN DEFAULT FALSE;
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS od_documents (
            id SERIAL PRIMARY KEY,
            od_request_id INT REFERENCES od_requests(id) ON DELETE CASCADE,
            document_url TEXT NOT NULL,
            extracted_text TEXT,
            has_official_seal BOOLEAN DEFAULT FALSE,
            has_signature BOOLEAN DEFAULT FALSE,
            scan_confidence FLOAT DEFAULT 0.0,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        """
    )

    # ── 4. Proxy Anomaly Detection Flags ───────────────────────────────────────
    op.execute(
        """
        ALTER TABLE attendance_events
            ADD COLUMN IF NOT EXISTS proxy_flag BOOLEAN DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS proxy_anomaly_score FLOAT;
        """
    )

    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_att_events_proxy_lookup
            ON attendance_events(student_id, created_at DESC);
        """
    )

    # ── 5. Condonation Outcomes Tracking Table ─────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS condonation_outcomes (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL,
            semester INT,
            category TEXT,
            attendance_pct_at_request DECIMAL(5,2),
            shortfall_sessions INT,
            decision TEXT,
            decided_by TEXT,
            decided_at TIMESTAMP WITH TIME ZONE,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        """
    )

    # ── 6. Voice Speaker Embeddings Table ──────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS voice_embeddings (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL REFERENCES students(id),
            embedding BYTEA NOT NULL,
            enrolled_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            audio_duration_sec FLOAT,
            snr_db FLOAT,
            UNIQUE(student_id)
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS voice_embeddings;")
    op.execute("DROP TABLE IF EXISTS condonation_outcomes;")
    op.execute("DROP TABLE IF EXISTS od_documents;")
    op.execute(
        """
        DROP INDEX IF EXISTS idx_att_events_proxy_lookup;
        ALTER TABLE attendance_events DROP COLUMN IF EXISTS proxy_anomaly_score;
        ALTER TABLE attendance_events DROP COLUMN IF EXISTS proxy_flag;
        """
    )
    op.execute(
        """
        ALTER TABLE od_requests DROP COLUMN IF EXISTS auto_verified;
        ALTER TABLE od_requests DROP COLUMN IF EXISTS document_scan_result;
        ALTER TABLE od_requests DROP COLUMN IF EXISTS supporting_document_url;
        """
    )
    op.execute("DROP TABLE IF EXISTS agent_audit_log;")
    op.execute("DROP TABLE IF EXISTS checkpoint_writes;")
    op.execute("DROP TABLE IF EXISTS checkpoints;")
