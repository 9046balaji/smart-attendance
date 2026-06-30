"""Add missing performance indexes for SmartClass workloads.

Revision ID: 0008_missing_indexes
Revises: 0007_guardians_unique_student_relationship
Create Date: 2026-03-22
"""

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0008_missing_indexes"
down_revision: str | None = "0007_guardians_unique_student_relationship"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _table_exists(table_name: str) -> bool:
    bind = op.get_bind()
    row = bind.execute(
        text("SELECT to_regclass('public.' || :tbl)"),
        {"tbl": table_name},
    ).first()
    return bool(row and row[0])


def upgrade() -> None:
    # CREATE INDEX CONCURRENTLY cannot run inside a transaction.
    with op.get_context().autocommit_block():
        # Students — used by every section attendance query
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_students_dept_year_section_active
                ON students (department_id, year, section, is_active);
            """
        )

        # attendance_events is partitioned in some deployments; CONCURRENTLY is not supported there.
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_attendance_events_student_created
                ON attendance_events (student_id, created_at DESC);
            """
        )

        # attendance_events — for room/session filtering
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_attendance_events_session
                ON attendance_events (session_id, created_at DESC);
            """
        )

        # sessions — used by session list, scheduler, and attendance calculator
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_sessions_status_date
                ON sessions (status, session_date);
            """
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_sessions_dept_year_section
                ON sessions (department_id, year, section);
            """
        )
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_sessions_started_at
                ON sessions (started_at DESC);
            """
        )

        # timetable_slots — used by session scheduler every 60 seconds
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_timetable_slots_dow_effective
                ON timetable_slots (day_of_week, effective_from)
                WHERE effective_to IS NULL;
            """
        )

        # attendance_records — student-first index for calculator queries
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_attendance_records_student_status
                ON attendance_records (student_id, status);
            """
        )

        # od_requests — UUID[] containment queries (@>)
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_od_requests_session_ids_gin
                ON od_requests USING GIN (session_ids);
            """
        )

        # mooc_enrollments — used by summary and student view
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_mooc_student_status
                ON mooc_enrollments (student_id, completion_status);
            """
        )

        # final_attendance — legacy table; create index only when present.
        if _table_exists("final_attendance"):
            op.execute(
                """
                CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_final_attendance_session_student
                    ON final_attendance (session_id, student_id);
                """
            )


def downgrade() -> None:
    # DROP INDEX CONCURRENTLY cannot run inside a transaction.
    with op.get_context().autocommit_block():
        op.execute(
            "DROP INDEX CONCURRENTLY IF EXISTS idx_students_dept_year_section_active;"
        )
        op.execute(
            "DROP INDEX CONCURRENTLY IF EXISTS idx_attendance_events_student_created;"
        )
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_attendance_events_session;")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_sessions_status_date;")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_sessions_dept_year_section;")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_sessions_started_at;")
        op.execute(
            "DROP INDEX CONCURRENTLY IF EXISTS idx_timetable_slots_dow_effective;"
        )
        op.execute(
            "DROP INDEX CONCURRENTLY IF EXISTS idx_attendance_records_student_status;"
        )
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_od_requests_session_ids_gin;")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_mooc_student_status;")

        if _table_exists("final_attendance"):
            op.execute(
                "DROP INDEX CONCURRENTLY IF EXISTS idx_final_attendance_session_student;"
            )
