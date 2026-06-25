"""SQLAlchemy models for Attendance Compliance Agent."""

import os
import uuid
from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

Base = declarative_base()

# Use environment variable for database URL, fallback to SQLite with warning
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./attendance.db")

if DATABASE_URL.startswith("sqlite"):
    print(
        "WARNING: Using SQLite database. For production, set DATABASE_URL to PostgreSQL connection string."
    )
    engine = create_engine(DATABASE_URL, echo=False)
else:
    # PostgreSQL configuration
    engine = create_engine(DATABASE_URL, echo=False, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


# ── Enums ──────────────────────────────────────────────────────────────────
class SessionType(str, PyEnum):
    LECTURE = "L"
    TUTORIAL = "T"
    PRACTICAL = "P"


class SessionStatus(str, PyEnum):
    SCHEDULED = "scheduled"
    ONGOING = "ongoing"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class AttendanceStatus(str, PyEnum):
    PRESENT = "present"
    ABSENT = "absent"
    OD = "od"
    PENDING = "pending"


class ODStatus(str, PyEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class CondonationStatus(str, PyEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class HolidayType(str, PyEnum):
    UNIVERSITY = "university_holiday"
    EXAM = "exam"
    FDP = "faculty_dev"
    EMERGENCY = "emergency"


# ── Core Models ────────────────────────────────────────────────────────────


class Student(Base):
    __tablename__ = "students"
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    section = Column(String, nullable=False)
    branch = Column(String, nullable=False)
    semester = Column(String, nullable=False)
    email = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)


class Subject(Base):
    __tablename__ = "subjects"
    code = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    credits = Column(Integer, default=3)
    branch = Column(String)
    semester = Column(String)


class TimetableSlot(Base):
    __tablename__ = "timetable_slots"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    day_of_week = Column(Integer, nullable=False)  # 0=Mon, 6=Sun
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    subject_code = Column(String, ForeignKey("subjects.code"), nullable=False)
    session_type = Column(Enum(SessionType), nullable=False)
    section = Column(String, nullable=False)
    faculty_id = Column(String, nullable=False)
    room_id = Column(String, nullable=False)
    effective_from = Column(Date, nullable=False)
    effective_to = Column(Date, nullable=False)

    subject = relationship("Subject")


class SessionRecord(Base):
    __tablename__ = "sessions"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    date = Column(Date, nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    subject_code = Column(String, ForeignKey("subjects.code"), nullable=False)
    session_type = Column(Enum(SessionType), nullable=False)
    section = Column(String, nullable=False)
    faculty_id = Column(String, nullable=False)
    room_id = Column(String, nullable=False)
    status = Column(Enum(SessionStatus), default=SessionStatus.SCHEDULED)
    created_at = Column(DateTime, default=datetime.utcnow)

    subject = relationship("Subject")
    attendance_events = relationship(
        "AttendanceEvent", back_populates="session", cascade="all, delete"
    )


class AttendanceEvent(Base):
    __tablename__ = "attendance_events"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(String, ForeignKey("sessions.id"), nullable=False)
    student_id = Column(String, ForeignKey("students.id"), nullable=False)
    status = Column(Enum(AttendanceStatus), nullable=False)
    marked_by = Column(String)  # faculty_id or edge_node
    marked_at = Column(DateTime, default=datetime.utcnow)
    is_od = Column(Boolean, default=False)

    session = relationship("SessionRecord", back_populates="attendance_events")
    student = relationship("Student")

    __table_args__ = (
        UniqueConstraint(
            "session_id", "student_id", name="uq_attendance_session_student"
        ),
    )


class Holiday(Base):
    __tablename__ = "holidays"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    date = Column(Date, nullable=False)
    name = Column(String, nullable=False)
    type = Column(Enum(HolidayType), default=HolidayType.UNIVERSITY)
    affects_sections = Column(Text)  # JSON list or "all"

    __table_args__ = (UniqueConstraint("date", name="uq_holiday_date"),)


class ODRequest(Base):
    __tablename__ = "od_requests"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    student_id = Column(String, ForeignKey("students.id"), nullable=False)
    date = Column(Date, nullable=False)
    reason = Column(Text, nullable=False)
    document_url = Column(String)
    status = Column(Enum(ODStatus), default=ODStatus.PENDING)
    approved_by_faculty = Column(String)
    approved_by_hod = Column(String)
    approved_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)

    student = relationship("Student")


class CondonationRecord(Base):
    __tablename__ = "condonation_records"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    student_id = Column(String, ForeignKey("students.id"), nullable=False)
    subject_code = Column(String, ForeignKey("subjects.code"), nullable=False)
    attendance_percent = Column(Float, nullable=False)
    semester = Column(String, nullable=False)
    fee_paid = Column(Boolean, default=False)
    status = Column(Enum(CondonationStatus), default=CondonationStatus.PENDING)
    created_at = Column(DateTime, default=datetime.utcnow)

    student = relationship("Student")
    subject = relationship("Subject")


# ── DB helper ──────────────────────────────────────────────────────────────
def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
