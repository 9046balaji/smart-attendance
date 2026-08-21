"""add role status check constraints

Revision ID: 0030_add_role_status_check_constraints
Revises: 0029_add_missing_fk_indexes
Create Date: 2026-08-21 21:21:00.000000

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '0030_add_role_status_check_constraints'
down_revision = '0029_add_missing_fk_indexes'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. users.role check constraint
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_role CHECK (role IN ('superadmin', 'admin', 'hod', 'faculty', 'viewer', 'student'));"
    )

    # 2. od_requests.status check constraint
    op.execute(
        "ALTER TABLE od_requests ADD CONSTRAINT ck_od_requests_status CHECK (status IN ('pending', 'approved', 'rejected', 'cancelled'));"
    )

    # 3. condonation_requests.status check constraint
    op.execute(
        "ALTER TABLE condonation_requests ADD CONSTRAINT ck_condonation_requests_status CHECK (status IN ('pending', 'approved', 'rejected', 'cancelled'));"
    )

    # 4. sessions.status check constraint
    op.execute(
        "ALTER TABLE sessions ADD CONSTRAINT ck_sessions_status CHECK (status IN ('scheduled', 'in_progress', 'completed', 'cancelled'));"
    )

    # 5. Validate ck_timetable_day constraint if present
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_timetable_day') THEN ALTER TABLE timetable_slots VALIDATE CONSTRAINT ck_timetable_day; END IF; END $$;"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_role;")
    op.execute("ALTER TABLE od_requests DROP CONSTRAINT IF EXISTS ck_od_requests_status;")
    op.execute("ALTER TABLE condonation_requests DROP CONSTRAINT IF EXISTS ck_condonation_requests_status;")
    op.execute("ALTER TABLE sessions DROP CONSTRAINT IF EXISTS ck_sessions_status;")
