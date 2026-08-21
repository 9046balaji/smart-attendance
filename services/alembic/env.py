"""Alembic env.py - migration runner using SQLAlchemy + psycopg2."""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

try:
    from app.models.db_metadata import metadata as target_metadata
except Exception:
    target_metadata = None


def _get_sync_url() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if url.startswith("postgresql+asyncpg://"):
        url = url.replace("postgresql+asyncpg://", "postgresql://", 1)
    if url.endswith("?sslmode=disable"):
        url = url[: -len("?sslmode=disable")]
    if url:
        return url

    fallback = config.get_main_option("sqlalchemy.url") or ""
    if fallback.startswith("postgresql+asyncpg://"):
        fallback = fallback.replace("postgresql+asyncpg://", "postgresql://", 1)
    if fallback.endswith("?sslmode=disable"):
        fallback = fallback[: -len("?sslmode=disable")]
    return fallback


def run_migrations_offline() -> None:
    url = _get_sync_url()
    context.configure(url=url, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = _get_sync_url()
    engine = create_engine(url)

    with engine.connect() as connection:
        raw_conn = connection.connection

        # Alembic defaults version_num to VARCHAR(32); use a wider column for safety.
        cur = raw_conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS alembic_version (
                version_num VARCHAR(128) NOT NULL,
                CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
            )
            """
        )
        raw_conn.commit()
        cur.close()

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            version_table="alembic_version",
        )

        migration_ctx = context.get_context()

        def _raw_exec(sql, execution_options=None):
            if hasattr(sql, "text"):
                stmt_text = sql.text
            elif hasattr(sql, "string"):
                stmt_text = sql.string
            else:
                stmt_text = str(sql)

            cur = raw_conn.cursor()
            try:
                cur.execute(stmt_text)
            finally:
                cur.close()

        migration_ctx.impl._exec = _raw_exec

        with context.begin_transaction():
            context.run_migrations()

        raw_conn.commit()

    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
