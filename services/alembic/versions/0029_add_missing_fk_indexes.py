"""add missing fk indexes

Revision ID: 0029_add_missing_fk_indexes
Revises: 0028_drop_duplicate_unique_indexes
Create Date: 2026-08-21 21:20:00.000000

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '0029_add_missing_fk_indexes'
down_revision = '0028_drop_duplicate_unique_indexes'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. timetable_slots unindexed FKs
    op.execute("CREATE INDEX IF NOT EXISTS idx_timetable_slots_campus_id ON timetable_slots (campus_id);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_timetable_slots_dept_id ON timetable_slots (department_id);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_timetable_slots_faculty_id ON timetable_slots (faculty_id);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_timetable_slots_room_id ON timetable_slots (room_id);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_timetable_slots_room_id_fk ON timetable_slots (room_id_fk);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_timetable_slots_subject_id ON timetable_slots (subject_id);")

    # 2. sessions unindexed FKs
    op.execute("CREATE INDEX IF NOT EXISTS idx_sessions_campus_id ON sessions (campus_id);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_sessions_room_id_fk ON sessions (room_id_fk);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_sessions_substitute_faculty_id ON sessions (substitute_faculty_id);")

    # 3. od_requests unindexed FKs
    op.execute("CREATE INDEX IF NOT EXISTS idx_od_requests_faculty_approved ON od_requests (faculty_approved_by);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_od_requests_hod_approved ON od_requests (hod_approved_by);")

    # 4. condonation_requests unindexed FKs
    op.execute("CREATE INDEX IF NOT EXISTS idx_condonation_hod_id ON condonation_requests (hod_id);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_condonation_subject_id ON condonation_requests (subject_id);")

    # 5. od_documents CASCADE FK
    op.execute("CREATE INDEX IF NOT EXISTS idx_od_documents_od_request_id ON od_documents (od_request_id);")

    # 6. enrollment_notifications CASCADE FK
    op.execute("CREATE INDEX IF NOT EXISTS idx_enrollment_notif_request_id ON enrollment_notifications (request_id);")

    # 7. attendance_records unindexed FK
    op.execute("CREATE INDEX IF NOT EXISTS idx_attendance_records_marked_by ON attendance_records (marked_by);")

    # 8. mooc_enrollments unindexed FK
    op.execute("CREATE INDEX IF NOT EXISTS idx_mooc_verified_by ON mooc_enrollments (verified_by);")

    # 9. notification_log unindexed FK
    op.execute("CREATE INDEX IF NOT EXISTS idx_notification_log_guardian_id ON notification_log (guardian_id);")

    # 10. students unindexed FK
    op.execute("CREATE INDEX IF NOT EXISTS idx_students_campus_id ON students (campus_id);")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_timetable_slots_campus_id;")
    op.execute("DROP INDEX IF EXISTS idx_timetable_slots_dept_id;")
    op.execute("DROP INDEX IF EXISTS idx_timetable_slots_faculty_id;")
    op.execute("DROP INDEX IF EXISTS idx_timetable_slots_room_id;")
    op.execute("DROP INDEX IF EXISTS idx_timetable_slots_room_id_fk;")
    op.execute("DROP INDEX IF EXISTS idx_timetable_slots_subject_id;")
    op.execute("DROP INDEX IF EXISTS idx_sessions_campus_id;")
    op.execute("DROP INDEX IF EXISTS idx_sessions_room_id_fk;")
    op.execute("DROP INDEX IF EXISTS idx_sessions_substitute_faculty_id;")
    op.execute("DROP INDEX IF EXISTS idx_od_requests_faculty_approved;")
    op.execute("DROP INDEX IF EXISTS idx_od_requests_hod_approved;")
    op.execute("DROP INDEX IF EXISTS idx_condonation_hod_id;")
    op.execute("DROP INDEX IF EXISTS idx_condonation_subject_id;")
    op.execute("DROP INDEX IF EXISTS idx_od_documents_od_request_id;")
    op.execute("DROP INDEX IF EXISTS idx_enrollment_notif_request_id;")
    op.execute("DROP INDEX IF EXISTS idx_attendance_records_marked_by;")
    op.execute("DROP INDEX IF EXISTS idx_mooc_verified_by;")
    op.execute("DROP INDEX IF EXISTS idx_notification_log_guardian_id;")
    op.execute("DROP INDEX IF EXISTS idx_students_campus_id;")
