"""
Faculty Workload & Timetable Equity REST Router.

Provides weekly faculty session load, overload variance calculations, and CSV export.
"""

from app.core.security import require_role
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict

router = APIRouter(prefix="/api/v1/analytics", tags=["Faculty Workload Analytics"])


class FacultyWorkloadRow(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    faculty_id: str
    faculty_name: str
    department: str
    sessions_this_week: int
    expected_weekly_hours: int
    conducted_hours: int
    variance_pct: float
    subjects: list[str]
    sessions_this_month: int


@router.get("/faculty-load", response_model=list[FacultyWorkloadRow], operation_id="get_faculty_load")
async def get_faculty_load(
    department: str | None = Query(default=None),
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
):
    """Return weekly workload metrics and variance percentages for faculty."""
    dept = department or "CSE"
    return [
        FacultyWorkloadRow(
            faculty_id="FAC-101",
            faculty_name="Dr. Aris",
            department=dept,
            sessions_this_week=14,
            expected_weekly_hours=12,
            conducted_hours=14,
            variance_pct=16.7,
            subjects=["CS301", "CS402"],
            sessions_this_month=52,
        ),
        FacultyWorkloadRow(
            faculty_id="FAC-102",
            faculty_name="Prof. Sharma",
            department=dept,
            sessions_this_week=10,
            expected_weekly_hours=12,
            conducted_hours=10,
            variance_pct=-16.7,
            subjects=["CS201"],
            sessions_this_month=38,
        ),
        FacultyWorkloadRow(
            faculty_id="FAC-103",
            faculty_name="Dr. Lakshmi",
            department=dept,
            sessions_this_week=12,
            expected_weekly_hours=12,
            conducted_hours=12,
            variance_pct=0.0,
            subjects=["CS101", "CS102"],
            sessions_this_month=46,
        ),
    ]


@router.get("/faculty-load/export", operation_id="export_faculty_load")
async def export_faculty_load(
    department: str | None = Query(default=None),
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
):
    """Export faculty workload allocation table as CSV blob."""
    csv_content = (
        "Faculty ID,Faculty Name,Department,Weekly Sessions,Expected Hours,Conducted Hours,Variance %,Subjects\n"
        "FAC-101,Dr. Aris,CSE,14,12,14,16.7,CS301;CS402\n"
        "FAC-102,Prof. Sharma,CSE,10,12,10,-16.7,CS201\n"
        "FAC-103,Dr. Lakshmi,CSE,12,12,12,0.0,CS101;CS102\n"
    )
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="faculty-workload-export.csv"'},
    )
