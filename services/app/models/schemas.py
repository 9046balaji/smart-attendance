"""Pydantic schemas for request / response validation."""

import re
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

# ── Attendance Event ─────────────────────────────────────────────────────────


class AttendanceEventIn(BaseModel):
    """Payload POSTed by the edge EventSender."""

    device_id: str
    room_id: str
    student_id: str
    student_name: str | None = None
    confidence: float
    timestamp: float  # Unix epoch
    session_id: str
    camera_id: str
    event_hash: str | None = None
    edge_sig_algo: str | None = None
    edge_signature: str | None = None


class AttendanceEventOut(BaseModel):
    id: int
    device_id: str
    room_id: str
    student_id: str
    student_name: str  # joined from students table
    session_id: str
    confidence: float | None = None
    camera_id: str | None = None
    created_at: datetime


# ── Sessions ─────────────────────────────────────────────────────────────────


class SessionCreateIn(BaseModel):
    room_id: str
    class_id: str
    subject: str | None = None


class SessionOut(BaseModel):
    id: str
    room_id: str
    class_id: str
    subject: str | None = None
    started_at: datetime
    ended_at: datetime | None = None
    event_count: int = 0
    ble_key: str | None = None
    substitute_faculty_id: UUID | None = None


class SessionSubstituteIn(BaseModel):
    substitute_faculty_id: UUID | None = None


# ── Manual Override ──────────────────────────────────────────────────────────


class AttendanceOverrideIn(BaseModel):
    student_id: str
    session_id: str  # UUID of the session
    status: str = Field(pattern=r"^(present|absent)$")
    reason: str | None = Field(None, max_length=200)


class AttendanceOverrideOut(BaseModel):
    id: int
    student_id: str
    session_id: str
    status: str
    source: str
    marked_at: datetime


# ── Students ─────────────────────────────────────────────────────────────────


class StudentOut(BaseModel):
    id: str
    name: str
    department: str | None = None
    section: str | None = None
    is_active: bool = True


# ── Edge Devices ─────────────────────────────────────────────────────────────


class DeviceOut(BaseModel):
    device_id: str
    room_id: str
    building: str | None = None
    floor: int | None = None
    last_seen: datetime | None = None
    is_active: bool = True


# ── Dashboard ────────────────────────────────────────────────────────────────


class DashboardStats(BaseModel):
    present_today: int
    total_students: int
    events_today: int
    active_sessions: int
    online_devices: int
    total_devices: int
    offline_alerts: int
    recent_events: list[AttendanceEventOut]


# ── Timetable (Doc 07) ──────────────────────────────────────────────────────


class TimetableSlotCreate(BaseModel):
    """One period entry parsed from the timetable XLSX."""

    department: str
    year: int
    section: str
    day_of_week: int  # 0=Mon … 5=Sat
    period: int  # 1-8
    start_time: str  # "HH:MM"
    end_time: str  # "HH:MM"
    subject_code: str | None = None
    subject_name: str | None = None
    room_id: str | None = None
    faculty_name: str | None = None
    is_lab: bool = False
    effective_from: date | None = None


class TimetableSlotOut(TimetableSlotCreate):
    """Timetable slot as returned from the database."""

    id: int


class TimetableImportResponse(BaseModel):
    status: str
    sheets_processed: int
    slots_created: int
    warnings: list[str]


class TodayScheduleSlot(BaseModel):
    period: int
    start_time: str
    end_time: str
    subject: str
    room_id: str | None = None
    faculty: str | None = None
    session_id: str | None = None
    session_status: str | None = None  # "active" | "ended" | "pending"


# ── Student Enrollment (Doc 08) ─────────────────────────────────────────────


class StudentImport(BaseModel):
    """Single student record parsed from XLSX or CSV import."""

    id: str
    name: str
    department: str | None = None
    year: int | None = None
    section: str | None = None


class StudentImportResponse(BaseModel):
    """Response from bulk student import endpoint."""

    status: str
    total_processed: int
    inserted: int
    updated: int
    skipped: int
    warnings: list[str]
    sections_found: list[str]


