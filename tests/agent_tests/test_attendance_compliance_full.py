"""Comprehensive integration tests for the Attendance Compliance Agent."""

import os
import sys
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../agents/attendance-compliance-agent")))

from datetime import date as dt_date
from datetime import time as dt_time

from compliance_app.main import app
from compliance_app.models import (
    Base,
    HolidayType,
    SessionRecord,
    SessionType,
    Student,
    Subject,
    TimetableSlot,
    get_db,
)

# Use file-based SQLite for tests to avoid in-memory thread/connection issues
SQLALCHEMY_DATABASE_URL = f"sqlite:///{tempfile.mktemp(suffix='.db')}"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app, headers={"X-Internal-Secret": "smartclass_compliance_internal_secret_key"})


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    # Seed data
    db.add(
        Student(
            id="2024CS001",
            name="Alice",
            section="AIML-3-A",
            branch="CS",
            semester="S3",
            email="alice@test.com",
        )
    )
    db.add(
        Student(
            id="2024CS002", name="Bob", section="AIML-3-A", branch="CS", semester="S3"
        )
    )
    db.add(
        Subject(
            code="CS201", name="Data Structures", credits=4, branch="CS", semester="S3"
        )
    )
    db.add(
        Subject(code="CS202", name="Algorithms", credits=4, branch="CS", semester="S3")
    )
    db.commit()
    db.close()
    yield
    Base.metadata.drop_all(bind=engine)


# ── Health & Root ──────────────────────────────────────────────────────────


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_root():
    r = client.get("/")
    assert r.status_code == 200
    assert "Attendance Compliance Agent" in r.json()["message"]


# ── Students ───────────────────────────────────────────────────────────────


