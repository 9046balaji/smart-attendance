"""Timetable slot and session generation endpoints."""

from datetime import date, time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..models import SessionRecord, SessionStatus, SessionType, TimetableSlot, get_db
from ..timetable import (
    create_timetable_slot,
    generate_sessions_for_date,
    get_sessions,
    list_timetable_slots,
    update_session_status,
)

router = APIRouter(prefix="/timetable", tags=["Timetable"])


class TimetableSlotCreate(BaseModel):
    day_of_week: int  # 0-6
    start_time: str  # "HH:MM"
    end_time: str
    subject_code: str
    session_type: str  # L, T, P
    section: str
    faculty_id: str
    room_id: str
    effective_from: str  # YYYY-MM-DD
    effective_to: str


class TimetableSlotOut(BaseModel):
    id: str
    day_of_week: int
    start_time: str
    end_time: str
    subject_code: str
    session_type: str
    section: str
    faculty_id: str
    room_id: str
    effective_from: str
    effective_to: str

    model_config = ConfigDict(from_attributes=True)


@router.post("/slots", response_model=TimetableSlotOut)
def add_slot(data: TimetableSlotCreate, db: Session = Depends(get_db)):
    try:
        start = time.fromisoformat(data.start_time)
        end = time.fromisoformat(data.end_time)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid time format, use HH:MM")
    st = SessionType(data.session_type.upper())
    slot = create_timetable_slot(
        db,
        day_of_week=data.day_of_week,
        start_time=start,
        end_time=end,
        subject_code=data.subject_code,
        session_type=st,
        section=data.section,
        faculty_id=data.faculty_id,
        room_id=data.room_id,
        effective_from=date.fromisoformat(data.effective_from),
        effective_to=date.fromisoformat(data.effective_to),
    )
    return _slot_out(slot)


@router.get("/slots", response_model=list[TimetableSlotOut])
def get_slots(
    section: str | None = None,
    subject_code: str | None = None,
    faculty_id: str | None = None,
    db: Session = Depends(get_db),
):
    slots = list_timetable_slots(db, section, subject_code, faculty_id)
    return [_slot_out(s) for s in slots]


@router.post("/generate-sessions/{target_date}")
def generate_sessions(
    target_date: str,
    section: str | None = None,
    db: Session = Depends(get_db),
):
    try:
        d = date.fromisoformat(target_date)
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Invalid date format, use YYYY-MM-DD"
        )
    sessions = generate_sessions_for_date(db, d, section)
    return {
        "created": len(sessions),
        "date": target_date,
        "sessions": [_session_out(s) for s in sessions],
    }


@router.get("/sessions", response_model=list[dict])
def list_sessions(
    section: str | None = None,
    subject_code: str | None = None,
    faculty_id: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
):
    dfrom = date.fromisoformat(date_from) if date_from else None
    dto = date.fromisoformat(date_to) if date_to else None
    st = SessionStatus(status) if status else None
    sessions = get_sessions(db, section, subject_code, faculty_id, dfrom, dto, st)
    return [_session_out(s) for s in sessions]


@router.patch("/sessions/{session_id}/status")
def patch_session_status(session_id: str, status: str, db: Session = Depends(get_db)):
    try:
        st = SessionStatus(status)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid status")
    session = update_session_status(db, session_id, st)
    return _session_out(session)


def _slot_out(slot: TimetableSlot) -> dict:
    return {
        "id": slot.id,
        "day_of_week": slot.day_of_week,
        "start_time": slot.start_time.isoformat() if slot.start_time else None,
        "end_time": slot.end_time.isoformat() if slot.end_time else None,
        "subject_code": slot.subject_code,
        "session_type": slot.session_type.value,
        "section": slot.section,
        "faculty_id": slot.faculty_id,
        "room_id": slot.room_id,
        "effective_from": (
            slot.effective_from.isoformat() if slot.effective_from else None
        ),
        "effective_to": slot.effective_to.isoformat() if slot.effective_to else None,
    }


def _session_out(session: SessionRecord) -> dict:
    return {
        "id": session.id,
        "date": session.date.isoformat() if session.date else None,
        "start_time": session.start_time.isoformat() if session.start_time else None,
        "end_time": session.end_time.isoformat() if session.end_time else None,
        "subject_code": session.subject_code,
        "session_type": session.session_type.value,
        "section": session.section,
        "faculty_id": session.faculty_id,
        "room_id": session.room_id,
        "status": session.status.value,
    }
