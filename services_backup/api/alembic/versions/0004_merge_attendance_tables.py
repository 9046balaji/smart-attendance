"""Merge legacy final_attendance into attendance_records.

Revision ID: 0004_merge_attendance_tables
Revises: 0003_fix_day_of_week
Create Date: 2026-03-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_merge_attendance_tables"
down_revision: str | None = "0003_fix_day_of_week"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        DECLARE c_name text;
        BEGIN
            SELECT con.conname
            INTO c_name
            FROM pg_constraint con
            JOIN pg_class rel ON rel.oid = con.conrelid
            WHERE rel.relname = 'attendance_records'
              AND con.contype = 'c'
              AND pg_get_constraintdef(con.oid) LIKE '%marked_via%'
            LIMIT 1;

            IF c_name IS NOT NULL THEN
                EXECUTE format('ALTER TABLE attendance_records DROP CONSTRAINT %I', c_name);
            END IF;

            ALTER TABLE attendance_records
                ADD CONSTRAINT ck_attendance_records_marked_via
                CHECK (marked_via IN ('face_recognition', 'manual', 'qr_code', 'bulk', 'auto'));
        END $$;
    """
    )

    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_records_session_student
            ON attendance_records (session_id, student_id);
    """
    )

    op.execute(
        """
        DO $$
        DECLARE
            has_source BOOLEAN;
            has_reason BOOLEAN;
            source_expr TEXT;
            reason_expr TEXT;
        BEGIN
            IF to_regclass('public.final_attendance') IS NOT NULL THEN
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'final_attendance' AND column_name = 'source'
                ) INTO has_source;

                SELECT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'final_attendance' AND column_name = 'reason'
                ) INTO has_reason;

                IF has_source THEN
                    source_expr := '(CASE WHEN fa.source = ''teacher_override'' THEN ''manual'' WHEN fa.source IN (''auto'', ''manual'', ''qr_code'', ''bulk'', ''face_recognition'') THEN fa.source ELSE ''manual'' END)::varchar';
                ELSE
                    source_expr := "'manual'::varchar";
                END IF;

                IF has_reason THEN
                    reason_expr := 'fa.reason';
                ELSE
                    reason_expr := 'NULL::varchar';
                END IF;

                EXECUTE format(
                    $f$
                    INSERT INTO attendance_records (
                        session_id,
                        student_id,
                        status,
                        marked_via,
                        marked_at,
                        override_reason,
                        is_overridden
                    )
                    SELECT
                        fa.session_id,
                        fa.student_id,
                        (
                            CASE
                                WHEN fa.status IN ('present', 'override') THEN 'present'
                                WHEN fa.status = 'absent' THEN 'absent'
                                ELSE 'absent'
                            END
                        )::attendance_status_enum,
                        %s,
                        COALESCE(fa.marked_at, NOW()),
                        %s,
                        CASE
                            WHEN %s THEN TRUE
                            WHEN fa.status = 'override' THEN TRUE
                            ELSE FALSE
                        END
                    FROM final_attendance fa
                    ON CONFLICT (session_id, student_id) DO NOTHING
                    $f$,
                    source_expr,
                    reason_expr,
                    CASE WHEN has_source THEN 'fa.source = ''teacher_override''' ELSE 'FALSE' END
                );

                DROP TABLE final_attendance;
            END IF;
        END $$;
    """
    )

    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_ar_student_session
            ON attendance_records (student_id, session_id);
    """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE attendance_records
        DROP CONSTRAINT IF EXISTS ck_attendance_records_marked_via;
    """
    )

    op.execute(
        """
        ALTER TABLE attendance_records
        ADD CONSTRAINT ck_attendance_records_marked_via
        CHECK (marked_via IN ('face_recognition', 'manual', 'qr_code', 'bulk'));
    """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS final_attendance (
            id          BIGSERIAL PRIMARY KEY,
            student_id  VARCHAR(20)  NOT NULL,
            session_id  UUID         NOT NULL REFERENCES sessions(id),
            status      VARCHAR(10)  NOT NULL DEFAULT 'present',
            source      VARCHAR(20)  NOT NULL DEFAULT 'auto',
            marked_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            reason      VARCHAR(200)
        );
    """
    )

    op.execute(
        """
        INSERT INTO final_attendance (student_id, session_id, status, source, marked_at, reason)
        SELECT
            ar.student_id,
            ar.session_id,
            CASE
                WHEN ar.status IN ('present', 'late', 'od_present') THEN 'present'
                ELSE 'absent'
            END AS status,
            CASE
                WHEN ar.is_overridden THEN 'teacher_override'
                ELSE COALESCE(ar.marked_via, 'auto')
            END AS source,
            COALESCE(ar.marked_at, NOW()),
            ar.override_reason
        FROM attendance_records ar
        ON CONFLICT DO NOTHING;
    """
    )

    op.execute(
        """
        DROP INDEX IF EXISTS idx_ar_student_session;
    """
    )
