"""Report generation in XLSX, CSV, and PDF formats."""

import csv
import io
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from .attendance_calculator import (
    calculate_section_attendance,
    get_defaulting_students,
)
from .models import (
    AttendanceEvent,
    CondonationRecord,
    ODRequest,
    SessionRecord,
    Student,
    Subject,
)


def _build_report(
    db: Session,
    report_type: str,
    section: str,
    date_range: dict[str, str],
    subject_code: str | None = None,
) -> dict[str, Any]:
    start = date.fromisoformat(date_range["start"])
    end = date.fromisoformat(date_range["end"])

    if report_type == "daily_attendance":
        return _daily_attendance_report(db, section, start)
    elif report_type == "subject_wise_summary":
        return _subject_wise_report(db, section, start, end)
    elif report_type == "monthly_report":
        return _monthly_report(db, section, start, end)
    elif report_type == "defaulter_report":
        return _defaulter_report(db, section, start, end)
    elif report_type == "od_report":
        return _od_report(db, section, start, end)
    elif report_type == "condonation_report":
        return _condonation_report(db, section, start, end)
    else:
        raise ValueError(f"Unknown report type: {report_type}")


def _daily_attendance_report(
    db: Session, section: str, target_date: date
) -> dict[str, Any]:
    sessions = (
        db.query(SessionRecord)
        .filter(SessionRecord.section == section)
        .filter(SessionRecord.date == target_date)
        .all()
    )

    data = []
    for session in sessions:
        events = (
            db.query(AttendanceEvent, Student)
            .join(Student, AttendanceEvent.student_id == Student.id)
            .filter(AttendanceEvent.session_id == session.id)
            .all()
        )
        data.append(
            {
                "session_id": session.id,
                "subject_code": session.subject_code,
                "session_type": session.session_type.value,
                "start_time": (
                    session.start_time.isoformat() if session.start_time else None
                ),
                "end_time": session.end_time.isoformat() if session.end_time else None,
                "status": session.status.value,
                "attendance": [
                    {
                        "student_id": e.student_id,
                        "student_name": s.name,
                        "status": e.status.value,
                    }
                    for e, s in events
                ],
            }
        )

    return {
        "report_type": "daily_attendance",
        "section": section,
        "date": target_date.isoformat(),
        "data": data,
    }


def _subject_wise_report(
    db: Session, section: str, start: date, end: date
) -> dict[str, Any]:
    attendance_data = calculate_section_attendance(db, section, start, end)
    return {
        "report_type": "subject_wise_summary",
        "section": section,
        "date_range": {"start": start.isoformat(), "end": end.isoformat()},
        "data": attendance_data,
    }


def _monthly_report(
    db: Session, section: str, start: date, end: date
) -> dict[str, Any]:
    attendance_data = calculate_section_attendance(db, section, start, end)
    return {
        "report_type": "monthly_report",
        "section": section,
        "date_range": {"start": start.isoformat(), "end": end.isoformat()},
        "data": attendance_data,
    }


def _defaulter_report(
    db: Session, section: str, start: date, end: date
) -> dict[str, Any]:
    defaulters = get_defaulting_students(
        db, section, threshold=75.0, start_date=start, end_date=end
    )
    return {
        "report_type": "defaulter_report",
        "section": section,
        "date_range": {"start": start.isoformat(), "end": end.isoformat()},
        "data": defaulters,
    }


def _od_report(db: Session, section: str, start: date, end: date) -> dict[str, Any]:
    students = db.query(Student).filter(Student.section == section).all()
    student_ids = [s.id for s in students]

    ods = (
        db.query(ODRequest)
        .filter(ODRequest.student_id.in_(student_ids))
        .filter(ODRequest.date >= start)
        .filter(ODRequest.date <= end)
        .all()
    )

    data = []
    for od in ods:
        student = db.query(Student).filter(Student.id == od.student_id).first()
        data.append(
            {
                "request_id": od.id,
                "student_id": od.student_id,
                "student_name": student.name if student else "Unknown",
                "date": od.date.isoformat() if od.date else None,
                "reason": od.reason,
                "status": od.status.value,
                "approved_by_faculty": od.approved_by_faculty,
                "approved_by_hod": od.approved_by_hod,
            }
        )

    return {
        "report_type": "od_report",
        "section": section,
        "date_range": {"start": start.isoformat(), "end": end.isoformat()},
        "data": data,
    }


def _condonation_report(
    db: Session, section: str, start: date, end: date
) -> dict[str, Any]:
    students = db.query(Student).filter(Student.section == section).all()
    student_ids = [s.id for s in students]

    records = (
        db.query(CondonationRecord)
        .filter(CondonationRecord.student_id.in_(student_ids))
        .all()
    )

    data = []
    for rec in records:
        student = db.query(Student).filter(Student.id == rec.student_id).first()
        subject = db.query(Subject).filter(Subject.code == rec.subject_code).first()
        data.append(
            {
                "request_id": rec.id,
                "student_id": rec.student_id,
                "student_name": student.name if student else "Unknown",
                "subject_code": rec.subject_code,
                "subject_name": subject.name if subject else "Unknown",
                "attendance_percent": rec.attendance_percent,
                "semester": rec.semester,
                "fee_paid": rec.fee_paid,
                "status": rec.status.value,
            }
        )

    return {
        "report_type": "condonation_report",
        "section": section,
        "date_range": {"start": start.isoformat(), "end": end.isoformat()},
        "data": data,
    }


