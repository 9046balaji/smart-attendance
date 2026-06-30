from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.core.database import get_db

router = APIRouter(tags=["Filters"])


@router.get("/api/v1/filters/departments", response_model=list[str])
async def filter_departments(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return distinct departments from active timetable slots."""
    result = await db.execute(
        text(
            """
            SELECT DISTINCT department FROM timetable_slots
            WHERE effective_to IS NULL
            ORDER BY department
            """
        )
    )
    return [r[0] for r in result.fetchall()]


@router.get("/api/v1/filters/years", response_model=list[int])
async def filter_years(
    department: str = Query(..., alias="dept"),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return distinct years for a department from active timetable slots."""
    result = await db.execute(
        text(
            """
            SELECT DISTINCT year FROM timetable_slots
            WHERE effective_to IS NULL AND department = :dept
            ORDER BY year
            """
        ),
        {"dept": department},
    )
    return [r[0] for r in result.fetchall()]


@router.get("/api/v1/filters/sections", response_model=list[str])
async def filter_sections(
    department: str = Query(..., alias="dept"),
    year: int = Query(...),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return distinct sections for a department+year."""
    result = await db.execute(
        text(
            """
            SELECT DISTINCT section FROM timetable_slots
            WHERE effective_to IS NULL AND department = :dept AND year = :year
            ORDER BY section
            """
        ),
        {"dept": department, "year": year},
    )
    return [r[0] for r in result.fetchall()]


@router.get("/api/v1/filters/subjects")
async def filter_subjects(
    department: str = Query(..., alias="dept"),
    year: int = Query(...),
    section: str = Query(...),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return distinct subjects for a department+year+section."""
    result = await db.execute(
        text(
            """
            SELECT DISTINCT subject_code, subject_name FROM timetable_slots
            WHERE effective_to IS NULL
              AND department = :dept AND year = :year AND section = :sec
            ORDER BY subject_name
            """
        ),
        {"dept": department, "year": year, "sec": section},
    )
    return [
        {"code": r["subject_code"], "name": r["subject_name"]}
        for r in result.mappings().all()
    ]


@router.get("/api/v1/filters/rooms", response_model=list[str])
async def filter_rooms(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return distinct room IDs from active timetable slots."""
    result = await db.execute(
        text(
            """
            SELECT DISTINCT room_id FROM timetable_slots
            WHERE effective_to IS NULL AND room_id IS NOT NULL AND room_id <> ''
            ORDER BY room_id
            """
        )
    )
    return [r[0] for r in result.fetchall()]


@router.get("/api/v1/filters/faculty", response_model=list[str])
async def filter_faculty(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return distinct faculty names from active timetable slots."""
    result = await db.execute(
        text(
            """
            SELECT DISTINCT faculty_name FROM timetable_slots
            WHERE effective_to IS NULL AND faculty_name IS NOT NULL AND faculty_name <> ''
            ORDER BY faculty_name
            """
        )
    )
    return [r[0] for r in result.fetchall()]
