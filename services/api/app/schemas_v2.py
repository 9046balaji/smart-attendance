"""
Pydantic v2 schemas for Phase 1 — Timetable, Student, Holiday endpoints.
"""

from datetime import date, datetime, time
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


# ═══════════════════════════════════════════════════════════════════════════════
#  Campus / Department / Room / Subject
# ═══════════════════════════════════════════════════════════════════════════════

class CampusOut(BaseModel):
    id: int
    name: str
    code: str
    created_at: Optional[datetime] = None


class DepartmentOut(BaseModel):
    id: int
    campus_id: Optional[int] = None
    school_name: Optional[str] = None
    name: str
    code: str
    created_at: Optional[datetime] = None


class RoomOut(BaseModel):
    id: int
    campus_id: Optional[int] = None
    building: Optional[str] = None
    room_number: Optional[str] = None
    capacity: Optional[int] = None


class SubjectOut(BaseModel):
    id: int
    code: str
    name: str
    department_id: Optional[int] = None
    year: Optional[int] = None
    semester: Optional[int] = None
    credits: Optional[int] = None
    has_lecture: bool = True
    has_tutorial: bool = False
    has_practical: bool = False


# ═══════════════════════════════════════════════════════════════════════════════
#  Timetable Upload
# ═══════════════════════════════════════════════════════════════════════════════

class TimetableUploadResponse(BaseModel):
    slots_created: int
    warnings: list[str]
    errors: list[str]


class TimetableSlotV2Out(BaseModel):
    id: int
    department_code: Optional[str] = None
    year: int
    section: str
    subject_code: Optional[str] = None
    subject_name: str
    faculty_name: Optional[str] = None
    room_number: Optional[str] = None
    day_of_week: int
    period_number: int
    start_time: str
    end_time: str
    session_type: str = "L"
    effective_from: date
    effective_to: Optional[date] = None


class TimetableWeekResponse(BaseModel):
    department_code: str
    year: int
    section: str
    week_start: date
    days: list[dict]
    holidays: list[dict]


# ═══════════════════════════════════════════════════════════════════════════════
#  Session Generation
# ═══════════════════════════════════════════════════════════════════════════════

class SessionGenerateRequest(BaseModel):
    from_date: date
    to_date: date
    department_code: Optional[str] = None
    campus_id: Optional[int] = None

    @field_validator("to_date")
    @classmethod
    def to_date_after_from(cls, v, info):
        from_d = info.data.get("from_date")
        if from_d and v < from_d:
            raise ValueError("to_date must be >= from_date")
        return v


class SessionGenerateResponse(BaseModel):
    sessions_created: int
    days_skipped_holiday: list[str]
    days_processed: int


# ═══════════════════════════════════════════════════════════════════════════════
#  Student Bulk Import
# ═══════════════════════════════════════════════════════════════════════════════

class StudentImportError(BaseModel):
    row: int
    student_id: Optional[str] = None
    reason: str


class StudentBulkImportResponse(BaseModel):
    total: int
    created: int
    updated: int
    errors: list[StudentImportError]


class StudentV2Out(BaseModel):
    id: str
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    department: Optional[str] = None
    department_code: Optional[str] = None
    year: Optional[int] = None
    section: Optional[str] = None
    campus_id: Optional[int] = None
    is_lateral_entry: bool = False
    enrollment_date: Optional[date] = None
    dob: Optional[date] = None
    is_active: bool = True
    has_face_enrolled: bool = False
    created_at: Optional[datetime] = None


class FaceEnrollV2Response(BaseModel):
    success: bool
    encoding_dim: int


# ═══════════════════════════════════════════════════════════════════════════════
#  Holiday Management
# ═══════════════════════════════════════════════════════════════════════════════

class HolidayCreateRequest(BaseModel):
    campus_id: int
    holiday_date: date
    name: str = Field(min_length=1, max_length=200)
    type: Literal["national", "state", "university", "exam_suspension"]


class HolidayOut(BaseModel):
    id: int
    campus_id: Optional[int] = None
    holiday_date: date
    name: str
    type: Optional[str] = None
    created_at: Optional[datetime] = None


class HolidayImportResponse(BaseModel):
    total: int
    created: int
    errors: list[dict]


class ErrorResponse(BaseModel):
    error: str
    detail: str
    field_errors: Optional[dict[str, list[str]]] = None
