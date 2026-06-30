"""Add model_registry table for model version tracking.

Revision ID: 0012_add_model_registry
Revises: 0011_add_agent_jobs_and_audit_log
Create Date: 2026-06-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0012_add_model_registry"
down_revision: str | None = "0011_add_agent_jobs_and_audit_log"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS model_registry (
            id               SERIAL PRIMARY KEY,
            model_name       TEXT NOT NULL,
            version          TEXT NOT NULL,
            model_type       TEXT,
            checksum_sha256  TEXT,
            embedding_dim    INT,
            deployed_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            is_active        BOOLEAN NOT NULL DEFAULT TRUE,
            notes            TEXT,
            UNIQUE (model_name, version)
        );

        CREATE INDEX IF NOT EXISTS ix_model_registry_active
            ON model_registry(is_active)
            WHERE is_active = TRUE;

        -- Seed with models currently in use
        INSERT INTO model_registry (model_name, version, model_type, embedding_dim, notes)
        VALUES
            ('scrfd_2.5g.onnx',      '2.5g',   'face_detector',  NULL, 'SCRFD face detection — edge node'),
            ('adaface_ir18.onnx',    'ir18',   'face_recognizer', 512, 'AdaFace IR-18 — primary embedding model'),
            ('mobilefacenet_v2.onnx','v2',     'face_recognizer', 512, 'MobileFaceNet v2 — edge node recognizer'),
            ('cvlface.onnx',         '1.0',    'face_recognizer', 512, 'CVLFace — ensemble quality model'),
            ('codeformer.pth',       '1.0',    'restoration',     NULL, 'CodeFormer face restoration — GPU host only'),
            ('instantid.onnx',       '1.0',    'augmentation',    NULL, 'InstantID augmentation — GPU host only')
        ON CONFLICT (model_name, version) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS model_registry;")
