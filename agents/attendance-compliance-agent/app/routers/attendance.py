"""Attendance marking and calculation endpoints."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..attendance_calculator import (
    calculate_attendance_percentage,
    calculate_section_attendance,
    get_defaulting_students,
)
from ..models import get_db
from ..timetable import get_attendance_for_session, mark_attendance

router = APIRouter(prefix="/attendance", tags=["Attendance"])


class MarkAttendance(BaseModel):
    session_id: str
    student_id: str
    status: str  # present, absent, od
    marked_by: str = None


class AttendanceCalcRequest(BaseModel):
    student_id: str
    subject_code: str
    start_date: str = None  # YYYY-MM-DD
    end_date: str = None


class SectionCalcRequest(BaseModel):
    section: str
    start_date: str = None
    end_date: str = None


@router.post("/mark")
def mark(data: MarkAttendance, db: Session = Depends(get_db)):
    try:
        result = mark_attendance(
            db,
            session_id=data.session_id,
            student_id=data.student_id,
            status=data.status,
            marked_by=data.marked_by,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/session/{session_id}")
def get_session_attendance(session_id: str, db: Session = Depends(get_db)):
    return get_attendance_for_session(db, session_id)


@router.post("/calculate")
def calculate(data: AttendanceCalcRequest, db: Session = Depends(get_db)):
    try:
        start = date.fromisoformat(data.start_date) if data.start_date else None
        end = date.fromisoformat(data.end_date) if data.end_date else None
        result = calculate_attendance_percentage(
            db, data.student_id, data.subject_code, start, end
        )
        return result.to_dict()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/calculate-section")
def calculate_section(data: SectionCalcRequest, db: Session = Depends(get_db)):
    try:
        start = date.fromisoformat(data.start_date) if data.start_date else None
        end = date.fromisoformat(data.end_date) if data.end_date else None
        return calculate_section_attendance(db, data.section, start, end)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/defaulters/{section}")
def defaulters(
    section: str,
    threshold: float = 75.0,
    start_date: str | None = None,
    end_date: str | None = None,
    db: Session = Depends(get_db),
):
    try:
        start = date.fromisoformat(start_date) if start_date else None
        end = date.fromisoformat(end_date) if end_date else None
        return get_defaulting_students(db, section, threshold, start, end)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