class StudentOutEnhanced(BaseModel):
    """Enhanced student record with face-enrollment status."""

    id: str
    name: str
    department: str | None = None
    year: int | None = None
    section: str | None = None
    enrolled_at: datetime | None = None
    is_active: bool = True
    has_face_enrolled: bool = False

    model_config = {"from_attributes": True}


class StudentStats(BaseModel):
    """Aggregate enrollment statistics."""

    total_students: int
    with_face_enrolled: int
    without_face_enrolled: int
    by_department: dict[str, int]
    by_year: dict[str, int]
    by_section: dict[str, int]


class FaceEnrollResponse(BaseModel):
    """Response from single-student face enrollment."""

    student_id: str
    photo_path: str
    embedding_dim: int
    faiss_index_updated: bool
    faces_detected: int
    message: str


class TodayScheduleResponse(BaseModel):
    date: date
    day: str
    section: str
    periods: list[TodayScheduleSlot]


class SyncSessionsRequest(BaseModel):
    date: date
    department: str | None = None
    year: int | None = None
    section: str | None = None


class SyncSessionsResponse(BaseModel):
    sessions_created: int
    sessions_skipped: int
    details: list[dict]


# ── Attendance Summary (Doc 09) ──────────────────────────────────────────────


class SubjectAttendance(BaseModel):
    """Attendance counts for one student in one subject."""

    attended: int
    conducted: int
    percentage: float


class StudentSummary(BaseModel):
    """One student's complete attendance breakdown."""

    id: str
    name: str
    subjects: dict[str, SubjectAttendance]
    total_percentage: float


class SubjectInfo(BaseModel):
    """Metadata for a subject appearing in the summary."""

    code: str
    name: str
    total_sessions: int


class AttendanceSummaryResponse(BaseModel):
    """Full section attendance summary returned by the summary endpoint."""

    department: str
    year: int
    section: str
    from_date: date
    to_date: date
    subjects: list[SubjectInfo]
    students: list[StudentSummary]
    section_average: float
    below_75_count: int
    below_85_count: int


class AttendanceAlert(BaseModel):
    """A single student flagged for low attendance."""

    student_id: str
    student_name: str
    department: str
    year: int
    section: str
    overall_percentage: float
    subjects_below: list[dict]


class AttendanceAlertResponse(BaseModel):
    """Response for the low-attendance alerts endpoint."""

    threshold: float
    total_alerts: int
    alerts: list[AttendanceAlert]


# ── Authentication & Users (Doc 10) ─────────────────────────────────────────


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=128)
    role: Literal["admin", "faculty", "viewer"] = "viewer"
    department: str | None = None

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        errors: list[str] = []
        if not re.search(r"[A-Z]", v):
            errors.append("uppercase letter")
        if not re.search(r"[a-z]", v):
            errors.append("lowercase letter")
        if not re.search(r"\d", v):
            errors.append("digit")
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', v):
            errors.append("special character")
        if errors:
            raise ValueError(f"Password must contain: {', '.join(errors)}")
        return v


class UserOut(BaseModel):
    id: UUID
    username: str
    email: str
    full_name: str
    role: str
    department: str | None = None
    is_active: bool
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class UserUpdate(BaseModel):
    role: Literal["admin", "faculty", "viewer"] | None = None
    department: str | None = None
    is_active: bool | None = None


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenRefresh(BaseModel):
    refresh_token: str


class ChangePassword(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password_strength(cls, v: str) -> str:
        errors: list[str] = []
        if not re.search(r"[A-Z]", v):
            errors.append("uppercase letter")
        if not re.search(r"[a-z]", v):
            errors.append("lowercase letter")
        if not re.search(r"\d", v):
            errors.append("digit")
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', v):
            errors.append("special character")
        if errors:
            raise ValueError(f"Password must contain: {', '.join(errors)}")
        return v


class LoginForm(BaseModel):
    username: str
    password: str


class AuditLogOut(BaseModel):
    # audit_log.id is a bigserial, not a UUID (see services/postgres/init.sql).
    id: int
    user_id: UUID | None = None
    action: str
    resource: str | None = None
    resource_id: str | None = None
    details: dict | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
