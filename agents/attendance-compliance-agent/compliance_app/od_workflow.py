"""On-Duty (OD) leave request and approval workflow."""

from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from .models import (
    AttendanceEvent,
    AttendanceStatus,
    ODRequest,
    ODStatus,
    SessionRecord,
)

VALID_OD_REASONS = [
    "sports",
    "technical_competition",
    "cultural_event",
    "medical_emergency",
    "family_emergency",
    "inter_college_hackathon",
    "workshop",
    "conference",
    "industrial_visit",
]


def create_od_request(
    db: Session,
    student_id: str,
    req_date: date,
    reason: str,
    document_url: str | None = None,
) -> ODRequest:
    # Validate reason
    reason_lower = reason.lower().strip().replace(" ", "_")
    valid = any(v in reason_lower for v in VALID_OD_REASONS) or any(
        reason_lower.startswith(v) for v in VALID_OD_REASONS
    )
    if not valid:
        raise ValueError(
            f"Invalid OD reason: {reason}. Must be one of: {VALID_OD_REASONS}"
        )

    od = ODRequest(
        student_id=student_id,
        date=req_date,
        reason=reason,
        document_url=document_url,
        status=ODStatus.PENDING,
    )
    db.add(od)
    db.commit()
    db.refresh(od)
    return od


def approve_od_faculty(
    db: Session,
    request_id: str,
    faculty_id: str,
) -> ODRequest:
    od = db.query(ODRequest).filter(ODRequest.id == request_id).first()
    if not od:
        raise ValueError(f"OD request {request_id} not found")
    if od.status != ODStatus.PENDING:
        raise ValueError(f"Cannot approve: status is {od.status.value}")

    od.approved_by_faculty = faculty_id
    db.commit()
    db.refresh(od)
    return od


def approve_od_hod(
    db: Session,
    request_id: str,
    hod_id: str,
) -> ODRequest:
    od = db.query(ODRequest).filter(ODRequest.id == request_id).first()
    if not od:
        raise ValueError(f"OD request {request_id} not found")
    if not od.approved_by_faculty:
        raise ValueError("Faculty approval required before HOD approval")

    od.approved_by_hod = hod_id
    od.status = ODStatus.APPROVED
    od.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(od)

    # Update attendance events for the OD date
    sessions = db.query(SessionRecord).filter(SessionRecord.date == od.date).all()
    for session in sessions:
        event = (
            db.query(AttendanceEvent)
            .filter(AttendanceEvent.session_id == session.id)
            .filter(AttendanceEvent.student_id == od.student_id)
            .first()
        )
        if event:
            event.status = AttendanceStatus.OD
            event.is_od = True
        else:
            event = AttendanceEvent(
                session_id=session.id,
                student_id=od.student_id,
                status=AttendanceStatus.OD,
                is_od=True,
                marked_by=f"OD:{request_id}",
            )
            db.add(event)
    db.commit()
    return od


def reject_od(
    db: Session,
    request_id: str,
    rejected_by: str,
    reason: str | None = None,
) -> ODRequest:
    od = db.query(ODRequest).filter(ODRequest.id == request_id).first()
    if not od:
        raise ValueError(f"OD request {request_id} not found")
    od.status = ODStatus.REJECTED
    db.commit()
    db.refresh(od)
    return od


def get_od_requests(
    db: Session,
    student_id: str | None = None,
    status: ODStatus = None,
) -> list[ODRequest]:
    query = db.query(ODRequest)
    if student_id:
        query = query.filter(ODRequest.student_id == student_id)
    if status:
        query = query.filter(ODRequest.status == status)
    return query.order_by(ODRequest.created_at.desc()).all()


def get_od_request(db: Session, request_id: str) -> ODRequest | None:
    return db.query(ODRequest).filter(ODRequest.id == request_id).first()
