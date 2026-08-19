"""
Phase 2 — Pydantic v2 schemas for attendance recording, calculation,
OD/condonation, review cycles, MOOC tracking, and report endpoints.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

T = TypeVar("T")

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
    EDX = "edX"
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
    face_confidence: float | None = Field(None, ge=0.0, le=1.0)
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
    marked_by: str | None = None
    marked_at: datetime | None = None
    face_confidence: float | None = None
    marked_via: str | None = None
    is_overridden: bool = False
    override_reason: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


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
    from_date: date | None = None
    to_date: date | None = None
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


class StudentODRequestIn(BaseModel):
    event_name: str = Field(..., alias="eventName")
    event_date: date = Field(..., alias="eventDate")
    duration_days: int = Field(default=1, alias="duration", ge=1)
    reason: str

    model_config = {"populate_by_name": True}

class ODRequestCreate(BaseModel):
    student_id: str
    session_ids: list[UUID] = Field(..., min_length=1)
    reason: str = Field(..., min_length=10)
    event_name: str | None = None
    event_type: ODEventType | None = None


class ApprovalHistoryItem(BaseModel):
    step: str
    role_label: str
    status: str
    actor_id: str | None = None
    timestamp: datetime | None = None
    comment: str | None = None


class ODRequestOut(BaseModel):
    id: int
    student_id: str
    session_ids: list[UUID]
    reason: str
    event_name: str | None = None
    event_type: str | None = None
    applied_on: datetime | None = None
    faculty_approved_by: str | None = None
    hod_approved_by: str | None = None
    status: str = "pending"
    rejection_reason: str | None = None
    supporting_doc_path: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime | None = None
    approval_history: list[ApprovalHistoryItem] = Field(default_factory=list)


class ODApprovalRequest(BaseModel):
    status: ODStatus
    rejection_reason: str | None = None

    @model_validator(mode="after")
    def require_reason_on_reject(self) -> ODApprovalRequest:
        if self.status == ODStatus.rejected and not self.rejection_reason:
            raise ValueError("rejection_reason required when rejecting")
        return self


class ODReviewRequest(BaseModel):
    status: str  # 'approved' or 'rejected'
    review_note: str | None = None

    @model_validator(mode="after")
    def validate_and_require_reason(self) -> ODReviewRequest:
        if self.status not in ("approved", "rejected"):
            raise ValueError("status must be either 'approved' or 'rejected'")
        if self.status == "rejected" and not self.review_note:
            raise ValueError("review_note required when rejecting")
        return self


# ═══════════════════════════════════════════════════════════════════════════════
#  Condonation Requests
# ═══════════════════════════════════════════════════════════════════════════════


class CondonationRequestCreate(BaseModel):
    student_id: str
    subject_id: int
    session_ids: list[UUID] | None = None
    reason: str = Field(..., min_length=10)
    condonation_ground: Literal["ill-health", "social", "sports-cultural", "placement", "other"] = "other"


class CondonationRequestOut(BaseModel):
    id: int
    student_id: str
    subject_id: int
    session_ids: list[UUID] | None = None
    reason: str
    condonation_ground: str = "other"
    supporting_doc_path: str | None = None
    applied_on: datetime | None = None
    hod_id: str | None = None
    hod_decision: str = "pending"
    hod_remarks: str | None = None
    sessions_condoned: int = 0
    resolved_at: datetime | None = None
    created_at: datetime | None = None
    approval_history: list[ApprovalHistoryItem] = Field(default_factory=list)


class CondonationDecisionRequest(BaseModel):
    hod_decision: CondonationDecision
    hod_remarks: str | None = None
    sessions_condoned: int = Field(0, ge=0)


class CondonationReviewRequest(BaseModel):
    status: str  # 'approved' or 'rejected'
    hod_note: str | None = None

    @model_validator(mode="after")
    def validate_and_require_reason(self) -> CondonationReviewRequest:
        if self.status not in ("approved", "rejected"):
            raise ValueError("status must be either 'approved' or 'rejected'")
        if self.status == "rejected" and not self.hod_note:
            raise ValueError("hod_note required when rejecting")
        return self


# ═══════════════════════════════════════════════════════════════════════════════
#  Review Cycles
# ═══════════════════════════════════════════════════════════════════════════════


class ReviewCycleOut(BaseModel):
    id: int
    semester_start: date
    review_week: int
    review_date: date
    department_id: int | None = None
    generated_at: datetime | None = None
    report_path: str | None = None
    notifications_sent: int = 0


# ═══════════════════════════════════════════════════════════════════════════════
#  Notification Log
# ═══════════════════════════════════════════════════════════════════════════════


class NotificationLogOut(BaseModel):
    id: int
    student_id: str
    guardian_id: int | None = None
    notification_type: str | None = None
    trigger_event: str | None = None
    message_content: str | None = None
    sent_at: datetime | None = None
    delivery_status: str = "pending"
    provider_message_id: str | None = None
    error_message: str | None = None


class NotificationPaginatedResponse(BaseModel, Generic[T]):
    data: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int


class NotificationSendRequest(BaseModel):
    student_ids: list[str] | None = None
    department: str | None = None
    year: int | None = None
    section: str | None = None
    channel: str
    message_type: str
    subject: str | None = None
    message: str
    week: int | None = None


class SMSCreditsOut(BaseModel):
    credits: int



# ═══════════════════════════════════════════════════════════════════════════════
#  MOOC / Swayam
# ═══════════════════════════════════════════════════════════════════════════════


class MOOCEnrollRequest(BaseModel):
    student_id: str
    course_name: str = Field(..., min_length=3)
    platform: MOOCPlatform
    course_code: str | None = None
    credits: int | None = Field(None, ge=1)
    enrollment_date: date | None = None
    semester: int | None = Field(None, ge=1, le=8)
    academic_year: str | None = None


class MOOCCompleteRequest(BaseModel):
    completion_date: date


class MOOCEnrollmentOut(BaseModel):
    id: int
    student_id: str
    course_name: str
    platform: str | None = None
    course_code: str | None = None
    credits: int | None = None
    enrollment_date: date | None = None
    completion_date: date | None = None
    completion_status: str = "enrolled"
    certificate_path: str | None = None
    verified_by: str | None = None
    verified_at: datetime | None = None
    semester: int | None = None
    academic_year: str | None = None
    created_at: datetime | None = None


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
    from_date: date | None = None
    to_date: date | None = None


# ═══════════════════════════════════════════════════════════════════════════════
#  Mobile Bridge Features (Enrollment & Check-in)
# ═══════════════════════════════════════════════════════════════════════════════

class BleCheckInRequest(BaseModel):
    encrypted_token: str

class EnrollmentRequestPayload(BaseModel):
    rollNumber: str = Field(..., alias="roll_number")
    name: str
    branch: str
    year: str
    section: str
    mobileNumber: str | None = Field(None, alias="mobile_number")
    dateOfBirth: str | None = Field(None, alias="date_of_birth")

    model_config = {"populate_by_name": True}

class EnrollmentNotificationOut(BaseModel):
    id: str
    message: str
    timestamp: datetime
    isRead: bool = Field(..., alias="is_read")

    model_config = {"populate_by_name": True, "from_attributes": True}

class EnrollmentRequestOut(BaseModel):
    id: str
    rollNumber: str = Field(..., alias="roll_number")
    name: str
    branch: str
    year: str
    section: str
    mobileNumber: str | None = Field(None, alias="mobile_number")
    dateOfBirth: str | None = Field(None, alias="date_of_birth")
    status: str
    submittedAt: datetime | None = Field(None, alias="submitted_at")
    reviewedAt: datetime | None = Field(None, alias="reviewed_at")
    reviewComments: str | None = Field(None, alias="review_comments")
    createdAt: datetime = Field(..., alias="created_at")
    updatedAt: datetime = Field(..., alias="updated_at")
    notifications: list[EnrollmentNotificationOut] = Field(default_factory=list)

    model_config = {"populate_by_name": True, "from_attributes": True}

class BranchStat(BaseModel):
    branch: str
    count: int

class YearStat(BaseModel):
    year: str
    count: int

class StudentListItem(BaseModel):
    id: str
    name: str
    rollNumber: str = Field(..., alias="roll_number")
    branch: str
    year: str
    section: str
    status: str
    submittedAt: datetime | str | None = Field(None, alias="submitted_at")

    model_config = {"populate_by_name": True, "from_attributes": True}

class DashboardStatsOut(BaseModel):
    totalStudents: int = 0
    activeStudents: int = 0
    inactiveStudents: int = 0
    branches: list[BranchStat] = Field(default_factory=list)
    years: list[YearStat] = Field(default_factory=list)
    recentEnrollments: list[StudentListItem] = Field(default_factory=list)

    model_config = {"populate_by_name": True}

class PaginatedStudentListItemResponse(BaseModel):
    items: list[StudentListItem]
    total: int
    page: int
    pageSize: int = Field(..., alias="page_size")
    totalPages: int = Field(..., alias="total_pages")

    model_config = {"populate_by_name": True}
