import type {
  PaginatedResponse,
  Student,
  StudentPortalAttendanceRow,
  StudentStats,
} from '@/types/api'
import {
  optionalBoolean,
  optionalNumber,
  optionalString,
  requiredArray,
  requiredNumber,
  requiredString,
  toObject,
} from './utils'

export interface StudentProfile {
  id: string
  name: string
  department?: string
  section?: string
  year?: number
  roll_number?: string
}

export interface StudentODRequest {
  id: string
  event_name: string
  status: 'pending' | 'approved' | 'rejected'
  requested_at: string
}

export interface StudentEligibility {
  overall_percentage: number
  overall_status: 'eligible' | 'conditional' | 'barred'
  subjects: StudentPortalAttendanceRow[]
}

export function adaptStudent(raw: unknown, context = 'student'): Student {
  const data = toObject(raw, context)

  return {
    id: requiredString(data, 'id', context),
    name: requiredString(data, 'name', context),
    roll_number: optionalString(data, 'roll_number'),
    department: requiredString(data, 'department', context),
    year: requiredNumber(data, 'year', context),
    section: requiredString(data, 'section', context),
    email: optionalString(data, 'email'),
    phone: optionalString(data, 'phone'),
    face_enrolled: optionalBoolean(data, 'face_enrolled') ?? false,
    face_enrolled_at: optionalString(data, 'face_enrolled_at'),
    face_images_count: optionalNumber(data, 'face_images_count') ?? 0,
    biometric_consent: optionalBoolean(data, 'biometric_consent') ?? false,
    dob: optionalString(data, 'dob'),
    student_portal_enabled: optionalBoolean(data, 'student_portal_enabled') ?? false,
    is_active: optionalBoolean(data, 'is_active') ?? true,
    created_at: requiredString(data, 'created_at', context),
  }
}

export function adaptPaginatedStudents(raw: unknown, context = 'students page'): PaginatedResponse<Student> {
  const data = toObject(raw, context)

  return {
    items: requiredArray(data, 'items', context).map((entry, index) =>
      adaptStudent(entry, `${context}.items[${index}]`)
    ),
    total: requiredNumber(data, 'total', context),
    page: requiredNumber(data, 'page', context),
    page_size: requiredNumber(data, 'page_size', context),
    total_pages: requiredNumber(data, 'total_pages', context),
  }
}

export function adaptStudentStats(raw: unknown, context = 'student stats'): StudentStats {
  const data = toObject(raw, context)

  return {
    total: requiredNumber(data, 'total', context),
    face_enrolled: requiredNumber(data, 'face_enrolled', context),
    pending_enrollment: requiredNumber(data, 'pending_enrollment', context),
    by_department: toObject(data.by_department, `${context}.by_department`) as Record<string, number>,
  }
}

export function adaptStudentProfile(raw: unknown, context = 'student profile'): StudentProfile {
  const data = toObject(raw, context)

  const id =
    optionalString(data, 'id') ??
    optionalString(data, 'student_id') ??
    requiredString(data, 'id', context)

  const name =
    optionalString(data, 'name') ??
    optionalString(data, 'full_name') ??
    optionalString(data, 'displayName') ??
    optionalString(data, 'username') ??
    'Student'

  return {
    id,
    name,
    department: optionalString(data, 'department'),
    section: optionalString(data, 'section'),
    year: optionalNumber(data, 'year'),
    roll_number: optionalString(data, 'roll_number') ?? optionalString(data, 'username'),
  }
}

export function adaptStudentPortalAttendanceRow(
  raw: unknown,
  context = 'student attendance row'
): StudentPortalAttendanceRow {
  const data = toObject(raw, context)

  return {
    subject_name: requiredString(data, 'subject_name', context),
    attended: requiredNumber(data, 'attended', context),
    total: requiredNumber(data, 'total', context),
    percentage: requiredNumber(data, 'percentage', context),
    eligibility: optionalString(data, 'eligibility') as StudentPortalAttendanceRow['eligibility'],
    lecture_count: optionalNumber(data, 'lecture_count'),
    lecture_attended: optionalNumber(data, 'lecture_attended'),
    tutorial_count: optionalNumber(data, 'tutorial_count'),
    tutorial_attended: optionalNumber(data, 'tutorial_attended'),
    practical_count: optionalNumber(data, 'practical_count'),
    practical_attended: optionalNumber(data, 'practical_attended'),
  }
}

export function adaptStudentPortalAttendanceRows(
  raw: unknown,
  context = 'student attendance rows'
): StudentPortalAttendanceRow[] {
  if (!Array.isArray(raw)) {
    throw new Error(`${context}: expected an array response`)
  }
  return raw.map((entry, index) => adaptStudentPortalAttendanceRow(entry, `${context}[${index}]`))
}

export function adaptStudentODRequest(raw: unknown, context = 'student od request'): StudentODRequest {
  const data = toObject(raw, context)
  const id = optionalString(data, 'id') ?? optionalString(data, 'request_id') ?? String(Math.random())
  const event_name = optionalString(data, 'event_name') ?? optionalString(data, 'title') ?? 'OD Request'
  const rawStatus = optionalString(data, 'status') ?? 'pending'
  const status: StudentODRequest['status'] =
    rawStatus === 'approved' || rawStatus === 'rejected' ? rawStatus : 'pending'
  return {
    id,
    event_name,
    status,
    requested_at: optionalString(data, 'requested_at') ?? optionalString(data, 'created_at') ?? '',
  }
}

export function adaptStudentODRequests(raw: unknown, context = 'student od requests'): StudentODRequest[] {
  if (!Array.isArray(raw)) {
    throw new Error(`${context}: expected an array response`)
  }
  return raw.map((entry, index) => adaptStudentODRequest(entry, `${context}[${index}]`))
}

export function adaptStudentEligibility(raw: unknown, context = 'student eligibility'): StudentEligibility {
  const data = toObject(raw, context)

  // subjects may be null early in the semester — treat as empty, not a crash
  const subjectsRaw = Array.isArray(data.subjects) ? data.subjects : []

  return {
    overall_percentage: optionalNumber(data, 'overall_percentage') ?? 0,
    overall_status: (() => {
      const s = optionalString(data, 'overall_status')
      if (s === 'eligible' || s === 'conditional' || s === 'barred') return s
      return 'eligible'
    })(),
    subjects: subjectsRaw.map((entry: unknown, index: number) =>
      adaptStudentPortalAttendanceRow(entry, `${context}.subjects[${index}]`)
    ),
  }
}
