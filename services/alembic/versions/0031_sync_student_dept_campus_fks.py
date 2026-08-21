"""sync student dept campus fks

Revision ID: 0031_sync_student_dept_campus_fks
Revises: 0030_add_role_status_check_constraints
Create Date: 2026-08-21 21:24:00.000000

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '0031_sync_student_dept_campus_fks'
down_revision = '0030_add_role_status_check_constraints'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Update students.department_id based on departments.code or departments.name
    op.execute(
        """
        UPDATE students
        SET department_id = departments.id
        FROM departments
        WHERE students.department_id IS NULL
          AND (UPPER(students.department) = UPPER(departments.code) OR UPPER(students.department) = UPPER(departments.name));
        """
    )

    # 2. Update students.campus_id to first campus if null
    op.execute(
        """
        UPDATE students
        SET campus_id = (SELECT id FROM campuses LIMIT 1)
        WHERE students.campus_id IS NULL;
        """
    )


def downgrade() -> None:
    pass
