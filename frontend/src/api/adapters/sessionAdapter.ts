import type { Session } from '@/types/api'
import {
  optionalNumber,
  optionalString,
  requiredEnum,
  requiredNumber,
  requiredString,
  toObject,
} from './utils'

export function adaptSession(raw: unknown, context = 'session'): Session {
  const data = toObject(raw, context)

  return {
    id: requiredString(data, 'id', context),
    room_id: requiredString(data, 'room_id', context),
    room_name: optionalString(data, 'room_name'),
    subject_code: requiredString(data, 'subject_code', context),
    subject_name: optionalString(data, 'subject_name'),
    section: requiredString(data, 'section', context),
    department: requiredString(data, 'department', context),
    year: requiredNumber(data, 'year', context),
    faculty_id: optionalString(data, 'faculty_id'),
    faculty_name: optionalString(data, 'faculty_name'),
    session_type: requiredEnum(data, 'session_type', ['L', 'T', 'P'], context),
    start_time: requiredString(data, 'start_time', context),
    end_time: optionalString(data, 'end_time') ?? null,
    status: requiredEnum(data, 'status', ['active', 'ended', 'scheduled'], context),
    attendance_count: optionalNumber(data, 'attendance_count'),
    total_students: optionalNumber(data, 'total_students'),
    timetable_slot_id: optionalString(data, 'timetable_slot_id'),
  }
}

export function adaptSessions(raw: unknown, context = 'sessions'): Session[] {
  if (!Array.isArray(raw)) {
    throw new Error(`${context}: expected an array response`)
  }
  return raw.map((entry, index) => adaptSession(entry, `${context}[${index}]`))
}
