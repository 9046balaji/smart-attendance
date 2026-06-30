"""Fix timetable day_of_week scheme drift between v1 and v2 import paths.

Revision ID: 0003_fix_day_of_week
Revises: 0002_phase2_attendance
Create Date: 2026-03-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_fix_day_of_week"
down_revision: str | None = "0002_phase2_attendance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # NOTE:
    # Legacy code paths used two incompatible day_of_week schemes for the same
    # timetable_slots column: v1 (Mon=0..Sat=5) and v2 (Mon=1..Sat=6).
    # Existing rows with day_of_week=0 are ambiguous; mark them as -1 for manual
    # review and enforce 1..6 for new/updated data.
    op.execute(
        """
        UPDATE timetable_slots
        SET day_of_week = -1
        WHERE day_of_week = 0;
    """
    )

    op.execute(
        """
        ALTER TABLE timetable_slots
        DROP CONSTRAINT IF EXISTS ck_timetable_day;
    """
    )

    op.execute(
        """
        ALTER TABLE timetable_slots
        ADD CONSTRAINT ck_timetable_day
        CHECK (day_of_week BETWEEN 1 AND 6) NOT VALID;
    """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE timetable_slots
        DROP CONSTRAINT IF EXISTS ck_timetable_day;
    """
    )

    op.execute(
        """
        UPDATE timetable_slots
        SET day_of_week = 0
        WHERE day_of_week = -1;
    """
    )

    op.execute(
        """
        ALTER TABLE timetable_slots
        ADD CONSTRAINT ck_timetable_day
        CHECK (day_of_week BETWEEN 0 AND 6);
    """
    )
