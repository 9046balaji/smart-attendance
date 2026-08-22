"""Add tables for Hostel Outing Sync Console.

Revision ID: 0027_hostel_sync
Revises: 0026_placement_sync
Create Date: 2026-08-21
"""

from collections.abc import Sequence
from alembic import op

revision: str = "0027_hostel_sync"
down_revision: str | None = "0026_placement_sync"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS hostel_outing_passes (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            pass_type VARCHAR(30) NOT NULL DEFAULT 'DAY_OUTING',
            out_time TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            expected_in_time TIMESTAMPTZ NOT NULL DEFAULT NOW() + INTERVAL '4 hours',
            destination VARCHAR(150) DEFAULT 'Guntur City',
            status VARCHAR(20) NOT NULL DEFAULT 'APPROVED',
            approved_by UUID REFERENCES users(id),
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS hostel_gate_logs (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            gate_event VARCHAR(20) NOT NULL DEFAULT 'OUT',
            gate_number VARCHAR(50) DEFAULT 'Main Gate',
            timestamp TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS hostel_gate_logs;")
    op.execute("DROP TABLE IF EXISTS hostel_outing_passes;")