def to_csv(report: dict[str, Any]) -> str:
    buf = io.StringIO()
    report_type = report["report_type"]
    data = report.get("data", [])

    if report_type in ("subject_wise_summary", "monthly_report"):
        writer = csv.writer(buf)
        writer.writerow(
            [
                "student_id",
                "student_name",
                "subject_code",
                "subject_name",
                "total_sessions",
                "attended",
                "od",
                "absent",
                "percentage",
                "status",
            ]
        )
        for student in data:
            for subj in student.get("subjects", []):
                writer.writerow(
                    [
                        student["student_id"],
                        student["student_name"],
                        subj["subject_code"],
                        subj["subject_name"],
                        subj["total_sessions"],
                        subj["attended"],
                        subj["od"],
                        subj["absent"],
                        subj["percentage"],
                        subj["status"],
                    ]
                )
    elif report_type == "defaulter_report":
        writer = csv.writer(buf)
        writer.writerow(
            [
                "student_id",
                "student_name",
                "subject_code",
                "subject_name",
                "percentage",
                "status",
            ]
        )
        for row in data:
            writer.writerow(
                [
                    row["student_id"],
                    row["student_name"],
                    row["subject_code"],
                    row["subject_name"],
                    row["percentage"],
                    row["status"],
                ]
            )
    elif report_type == "od_report":
        writer = csv.writer(buf)
        writer.writerow(
            ["request_id", "student_id", "student_name", "date", "reason", "status"]
        )
        for row in data:
            writer.writerow(
                [
                    row["request_id"],
                    row["student_id"],
                    row["student_name"],
                    row["date"],
                    row["reason"],
                    row["status"],
                ]
            )
    elif report_type == "condonation_report":
        writer = csv.writer(buf)
        writer.writerow(
            [
                "request_id",
                "student_id",
                "student_name",
                "subject_code",
                "subject_name",
                "attendance_percent",
                "semester",
                "fee_paid",
                "status",
            ]
        )
        for row in data:
            writer.writerow(
                [
                    row["request_id"],
                    row["student_id"],
                    row["student_name"],
                    row["subject_code"],
                    row["subject_name"],
                    row["attendance_percent"],
                    row["semester"],
                    row["fee_paid"],
                    row["status"],
                ]
            )
    else:
        writer = csv.writer(buf)
        if data and isinstance(data, list) and len(data) > 0:
            keys = list(data[0].keys())
            writer.writerow(keys)
            for row in data:
                writer.writerow([str(row.get(k, "")) for k in keys])

    buf.seek(0)
    return buf.getvalue()


def to_xlsx_bytes(report: dict[str, Any]) -> bytes:
    try:
        from openpyxl import Workbook
    except ImportError:
        raise ImportError("openpyxl is required for XLSX export")

    wb = Workbook()
    ws = wb.active
    ws.title = report.get("report_type", "Report")

    report_type = report["report_type"]
    data = report.get("data", [])

    if report_type in ("subject_wise_summary", "monthly_report"):
        ws.append(
            [
                "student_id",
                "student_name",
                "subject_code",
                "subject_name",
                "total_sessions",
                "attended",
                "od",
                "absent",
                "percentage",
                "status",
            ]
        )
        for student in data:
            for subj in student.get("subjects", []):
                ws.append(
                    [
                        student["student_id"],
                        student["student_name"],
                        subj["subject_code"],
                        subj["subject_name"],
                        subj["total_sessions"],
                        subj["attended"],
                        subj["od"],
                        subj["absent"],
                        subj["percentage"],
                        subj["status"],
                    ]
                )
    elif report_type == "defaulter_report":
        ws.append(
            [
                "student_id",
                "student_name",
                "subject_code",
                "subject_name",
                "percentage",
                "status",
            ]
        )
        for row in data:
            ws.append(
                [
                    row["student_id"],
                    row["student_name"],
                    row["subject_code"],
                    row["subject_name"],
                    row["percentage"],
                    row["status"],
                ]
            )
    elif report_type == "od_report":
        ws.append(
            ["request_id", "student_id", "student_name", "date", "reason", "status"]
        )
        for row in data:
            ws.append(
                [
                    row["request_id"],
                    row["student_id"],
                    row["student_name"],
                    row["date"],
                    row["reason"],
                    row["status"],
                ]
            )
    elif report_type == "condonation_report":
        ws.append(
            [
                "request_id",
                "student_id",
                "student_name",
                "subject_code",
                "subject_name",
                "attendance_percent",
                "semester",
                "fee_paid",
                "status",
            ]
        )
        for row in data:
            ws.append(
                [
                    row["request_id"],
                    row["student_id"],
                    row["student_name"],
                    row["subject_code"],
                    row["subject_name"],
                    row["attendance_percent"],
                    row["semester"],
                    row["fee_paid"],
                    row["status"],
                ]
            )
    elif data and len(data) > 0:
        keys = list(data[0].keys())
        ws.append(keys)
        for row in data:
            ws.append([str(row.get(k, "")) for k in keys])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


def generate_report(
    db: Session,
    report_type: str,
    section: str,
    date_range: dict[str, str],
    output_format: str = "json",
    subject_code: str | None = None,
) -> dict[str, Any]:
    report = _build_report(db, report_type, section, date_range, subject_code)
    report["output_format"] = output_format

    if output_format == "csv":
        report["csv_content"] = to_csv(report)
    elif output_format == "xlsx":
        report["xlsx_bytes"] = to_xlsx_bytes(report)

    return report
