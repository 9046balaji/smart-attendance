"""Attendance percentage calculator with VFSTR R22 rules."""

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from .models import (
    AttendanceEvent,
    AttendanceStatus,
    CondonationRecord,
    CondonationStatus,
    Holiday,
    SessionRecord,
    TimetableSlot,
)


class AttendanceResult:
    def __init__(
        self,
        student_id: str,
        student_name: str,
        subject_code: str,
        subject_name: str,
        total_sessions: int,
        attended: int,
        od: int,
        absent: int,
        percentage: float,
        status: str,
    ):
        self.student_id = student_id
        self.student_name = student_name
        self.subject_code = subject_code
        self.subject_name = subject_name
        self.total_sessions = total_sessions
        self.attended = attended
        self.od = od
        self.absent = absent
        self.percentage = percentage
        self.status = status

    def to_dict(self) -> dict[str, Any]:
        return {
            "student_id": self.student_id,
            "student_name": self.student_name,
            "subject_code": self.subject_code,
            "subject_name": self.subject_name,
            "total_sessions": self.total_sessions,
            "attended": self.attended,
            "od": self.od,
            "absent": self.absent,
            "percentage": round(self.percentage, 1),
            "status": self.status,
        }


def _get_holiday_dates(db: Session, section: str) -> set:
    """Return set of holiday dates applicable to the given section."""
    holidays = db.query(Holiday).all()
    holiday_dates = set()
    for h in holidays:
        affects = h.affects_sections
        if affects is None or affects == "all" or affects.strip() == "all":
            holiday_dates.add(h.date)
        elif affects.startswith("["):
            try:
                import json

                sections = json.loads(affects)
                if section in sections:
                    holiday_dates.add(h.date)
            except Exception:
                if section in affects:
                    holiday_dates.add(h.date)
        elif section in affects:
            holiday_dates.add(h.date)
    return holiday_dates


def calculate_attendance_percentage(
    db: Session,
    student_id: str,
    subject_code: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> AttendanceResult:
    """Calculate attendance % for a single student and subject."""
    from .models import Student, Subject

    student = db.query(Student).filter(Student.id == student_id).first()
    subject = db.query(Subject).filter(Subject.code == subject_code).first()

    if not student:
        raise ValueError(f"Student {student_id} not found")
    if not subject:
        raise ValueError(f"Subject {subject_code} not found")

    query = (
        db.query(SessionRecord)
        .filter(SessionRecord.subject_code == subject_code)
        .filter(SessionRecord.section == student.section)
    )
    if start_date:
        query = query.filter(SessionRecord.date >= start_date)
    if end_date:
        query = query.filter(SessionRecord.date <= end_date)

    sessions = query.all()

    holiday_dates = _get_holiday_dates(db, student.section)
    valid_sessions = [s for s in sessions if s.date not in holiday_dates]
    total_sessions = len(valid_sessions)

    if total_sessions == 0:
        return AttendanceResult(
            student_id=student_id,
            student_name=student.name,
            subject_code=subject_code,
            subject_name=subject.name,
            total_sessions=0,
            attended=0,
            od=0,
            absent=0,
            percentage=0.0,
            status="eligible",
        )

    session_ids = [s.id for s in valid_sessions]
    events = (
        db.query(AttendanceEvent)
        .filter(AttendanceEvent.student_id == student_id)
        .filter(AttendanceEvent.session_id.in_(session_ids))
        .all()
    )

    event_map = {e.session_id: e for e in events}
    attended = 0
    od_count = 0
    absent = 0

    for s in valid_sessions:
        ev = event_map.get(s.id)
        if ev:
            if ev.status == AttendanceStatus.PRESENT:
                attended += 1
            elif ev.status == AttendanceStatus.OD:
                od_count += 1
            else:
                absent += 1
        else:
            absent += 1

    effective_present = attended + od_count
    percentage = (effective_present / total_sessions) * 100 if total_sessions else 0.0

    # Check condonation status
    condonation = (
        db.query(CondonationRecord)
        .filter(CondonationRecord.student_id == student_id)
        .filter(CondonationRecord.subject_code == subject_code)
        .filter(CondonationRecord.status == CondonationStatus.APPROVED)
        .first()
    )

    if percentage >= 75:
        status = "eligible"
    elif 65 <= percentage < 75:
        status = "condonation_possible"
        if condonation:
            status = "condonation_approved"
    else:
        status = "not_eligible"

    return AttendanceResult(
        student_id=student_id,
        student_name=student.name,
        subject_code=subject_code,
        subject_name=subject.name,
        total_sessions=total_sessions,
        attended=attended,
        od=od_count,
        absent=absent,
        percentage=percentage,
        status=status,
    )


def calculate_section_attendance(
    db: Session,
    section: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    """Calculate attendance for all students in a section."""
    from .models import Student

    students = db.query(Student).filter(Student.section == section).all()
    # Find all subject codes for this section via timetable slots
    slots = db.query(TimetableSlot).filter(TimetableSlot.section == section).all()
    subject_codes = list({s.subject_code for s in slots})

    results = []
    for student in students:
        student_data = {
            "student_id": student.id,
            "student_name": student.name,
            "subjects": [],
        }
        for code in subject_codes:
            try:
                result = calculate_attendance_percentage(
                    db, student.id, code, start_date, end_date
                )
                student_data["subjects"].append(result.to_dict())
            except ValueError:
                continue
        results.append(student_data)
    return results


def get_defaulting_students(
    db: Session,
    section: str,
    threshold: float = 75.0,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    """Get students below the attendance threshold."""
    all_data = calculate_section_attendance(db, section, start_date, end_date)
    defaulters = []
    for student in all_data:
        for subj in student["subjects"]:
            if subj["percentage"] < threshold:
                defaulters.append(
                    {
                        "student_id": student["student_id"],
                        "student_name": student["student_name"],
                        "subject_code": subj["subject_code"],
                        "subject_name": subj["subject_name"],
                        "percentage": subj["percentage"],
                        "status": subj["status"],
                    }
                )
    return defaulters
