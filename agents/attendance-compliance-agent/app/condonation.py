"""Attendance condonation workflow (VFSTR R22)."""

from datetime import datetime
from typing import List, Optional

from sqlalchemy.orm import Session

from .models import CondonationRecord, CondonationStatus, Student, Subject

# R22 Rules
FIRST_CONDONATION_MIN = 65.0
SECOND_CONDONATION_MIN = 55.0  # if applicable
MAX_CONDONATIONS_PER_SEMESTER = 2


def create_condonation_request(
    db: Session,
    student_id: str,
    subject_code: str,
    attendance_percent: float,
    semester: str,
    fee_paid: bool = False,
) -> CondonationRecord:
    if attendance_percent >= 75.0:
        raise ValueError("Attendance is already >= 75%, condonation not needed")

    existing_approved = (
        db.query(CondonationRecord)
        .filter(CondonationRecord.student_id == student_id)
        .filter(CondonationRecord.semester == semester)
        .filter(CondonationRecord.status == CondonationStatus.APPROVED)
        .count()
    )

    if attendance_percent < FIRST_CONDONATION_MIN:
        if existing_approved >= 1:
            if attendance_percent < SECOND_CONDONATION_MIN:
                raise ValueError(
                    f"Attendance {attendance_percent}% below second condonation minimum ({SECOND_CONDONATION_MIN}%)"
                )
        else:
            raise ValueError(
                f"Attendance {attendance_percent}% below first condonation minimum ({FIRST_CONDONATION_MIN}%)"
            )

    if existing_approved >= MAX_CONDONATIONS_PER_SEMESTER:
        raise ValueError(
            f"Maximum {MAX_CONDONATIONS_PER_SEMESTER} condonations allowed per semester"
        )

    record = CondonationRecord(
        student_id=student_id,
        subject_code=subject_code,
        attendance_percent=attendance_percent,
        semester=semester,
        fee_paid=fee_paid,
        status=CondonationStatus.PENDING,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def approve_condonation(
    db: Session,
    request_id: str,
) -> CondonationRecord:
    record = db.query(CondonationRecord).filter(CondonationRecord.id == request_id).first()
    if not record:
        raise ValueError(f"Condonation request {request_id} not found")
    if not record.fee_paid:
        raise ValueError("Fee must be paid before condonation can be approved")
    record.status = CondonationStatus.APPROVED
    db.commit()
    db.refresh(record)
    return record


def reject_condonation(db: Session, request_id: str) -> CondonationRecord:
    record = db.query(CondonationRecord).filter(CondonationRecord.id == request_id).first()
    if not record:
        raise ValueError(f"Condonation request {request_id} not found")
    record.status = CondonationStatus.REJECTED
    db.commit()
    db.refresh(record)
    return record


def pay_condonation_fee(db: Session, request_id: str) -> CondonationRecord:
    record = db.query(CondonationRecord).filter(CondonationRecord.id == request_id).first()
    if not record:
        raise ValueError(f"Condonation request {request_id} not found")
    record.fee_paid = True
    db.commit()
    db.refresh(record)
    return record


def get_condonation_requests(
    db: Session,
    student_id: str = None,
    subject_code: str = None,
    status: CondonationStatus = None,
) -> List[CondonationRecord]:
    query = db.query(CondonationRecord)
    if student_id:
        query = query.filter(CondonationRecord.student_id == student_id)
    if subject_code:
        query = query.filter(CondonationRecord.subject_code == subject_code)
    if status:
        query = query.filter(CondonationRecord.status == status)
    return query.order_by(CondonationRecord.created_at.desc()).all()


def get_condonation(db: Session, request_id: str) -> Optional[CondonationRecord]:
    return db.query(CondonationRecord).filter(CondonationRecord.id == request_id).first()
