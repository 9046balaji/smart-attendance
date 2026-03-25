"""
Phase 2 — Pydantic v2 schemas for attendance recording, calculation,
OD/condonation, review cycles, MOOC tracking, and report endpoints.
"""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


# ═══════════════════════════════════════════════════════════════════════════════
#  Enums
# ═══════════════════════════════════════════════════════════════════════════════

class AttendanceStatusEnum(str, Enum):
    present = "present"
    absent = "absent"
    od_present = "od_present"
    medical_leave = "medical_leave"
    late = "late"
    excused = "excused"


class MarkedVia(str, Enum):
    face_recognition = "face_recognition"
    manual = "manual"
    qr_code = "qr_code"
    bulk = "bulk"


class ODStatus(str, Enum):
    pending = "pending"
    faculty_approved = "faculty_approved"
    hod_approved = "hod_approved"
    rejected = "rejected"


class ODEventType(str, Enum):
    hackathon = "hackathon"
    sports = "sports"
    cultural = "cultural"
    industrial_visit = "industrial_visit"
    internship = "internship"
    competition = "competition"
    university_activity = "university_activity"
    other = "other"


class CondonationDecision(str, Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class EligibilityStatus(str, Enum):
    eligible = "eligible"
    conditional = "conditional"
    barred = "barred"


class NotificationType(str, Enum):
    email = "email"
    sms = "sms"
    whatsapp = "whatsapp"


class DeliveryStatus(str, Enum):
    pending = "pending"
    sent = "sent"
    failed = "failed"
    delivered = "delivered"


class MOOCPlatform(str, Enum):
    Swayam = "Swayam"
    NPTEL = "NPTEL"
    Coursera = "Coursera"
    edX = "edX"
    other = "other"


class MOOCCompletionStatus(str, Enum):
    enrolled = "enrolled"
    in_progress = "in_progress"
    completed = "completed"
    failed = "failed"


# ═══════════════════════════════════════════════════════════════════════════════
#  Attendance Marking
# ═══════════════════════════════════════════════════════════════════════════════

class AttendanceMarkItem(BaseModel):
    student_id: str
    status: AttendanceStatusEnum = AttendanceStatusEnum.present
    face_confidence: Optional[float] = Field(None, ge=0.0, le=1.0)
    marked_via: MarkedVia = MarkedVia.manual


class AttendanceMarkRequest(BaseModel):
    session_id: UUID
    attendances: list[AttendanceMarkItem] = Field(..., min_length=1)


class AttendanceMarkResponse(BaseModel):
    marked: int
    updated: int
    errors: list[dict[str, Any]] = Field(default_factory=list)


class AttendanceBulkMarkRequest(BaseModel):
    session_id: UUID
    present_student_ids: list[str] = Field(..., min_length=1)
    marked_via: MarkedVia = MarkedVia.bulk


class AttendanceOverrideRequest(BaseModel):
    status: AttendanceStatusEnum
    override_reason: str = Field(..., min_length=5)


class AttendanceRecordOut(BaseModel):
    id: int
    session_id: UUID
    student_id: str
    status: AttendanceStatusEnum
    marked_by: Optional[str] = None
    marked_at: Optional[datetime] = None
    face_confidence: Optional[float] = None
    marked_via: Optional[str] = None
    is_overridden: bool = False
    override_reason: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# ═══════════════════════════════════════════════════════════════════════════════
#  Attendance Calculation / Summary
# ═══════════════════════════════════════════════════════════════════════════════

class SessionTypeBreakdown(BaseModel):
    total: int = 0
    attended: int = 0
    percentage: Decimal = Decimal("0.00")


class SubjectAttendanceSummary(BaseModel):
    subject_id: int
    subject_code: str
    subject_name: str
    lecture: SessionTypeBreakdown = Field(default_factory=SessionTypeBreakdown)
    tutorial: SessionTypeBreakdown = Field(default_factory=SessionTypeBreakdown)
    practical: SessionTypeBreakdown = Field(default_factory=SessionTypeBreakdown)
    total_sessions: int = 0
    total_attended: int = 0
    overall_percentage: Decimal = Decimal("0.00")
    effective_percentage: Decimal = Decimal("0.00")
    eligibility_status: EligibilityStatus = EligibilityStatus.eligible
    at_risk: bool = False


class StudentFullSummaryResponse(BaseModel):
    student_id: str
    student_name: str
    semester: int
    subjects: list[SubjectAttendanceSummary]
    overall_percentage: Decimal = Decimal("0.00")
    overall_at_risk: bool = False


class StudentSectionRow(BaseModel):
    student_id: str
    student_name: str
    subjects: list[SubjectAttendanceSummary]
    overall_percentage: Decimal = Decimal("0.00")


class SectionSummaryResponse(BaseModel):
    department_code: str
    year: int
    section: str
    semester: int
    from_date: Optional[date] = None
    to_date: Optional[date] = None
    students: list[StudentSectionRow]
    section_average: Decimal = Decimal("0.00")
    below_75_count: int = 0
    below_85_count: int = 0


class DefaulterSubjectInfo(BaseModel):
    subject_code: str
    subject_name: str
    percentage: Decimal


class DefaulterRecord(BaseModel):
    student_id: str
    student_name: str
    section: str
    subjects: list[DefaulterSubjectInfo]
    overall_percentage: Decimal


class DefaulterListResponse(BaseModel):
    threshold: Decimal
    total_defaulters: int
    barred: list[DefaulterRecord] = Field(default_factory=list)
    at_risk: list[DefaulterRecord] = Field(default_factory=list)


class EligibilityResult(BaseModel):
    student_id: str
    subject_id: int
    subject_code: str
    subject_name: str
    status: EligibilityStatus
    raw_percentage: Decimal
    effective_percentage: Decimal
    condonation_applied: bool = False
    shortfall_sessions: int = 0


class StudentEligibilityRow(BaseModel):
    student_id: str
    student_name: str
    subjects: list[EligibilityResult]
    overall_status: EligibilityStatus = EligibilityStatus.eligible


class ExamEligibilityResponse(BaseModel):
    department_code: str
    year: int
    section: str
    semester: int
    students: list[StudentEligibilityRow]


# Fix forward reference
ExamEligibilityResponse.model_rebuild()


# ═══════════════════════════════════════════════════════════════════════════════
#  OD Requests
# ═══════════════════════════════════════════════════════════════════════════════

class ODRequestCreate(BaseModel):
    student_id: str
    session_ids: list[UUID] = Field(..., min_length=1)
    reason: str = Field(..., min_length=10)
    event_name: Optional[str] = None
    event_type: Optional[ODEventType] = None


class ApprovalHistoryItem(BaseModel):
    step: str
    role_label: str
    status: str
    actor_id: Optional[str] = None
    timestamp: Optional[datetime] = None
    comment: Optional[str] = None


class ODRequestOut(BaseModel):
    id: int
    student_id: str
    session_ids: list[UUID]
    reason: str
    event_name: Optional[str] = None
    event_type: Optional[str] = None
    applied_on: Optional[datetime] = None
    faculty_approved_by: Optional[str] = None
    hod_approved_by: Optional[str] = None
    status: str = "pending"
    rejection_reason: Optional[str] = None
    supporting_doc_path: Optional[str] = None
    resolved_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    approval_history: list[ApprovalHistoryItem] = Field(default_factory=list)


class ODApprovalRequest(BaseModel):
    status: ODStatus
    rejection_reason: Optional[str] = None

    @model_validator(mode="after")
    def require_reason_on_reject(self) -> "ODApprovalRequest":
        if self.status == ODStatus.rejected and not self.rejection_reason:
            raise ValueError("rejection_reason required when rejecting")
        return self


# ═══════════════════════════════════════════════════════════════════════════════
#  Condonation Requests
# ═══════════════════════════════════════════════════════════════════════════════

class CondonationRequestCreate(BaseModel):
    student_id: str
    subject_id: int
    session_ids: Optional[list[UUID]] = None
    reason: str = Field(..., min_length=10)


class CondonationRequestOut(BaseModel):
    id: int
    student_id: str
    subject_id: int
    session_ids: Optional[list[UUID]] = None
    reason: str
    supporting_doc_path: Optional[str] = None
    applied_on: Optional[datetime] = None
    hod_id: Optional[str] = None
    hod_decision: str = "pending"
    hod_remarks: Optional[str] = None
    sessions_condoned: int = 0
    resolved_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    approval_history: list[ApprovalHistoryItem] = Field(default_factory=list)


class CondonationDecisionRequest(BaseModel):
    hod_decision: CondonationDecision
    hod_remarks: Optional[str] = None
    sessions_condoned: int = Field(0, ge=0)


# ═══════════════════════════════════════════════════════════════════════════════
#  Review Cycles
# ═══════════════════════════════════════════════════════════════════════════════

class ReviewCycleOut(BaseModel):
    id: int
    semester_start: date
    review_week: int
    review_date: date
    department_id: Optional[int] = None
    generated_at: Optional[datetime] = None
    report_path: Optional[str] = None
    notifications_sent: int = 0


# ═══════════════════════════════════════════════════════════════════════════════
#  Notification Log
# ═══════════════════════════════════════════════════════════════════════════════

class NotificationLogOut(BaseModel):
    id: int
    student_id: str
    guardian_id: Optional[int] = None
    notification_type: Optional[str] = None
    trigger_event: Optional[str] = None
    message_content: Optional[str] = None
    sent_at: Optional[datetime] = None
    delivery_status: str = "pending"
    provider_message_id: Optional[str] = None
    error_message: Optional[str] = None


# ═══════════════════════════════════════════════════════════════════════════════
#  MOOC / Swayam
# ═══════════════════════════════════════════════════════════════════════════════

class MOOCEnrollRequest(BaseModel):
    student_id: str
    course_name: str = Field(..., min_length=3)
    platform: MOOCPlatform
    course_code: Optional[str] = None
    credits: Optional[int] = Field(None, ge=1)
    enrollment_date: Optional[date] = None
    semester: Optional[int] = Field(None, ge=1, le=8)
    academic_year: Optional[str] = None


class MOOCCompleteRequest(BaseModel):
    completion_date: date


class MOOCEnrollmentOut(BaseModel):
    id: int
    student_id: str
    course_name: str
    platform: Optional[str] = None
    course_code: Optional[str] = None
    credits: Optional[int] = None
    enrollment_date: Optional[date] = None
    completion_date: Optional[date] = None
    completion_status: str = "enrolled"
    certificate_path: Optional[str] = None
    verified_by: Optional[str] = None
    verified_at: Optional[datetime] = None
    semester: Optional[int] = None
    academic_year: Optional[str] = None
    created_at: Optional[datetime] = None


class MOOCSummaryStudent(BaseModel):
    student_id: str
    student_name: str
    section: str
    enrollments: list[MOOCEnrollmentOut]
    total_credits_enrolled: int = 0
    total_credits_completed: int = 0


class MOOCSummaryResponse(BaseModel):
    department_code: str
    year: int
    semester: int
    students: list[MOOCSummaryStudent]
    total_students: int = 0
    students_met_9_credits: int = 0


# ═══════════════════════════════════════════════════════════════════════════════
#  Report params
# ═══════════════════════════════════════════════════════════════════════════════

class ReportParams(BaseModel):
    department_code: str
    year: int
    section: str
    semester: int
    from_date: Optional[date] = None
    to_date: Optional[date] = None
