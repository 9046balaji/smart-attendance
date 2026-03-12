"""Pydantic schemas for request / response validation."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ── Attendance Event ─────────────────────────────────────────────────────────

class AttendanceEventIn(BaseModel):
    """Payload POSTed by the edge EventSender."""
    device_id: str
    room_id: str
    student_id: str
    student_name: str
    confidence: float
    timestamp: float          # Unix epoch
    session_id: str
    camera_id: str


class AttendanceEventOut(BaseModel):
    id: int
    device_id: str
    room_id: str
    student_id: str
    student_name: str         # joined from students table
    session_id: str
    confidence: Optional[float] = None
    camera_id: Optional[str] = None
    created_at: datetime


# ── Sessions ─────────────────────────────────────────────────────────────────

class SessionCreateIn(BaseModel):
    room_id: str
    class_id: str
    subject: Optional[str] = None


class SessionOut(BaseModel):
    id: str
    room_id: str
    class_id: str
    subject: Optional[str] = None
    started_at: datetime
    ended_at: Optional[datetime] = None
    event_count: int = 0


# ── Manual Override ──────────────────────────────────────────────────────────

class AttendanceOverrideIn(BaseModel):
    student_id: str
    session_id: str           # UUID of the session
    status: str = Field(pattern=r"^(present|absent)$")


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
    department: Optional[str] = None
    section: Optional[str] = None
    is_active: bool = True


# ── Edge Devices ─────────────────────────────────────────────────────────────

class DeviceOut(BaseModel):
    device_id: str
    room_id: str
    building: Optional[str] = None
    floor: Optional[int] = None
    last_seen: Optional[datetime] = None
    is_active: bool = True


# ── Dashboard ────────────────────────────────────────────────────────────────

class DashboardStats(BaseModel):
    present_today: int
    total_events_today: int
    sessions_today: int
    active_devices: int
    recent_events: list[AttendanceEventOut]
