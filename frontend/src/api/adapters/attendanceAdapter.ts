import type {
  AttendanceAlert,
  AttendanceEvent,
  AttendanceSummaryRow,
  PaginatedResponse,
} from '@/types/api'
import {
  optionalNumber,
  optionalString,
  requiredArray,
  requiredEnum,
  requiredNumber,
  requiredString,
  toObject,
} from './utils'

const ATTENDANCE_STATUS = ['present', 'absent', 'override', 'od_present', 'late'] as const

export function adaptAttendanceEvent(raw: unknown, context = 'attendance event'): AttendanceEvent {
  const data = toObject(raw, context)

  return {
    id: requiredString(data, 'id', context),
    student_id: requiredString(data, 'student_id', context),
    student_name: optionalString(data, 'student_name'),
    session_id: requiredString(data, 'session_id', context),
    room_id: requiredString(data, 'room_id', context),
    room_name: optionalString(data, 'room_name'),
    timestamp: requiredString(data, 'timestamp', context),
    confidence: optionalNumber(data, 'confidence') ?? requiredNumber(data, 'confidence', context),
    status: requiredEnum(data, 'status', ATTENDANCE_STATUS, context),
    source: (optionalString(data, 'source') as AttendanceEvent['source']) ??
            (optionalString(data, 'marked_via') as AttendanceEvent['source']) ?? 'manual',
    override_reason: optionalString(data, 'override_reason'),
  }
}

export function adaptAttendanceEvents(raw: unknown, context = 'attendance events'): AttendanceEvent[] {
  if (!Array.isArray(raw)) {
    throw new Error(`${context}: expected an array response`)
  }
  return raw.map((entry, index) => adaptAttendanceEvent(entry, `${context}[${index}]`))
}

export function adaptPaginatedAttendanceEvents(
  raw: unknown,
  context = 'attendance events page'
): PaginatedResponse<AttendanceEvent> {
  const data = toObject(raw, context)

  return {
    items: requiredArray(data, 'items', context).map((entry, index) =>
      adaptAttendanceEvent(entry, `${context}.items[${index}]`)
    ),
    total: requiredNumber(data, 'total', context),
    page: requiredNumber(data, 'page', context),
    page_size: requiredNumber(data, 'page_size', context),
    total_pages: requiredNumber(data, 'total_pages', context),
  }
}

export function adaptAttendanceSummaryRow(raw: unknown, context = 'attendance summary row'): AttendanceSummaryRow {
  const data = toObject(raw, context)
  const subjects = requiredArray(data, 'subjects', context).map((subjectRaw, index) => {
    const subject = toObject(subjectRaw, `${context}.subjects[${index}]`)
    return {
      subject_code: requiredString(subject, 'subject_code', `${context}.subjects[${index}]`),
      subject_name: requiredString(subject, 'subject_name', `${context}.subjects[${index}]`),
      session_type: requiredEnum(subject, 'session_type', ['L', 'T', 'P'], `${context}.subjects[${index}]`),
      attended: requiredNumber(subject, 'attended', `${context}.subjects[${index}]`),
      total: requiredNumber(subject, 'total', `${context}.subjects[${index}]`),
      percentage: requiredNumber(subject, 'percentage', `${context}.subjects[${index}]`),
      eligibility: requiredEnum(
        subject,
        'eligibility',
        ['eligible', 'conditional', 'barred'],
        `${context}.subjects[${index}]`
      ),
    }
  })

  return {
    student_id: requiredString(data, 'student_id', context),
    student_name: requiredString(data, 'student_name', context),
    roll_number: optionalString(data, 'roll_number'),
    subjects,
    overall_percentage: requiredNumber(data, 'overall_percentage', context),
  }
}

export function adaptAttendanceSummaryRows(raw: unknown, context = 'attendance summary'): AttendanceSummaryRow[] {
  if (!Array.isArray(raw)) {
    throw new Error(`${context}: expected an array response`)
  }
  return raw.map((entry, index) => adaptAttendanceSummaryRow(entry, `${context}[${index}]`))
}

export function adaptAttendanceAlert(raw: unknown, context = 'attendance alert'): AttendanceAlert {
  const data = toObject(raw, context)

  return {
    student_id: requiredString(data, 'student_id', context),
    student_name: requiredString(data, 'student_name', context),
    roll_number: optionalString(data, 'roll_number'),
    department: requiredString(data, 'department', context),
    year: requiredNumber(data, 'year', context),
    section: requiredString(data, 'section', context),
    subject_code: requiredString(data, 'subject_code', context),
    subject_name: requiredString(data, 'subject_name', context),
    attendance_rate: requiredNumber(data, 'attendance_rate', context),
    eligible_status: requiredEnum(data, 'eligible_status', ['eligible', 'conditional', 'barred'], context),
    threshold: toObject(data.threshold, `${context}.threshold`) as AttendanceAlert['threshold'],
  }
}

export function adaptAttendanceAlerts(raw: unknown, context = 'attendance alerts'): AttendanceAlert[] {
  if (!Array.isArray(raw)) {
    throw new Error(`${context}: expected an array response`)
  }
  return raw.map((entry, index) => adaptAttendanceAlert(entry, `${context}[${index}]`))
}
