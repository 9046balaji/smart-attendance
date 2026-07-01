"""Timetable slot management and session generation."""

import json
from datetime import date, time

from sqlalchemy.orm import Session

from .models import (
    Holiday,
    SessionRecord,
    SessionStatus,
    SessionType,
    TimetableSlot,
)


def create_timetable_slot(
    db: Session,
    day_of_week: int,
    start_time: time,
    end_time: time,
    subject_code: str,
    session_type: SessionType,
    section: str,
    faculty_id: str,
    room_id: str,
    effective_from: date,
    effective_to: date,
) -> TimetableSlot:
    slot = TimetableSlot(
        day_of_week=day_of_week,
        start_time=start_time,
        end_time=end_time,
        subject_code=subject_code,
        session_type=session_type,
        section=section,
        faculty_id=faculty_id,
        room_id=room_id,
        effective_from=effective_from,
        effective_to=effective_to,
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return slot


def list_timetable_slots(
    db: Session,
    section: str | None = None,
    subject_code: str | None = None,
    faculty_id: str | None = None,
) -> list[TimetableSlot]:
    query = db.query(TimetableSlot)
    if section:
        query = query.filter(TimetableSlot.section == section)
    if subject_code:
        query = query.filter(TimetableSlot.subject_code == subject_code)
    if faculty_id:
        query = query.filter(TimetableSlot.faculty_id == faculty_id)
    return query.all()


def get_holiday_dates(db: Session, check_date: date) -> list[date]:
    holidays = db.query(Holiday).filter(Holiday.date == check_date).all()
    return [h.date for h in holidays]


def is_holiday(db: Session, check_date: date, section: str | None = None) -> bool:
    holidays = db.query(Holiday).filter(Holiday.date == check_date).all()
    if not holidays:
        return False
    for h in holidays:
        affects = h.affects_sections
        if affects is None or affects == "all" or affects.strip() == "all":
            return True
        if section:
            if affects.startswith("["):
                try:
                    sections = json.loads(affects)
                    if section in sections:
                        return True
                except Exception:
                    if section in affects:
                        return True
            elif section in affects:
                return True
    return False


def generate_sessions_for_date(
    db: Session,
    target_date: date,
    section: str | None = None,
) -> list[SessionRecord]:
    """Generate session records from timetable slots for a given date."""
    day_of_week = target_date.weekday()  # 0=Monday

    query = db.query(TimetableSlot).filter(
        TimetableSlot.day_of_week == day_of_week,
        TimetableSlot.effective_from <= target_date,
        TimetableSlot.effective_to >= target_date,
    )
    if section:
        query = query.filter(TimetableSlot.section == section)

    slots = query.all()
    created_sessions = []

    for slot in slots:
        # Skip if holiday applies
        if is_holiday(db, target_date, slot.section):
            continue

        # Check if session already exists
        existing = (
            db.query(SessionRecord)
            .filter(SessionRecord.date == target_date)
            .filter(SessionRecord.start_time == slot.start_time)
            .filter(SessionRecord.subject_code == slot.subject_code)
            .filter(SessionRecord.section == slot.section)
            .first()
        )
        if existing:
            continue

        session = SessionRecord(
            date=target_date,
            start_time=slot.start_time,
            end_time=slot.end_time,
            subject_code=slot.subject_code,
            session_type=slot.session_type,
            section=slot.section,
            faculty_id=slot.faculty_id,
            room_id=slot.room_id,
            status=SessionStatus.SCHEDULED,
        )
        db.add(session)
        created_sessions.append(session)

    db.commit()
    for s in created_sessions:
        db.refresh(s)
    return created_sessions


def get_sessions(
    db: Session,
    section: str | None = None,
    subject_code: str | None = None,
    faculty_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    status: SessionStatus = None,
) -> list[SessionRecord]:
    query = db.query(SessionRecord)
    if section:
        query = query.filter(SessionRecord.section == section)
    if subject_code:
        query = query.filter(SessionRecord.subject_code == subject_code)
    if faculty_id:
        query = query.filter(SessionRecord.faculty_id == faculty_id)
    if date_from:
        query = query.filter(SessionRecord.date >= date_from)
    if date_to:
        query = query.filter(SessionRecord.date <= date_to)
    if status:
        query = query.filter(SessionRecord.status == status)
    return query.order_by(SessionRecord.date, SessionRecord.start_time).all()


def update_session_status(
    db: Session,
    session_id: str,
    status: SessionStatus,
) -> SessionRecord:
    session = db.query(SessionRecord).filter(SessionRecord.id == session_id).first()
    if not session:
        raise ValueError(f"Session {session_id} not found")
    session.status = status
    db.commit()
    db.refresh(session)
    return session


def mark_attendance(
    db: Session,
    session_id: str,
    student_id: str,
    status: str,  # present, absent, od
    marked_by: str | None = None,
) -> dict:
    """Mark attendance for a student in a session."""
    from .models import AttendanceEvent, AttendanceStatus

    session = db.query(SessionRecord).filter(SessionRecord.id == session_id).first()
    if not session:
        raise ValueError(f"Session {session_id} not found")

    status_enum = AttendanceStatus(status)

    existing = (
        db.query(AttendanceEvent)
        .filter(AttendanceEvent.session_id == session_id)
        .filter(AttendanceEvent.student_id == student_id)
        .first()
    )

    if existing:
        existing.status = status_enum
        existing.marked_by = marked_by or existing.marked_by
        db.commit()
        return {"id": existing.id, "status": status, "updated": True}
    else:
        event = AttendanceEvent(
            session_id=session_id,
            student_id=student_id,
            status=status_enum,
            marked_by=marked_by,
            is_od=(status_enum == AttendanceStatus.OD),
        )
        db.add(event)
        db.commit()
        db.refresh(event)
        return {"id": event.id, "status": status, "created": True}


def get_attendance_for_session(db: Session, session_id: str) -> list[dict]:
    from .models import AttendanceEvent, Student

    events = (
        db.query(AttendanceEvent, Student)
        .join(Student, AttendanceEvent.student_id == Student.id)
        .filter(AttendanceEvent.session_id == session_id)
        .all()
    )
    return [
        {
            "student_id": e.student_id,
            "student_name": s.name,
            "status": e.status.value,
            "marked_by": e.marked_by,
            "marked_at": e.marked_at.isoformat() if e.marked_at else None,
        }
        for e, s in events
    ]