def test_create_student():
    r = client.post(
        "/students/",
        json={
            "id": "2024CS003",
            "name": "Charlie",
            "section": "AIML-3-A",
            "branch": "CS",
            "semester": "S3",
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == "2024CS003"
    assert data["name"] == "Charlie"


def test_list_students():
    r = client.get("/students/")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 2


def test_get_student():
    r = client.get("/students/2024CS001")
    assert r.status_code == 200
    assert r.json()["name"] == "Alice"


# ── Subjects ───────────────────────────────────────────────────────────────


def test_create_subject():
    r = client.post(
        "/subjects/",
        json={
            "code": "CS203",
            "name": "DBMS",
            "credits": 3,
        },
    )
    assert r.status_code == 200


def test_list_subjects():
    r = client.get("/subjects/")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 2


# ── Timetable & Sessions ───────────────────────────────────────────────────


def test_create_timetable_slot():
    r = client.post(
        "/timetable/slots",
        json={
            "day_of_week": 0,
            "start_time": "09:00",
            "end_time": "09:50",
            "subject_code": "CS201",
            "session_type": "L",
            "section": "AIML-3-A",
            "faculty_id": "FAC001",
            "room_id": "A101",
            "effective_from": "2026-01-01",
            "effective_to": "2026-05-31",
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["subject_code"] == "CS201"
    assert data["session_type"] == "L"


def test_generate_sessions():
    # First create a slot for Monday
    client.post(
        "/timetable/slots",
        json={
            "day_of_week": 0,
            "start_time": "09:00",
            "end_time": "09:50",
            "subject_code": "CS201",
            "session_type": "L",
            "section": "AIML-3-A",
            "faculty_id": "FAC001",
            "room_id": "A101",
            "effective_from": "2026-01-01",
            "effective_to": "2026-05-31",
        },
    )
    # 2026-01-05 is a Monday
    r = client.post(
        "/timetable/generate-sessions/2026-01-05", params={"section": "AIML-3-A"}
    )
    assert r.status_code == 200
    data = r.json()
    assert data["created"] == 1


def test_generate_sessions_no_duplicate():
    client.post(
        "/timetable/slots",
        json={
            "day_of_week": 0,
            "start_time": "10:00",
            "end_time": "10:50",
            "subject_code": "CS201",
            "session_type": "L",
            "section": "AIML-3-A",
            "faculty_id": "FAC001",
            "room_id": "A101",
            "effective_from": "2026-01-01",
            "effective_to": "2026-05-31",
        },
    )
    client.post(
        "/timetable/generate-sessions/2026-01-05", params={"section": "AIML-3-A"}
    )
    r = client.post(
        "/timetable/generate-sessions/2026-01-05", params={"section": "AIML-3-A"}
    )
    data = r.json()
    assert data["created"] == 0


# ── Holidays ───────────────────────────────────────────────────────────────


def test_add_holiday():
    r = client.post(
        "/holidays/",
        json={
            "date": "2026-01-05",
            "name": "Holi",
            "type": "university_holiday",
            "affects_sections": "all",
        },
    )
    assert r.status_code == 200
    assert r.json()["name"] == "Holi"


def test_sessions_skipped_on_holiday():
    # Create slot for Monday
    client.post(
        "/timetable/slots",
        json={
            "day_of_week": 0,
            "start_time": "09:00",
            "end_time": "09:50",
            "subject_code": "CS201",
            "session_type": "L",
            "section": "AIML-3-A",
            "faculty_id": "FAC001",
            "room_id": "A101",
            "effective_from": "2026-01-01",
            "effective_to": "2026-05-31",
        },
    )
    # Add holiday on Jan 5
    client.post(
        "/holidays/",
        json={
            "date": "2026-01-05",
            "name": "Holi",
            "type": "university_holiday",
            "affects_sections": "all",
        },
    )
    r = client.post(
        "/timetable/generate-sessions/2026-01-05", params={"section": "AIML-3-A"}
    )
    data = r.json()
    assert data["created"] == 0


# ── Attendance Marking ─────────────────────────────────────────────────────


def test_mark_attendance():
    # Create slot and session
    client.post(
        "/timetable/slots",
        json={
            "day_of_week": 0,
            "start_time": "09:00",
            "end_time": "09:50",
            "subject_code": "CS201",
            "session_type": "L",
            "section": "AIML-3-A",
            "faculty_id": "FAC001",
            "room_id": "A101",
            "effective_from": "2026-01-01",
            "effective_to": "2026-05-31",
        },
    )
    gen = client.post(
        "/timetable/generate-sessions/2026-01-05", params={"section": "AIML-3-A"}
    )
    sessions = gen.json()["sessions"]
    assert len(sessions) == 1
    session_id = sessions[0]["id"]

    r = client.post(
        "/attendance/mark",
        json={
            "session_id": session_id,
            "student_id": "2024CS001",
            "status": "present",
            "marked_by": "FAC001",
        },
    )
    assert r.status_code == 200
    assert r.json()["status"] == "present"


# ── Attendance Calculation ──────────────────────────────────────────────────


def test_attendance_calculation():
    db = TestingSessionLocal()
    from compliance_app.attendance_calculator import calculate_attendance_percentage
    from compliance_app.timetable import generate_sessions_for_date, mark_attendance

    # Create slot
    db.add(
        TimetableSlot(
            day_of_week=0,
            start_time=dt_time(9, 0),
            end_time=dt_time(9, 50),
            subject_code="CS201",
            session_type=SessionType.LECTURE,
            section="AIML-3-A",
            faculty_id="FAC001",
            room_id="A101",
            effective_from=dt_date(2026, 1, 1),
            effective_to=dt_date(2026, 5, 31),
        )
    )
    db.commit()

    # Generate 2 sessions (2 Mondays)
    generate_sessions_for_date(db, dt_date(2026, 1, 5))
    generate_sessions_for_date(db, dt_date(2026, 1, 12))

    # Mark Alice present for both, Bob absent for one
    sess1 = (
        db.query(SessionRecord)
        .filter(SessionRecord.date == dt_date(2026, 1, 5))
        .first()
    )
    sess2 = (
        db.query(SessionRecord)
        .filter(SessionRecord.date == dt_date(2026, 1, 12))
        .first()
    )

    mark_attendance(db, sess1.id, "2024CS001", "present", "FAC001")
    mark_attendance(db, sess2.id, "2024CS001", "present", "FAC001")

    result = calculate_attendance_percentage(db, "2024CS001", "CS201")
    assert result.total_sessions == 2
    assert result.attended == 2
    assert result.percentage == 100.0
    assert result.status == "eligible"
    db.close()


def test_attendance_calculation_with_holiday():
    db = TestingSessionLocal()
    from compliance_app.attendance_calculator import calculate_attendance_percentage
    from compliance_app.holidays import add_holiday
    from compliance_app.timetable import generate_sessions_for_date, mark_attendance

    db.add(
        TimetableSlot(
            day_of_week=0,
            start_time=dt_time(9, 0),
            end_time=dt_time(9, 50),
            subject_code="CS201",
            session_type=SessionType.LECTURE,
            section="AIML-3-A",
            faculty_id="FAC001",
            room_id="A101",
            effective_from=dt_date(2026, 1, 1),
            effective_to=dt_date(2026, 5, 31),
        )
    )
    db.commit()

    # Jan 5, 12, 19 are Mondays
    generate_sessions_for_date(db, dt_date(2026, 1, 5))
    generate_sessions_for_date(db, dt_date(2026, 1, 12))
    generate_sessions_for_date(db, dt_date(2026, 1, 19))

    # Make Jan 12 a holiday
    add_holiday(db, dt_date(2026, 1, 12), "Holi", HolidayType.UNIVERSITY, "all")

    sess1 = (
        db.query(SessionRecord)
        .filter(SessionRecord.date == dt_date(2026, 1, 5))
        .first()
    )
    sess3 = (
        db.query(SessionRecord)
        .filter(SessionRecord.date == dt_date(2026, 1, 19))
        .first()
    )

    mark_attendance(db, sess1.id, "2024CS001", "present", "FAC001")
    mark_attendance(db, sess3.id, "2024CS001", "absent", "FAC001")

    result = calculate_attendance_percentage(db, "2024CS001", "CS201")
    # Total should be 2 (holiday excluded), attended=1, absent=1 -> 50%
    assert result.total_sessions == 2
    assert result.attended == 1
    assert result.absent == 1
    assert result.percentage == 50.0
    assert result.status == "not_eligible"
    db.close()


# ── OD Workflow ────────────────────────────────────────────────────────────


def test_od_workflow():
    db = TestingSessionLocal()
    from compliance_app.attendance_calculator import calculate_attendance_percentage
    from compliance_app.od_workflow import approve_od_faculty, approve_od_hod, create_od_request
    from compliance_app.timetable import generate_sessions_for_date, mark_attendance

    db.add(
        TimetableSlot(
            day_of_week=0,
            start_time=dt_time(9, 0),
            end_time=dt_time(9, 50),
            subject_code="CS201",
            session_type=SessionType.LECTURE,
            section="AIML-3-A",
            faculty_id="FAC001",
            room_id="A101",
            effective_from=dt_date(2026, 1, 1),
            effective_to=dt_date(2026, 5, 31),
        )
    )
    db.commit()

    generate_sessions_for_date(db, dt_date(2026, 1, 5))

    sess1 = (
        db.query(SessionRecord)
        .filter(SessionRecord.date == dt_date(2026, 1, 5))
        .first()
    )
    mark_attendance(db, sess1.id, "2024CS001", "absent", "FAC001")

    # Create OD request
    od = create_od_request(
        db, "2024CS001", dt_date(2026, 1, 5), "sports event", "doc.pdf"
    )
    assert od.status.value == "pending"

    approve_od_faculty(db, od.id, "FAC001")
    od = approve_od_hod(db, od.id, "HOD001")
    assert od.status.value == "approved"

    result = calculate_attendance_percentage(db, "2024CS001", "CS201")
    assert result.od == 1
    assert result.attended == 0
    assert result.percentage == 100.0  # OD counts as present
    db.close()


def test_od_api():
    r = client.post(
        "/od/",
        json={
            "student_id": "2024CS001",
            "date": "2026-03-15",
            "reason": "sports event",
        },
    )
    assert r.status_code == 200
    od_id = r.json()["id"]

    r2 = client.post(f"/od/{od_id}/approve-faculty", params={"faculty_id": "FAC001"})
    assert r2.status_code == 200
    assert r2.json()["approved_by_faculty"] == "FAC001"

    r3 = client.post(f"/od/{od_id}/approve-hod", params={"hod_id": "HOD001"})
    assert r3.status_code == 200
    assert r3.json()["status"] == "approved"


# ── Condonation ────────────────────────────────────────────────────────────


def test_condonation_rules():
    db = TestingSessionLocal()
    from compliance_app.condonation import (
        approve_condonation,
        create_condonation_request,
        pay_condonation_fee,
    )

    # 68.5% -> first condonation (65-74)
    rec = create_condonation_request(
        db, "2024CS001", "CS201", 68.5, "S3", fee_paid=False
    )
    assert rec.status.value == "pending"

    # Cannot approve without fee
    with pytest.raises(ValueError):
        approve_condonation(db, rec.id)

    rec = pay_condonation_fee(db, rec.id)
    assert rec.fee_paid

    rec = approve_condonation(db, rec.id)
    assert rec.status.value == "approved"

    # Below 65% with 1 approved condonation, but above 55% -> second condonation allowed
    rec2 = create_condonation_request(
        db, "2024CS001", "CS202", 60.0, "S3", fee_paid=False
    )
    assert rec2.status.value == "pending"

    # Below 55% with 1 approved condonation -> should fail
    with pytest.raises(ValueError):
        create_condonation_request(db, "2024CS001", "CS203", 50.0, "S3", fee_paid=False)

    db.close()


def test_condonation_api():
    r = client.post(
        "/condonation/",
        json={
            "student_id": "2024CS001",
            "subject_code": "CS201",
            "attendance_percent": 68.5,
            "semester": "S3",
            "fee_paid": False,
        },
    )
    assert r.status_code == 200
    rec_id = r.json()["id"]

    r2 = client.post(f"/condonation/{rec_id}/pay-fee")
    assert r2.status_code == 200
    assert r2.json()["fee_paid"]

    r3 = client.post(f"/condonation/{rec_id}/approve")
    assert r3.status_code == 200
    assert r3.json()["status"] == "approved"


# ── Reports ─────────────────────────────────────────────────────────────────


def test_daily_attendance_report():
    db = TestingSessionLocal()
    from compliance_app.timetable import generate_sessions_for_date, mark_attendance

    db.add(
        TimetableSlot(
            day_of_week=0,
            start_time=dt_time(9, 0),
            end_time=dt_time(9, 50),
            subject_code="CS201",
            session_type=SessionType.LECTURE,
            section="AIML-3-A",
            faculty_id="FAC001",
            room_id="A101",
            effective_from=dt_date(2026, 1, 1),
            effective_to=dt_date(2026, 5, 31),
        )
    )
    db.commit()

    generate_sessions_for_date(db, dt_date(2026, 1, 5))
    sess1 = (
        db.query(SessionRecord)
        .filter(SessionRecord.date == dt_date(2026, 1, 5))
        .first()
    )
    mark_attendance(db, sess1.id, "2024CS001", "present", "FAC001")
    mark_attendance(db, sess1.id, "2024CS002", "absent", "FAC001")

    r = client.post(
        "/reports/",
        json={
            "report_type": "daily_attendance",
            "section": "AIML-3-A",
            "date_range": {"start": "2026-01-05", "end": "2026-01-05"},
            "output_format": "json",
        },
    )
    db.close()
    assert r.status_code == 200
    data = r.json()
    assert data["report_type"] == "daily_attendance"
    assert len(data["data"]) == 1


def test_subject_wise_report_json():
    db = TestingSessionLocal()
    from compliance_app.timetable import generate_sessions_for_date, mark_attendance

    db.add(
        TimetableSlot(
            day_of_week=0,
            start_time=dt_time(9, 0),
            end_time=dt_time(9, 50),
            subject_code="CS201",
            session_type=SessionType.LECTURE,
            section="AIML-3-A",
            faculty_id="FAC001",
            room_id="A101",
            effective_from=dt_date(2026, 1, 1),
            effective_to=dt_date(2026, 5, 31),
        )
    )
    db.commit()

    generate_sessions_for_date(db, dt_date(2026, 1, 5))
    sess1 = (
        db.query(SessionRecord)
        .filter(SessionRecord.date == dt_date(2026, 1, 5))
        .first()
    )
    mark_attendance(db, sess1.id, "2024CS001", "present", "FAC001")

    r = client.post(
        "/reports/",
        json={
            "report_type": "subject_wise_summary",
            "section": "AIML-3-A",
            "date_range": {"start": "2026-01-01", "end": "2026-01-31"},
            "output_format": "json",
        },
    )
    db.close()
    assert r.status_code == 200
    data = r.json()
    assert data["report_type"] == "subject_wise_summary"
    assert len(data["data"]) >= 1


def test_defaulter_report():
    db = TestingSessionLocal()
    from compliance_app.timetable import generate_sessions_for_date, mark_attendance

    db.add(
        TimetableSlot(
            day_of_week=0,
            start_time=dt_time(9, 0),
            end_time=dt_time(9, 50),
            subject_code="CS201",
            session_type=SessionType.LECTURE,
            section="AIML-3-A",
            faculty_id="FAC001",
            room_id="A101",
            effective_from=dt_date(2026, 1, 1),
            effective_to=dt_date(2026, 5, 31),
        )
    )
    db.commit()

    # 3 sessions
    generate_sessions_for_date(db, dt_date(2026, 1, 5))
    generate_sessions_for_date(db, dt_date(2026, 1, 12))
    generate_sessions_for_date(db, dt_date(2026, 1, 19))

    # Mark Bob absent for all
    for d in [dt_date(2026, 1, 5), dt_date(2026, 1, 12), dt_date(2026, 1, 19)]:
        s = db.query(SessionRecord).filter(SessionRecord.date == d).first()
        mark_attendance(db, s.id, "2024CS002", "absent", "FAC001")

    r = client.post(
        "/reports/",
        json={
            "report_type": "defaulter_report",
            "section": "AIML-3-A",
            "date_range": {"start": "2026-01-01", "end": "2026-01-31"},
            "output_format": "json",
        },
    )
    db.close()
    assert r.status_code == 200
    data = r.json()
    assert data["report_type"] == "defaulter_report"
    # Bob should be in defaulters
    bob = [d for d in data["data"] if d["student_id"] == "2024CS002"]
    assert len(bob) == 1
    assert bob[0]["percentage"] == 0.0


def test_report_csv_export():
    db = TestingSessionLocal()
    from compliance_app.timetable import generate_sessions_for_date, mark_attendance

    db.add(
        TimetableSlot(
            day_of_week=0,
            start_time=dt_time(9, 0),
            end_time=dt_time(9, 50),
            subject_code="CS201",
            session_type=SessionType.LECTURE,
            section="AIML-3-A",
            faculty_id="FAC001",
            room_id="A101",
            effective_from=dt_date(2026, 1, 1),
            effective_to=dt_date(2026, 5, 31),
        )
    )
    db.commit()

    generate_sessions_for_date(db, dt_date(2026, 1, 5))
    sess1 = (
        db.query(SessionRecord)
        .filter(SessionRecord.date == dt_date(2026, 1, 5))
        .first()
    )
    mark_attendance(db, sess1.id, "2024CS001", "present", "FAC001")

    r = client.post(
        "/reports/",
        json={
            "report_type": "subject_wise_summary",
            "section": "AIML-3-A",
            "date_range": {"start": "2026-01-01", "end": "2026-01-31"},
            "output_format": "csv",
        },
    )
    db.close()
    assert r.status_code == 200
    assert "text/csv" in r.headers.get("content-type", "")
    body = r.text
    assert "student_id" in body


def test_report_xlsx_export():
    db = TestingSessionLocal()
    from compliance_app.timetable import generate_sessions_for_date, mark_attendance

    db.add(
        TimetableSlot(
            day_of_week=0,
            start_time=dt_time(9, 0),
            end_time=dt_time(9, 50),
            subject_code="CS201",
            session_type=SessionType.LECTURE,
            section="AIML-3-A",
            faculty_id="FAC001",
            room_id="A101",
            effective_from=dt_date(2026, 1, 1),
            effective_to=dt_date(2026, 5, 31),
        )
    )
    db.commit()

    generate_sessions_for_date(db, dt_date(2026, 1, 5))
    sess1 = (
        db.query(SessionRecord)
        .filter(SessionRecord.date == dt_date(2026, 1, 5))
        .first()
    )
    mark_attendance(db, sess1.id, "2024CS001", "present", "FAC001")

    r = client.post(
        "/reports/",
        json={
            "report_type": "subject_wise_summary",
            "section": "AIML-3-A",
            "date_range": {"start": "2026-01-01", "end": "2026-01-31"},
            "output_format": "xlsx",
        },
    )
    db.close()
    assert r.status_code == 200
    ctype = r.headers.get("content-type", "")
    assert "spreadsheet" in ctype or "octet-stream" in ctype
    assert len(r.content) > 0


# ── Edge Cases ─────────────────────────────────────────────────────────────


def test_duplicate_attendance_update():
    db = TestingSessionLocal()
    from compliance_app.timetable import generate_sessions_for_date, mark_attendance

    db.add(
        TimetableSlot(
            day_of_week=0,
            start_time=dt_time(9, 0),
            end_time=dt_time(9, 50),
            subject_code="CS201",
            session_type=SessionType.LECTURE,
            section="AIML-3-A",
            faculty_id="FAC001",
            room_id="A101",
            effective_from=dt_date(2026, 1, 1),
            effective_to=dt_date(2026, 5, 31),
        )
    )
    db.commit()

    generate_sessions_for_date(db, dt_date(2026, 1, 5))
    sess1 = (
        db.query(SessionRecord)
        .filter(SessionRecord.date == dt_date(2026, 1, 5))
        .first()
    )

    mark_attendance(db, sess1.id, "2024CS001", "absent", "FAC001")
    r2 = mark_attendance(db, sess1.id, "2024CS001", "present", "FAC001")
    assert r2["updated"]
    db.close()


def test_invalid_od_reason():
    r = client.post(
        "/od/",
        json={
            "student_id": "2024CS001",
            "date": "2026-03-15",
            "reason": "just chilling",
        },
    )
    assert r.status_code == 400


def test_no_sessions_zero_attendance():
    db = TestingSessionLocal()
    from compliance_app.attendance_calculator import calculate_attendance_percentage

    result = calculate_attendance_percentage(db, "2024CS001", "CS201")
    assert result.total_sessions == 0
    assert result.percentage == 0.0
    assert result.status == "eligible"
    db.close()
