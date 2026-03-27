import type { Session } from '@/types/api'
import {
  optionalNumber,
  optionalString,
  requiredString,
  toObject,
} from './utils'

export function adaptSession(raw: unknown, context = 'session'): Session {
  const data = toObject(raw, context)

  const startTime = optionalString(data, 'start_time') ?? optionalString(data, 'started_at')
  const endTime = optionalString(data, 'end_time') ?? optionalString(data, 'ended_at') ?? null

  const rawStatus = optionalString(data, 'status')
  const status: Session['status'] =
    rawStatus === 'active' || rawStatus === 'ended' || rawStatus === 'scheduled'
      ? rawStatus
      : endTime
        ? 'ended'
        : 'active'

  return {
    id: requiredString(data, 'id', context),
    room_id: requiredString(data, 'room_id', context),
    room_name: optionalString(data, 'room_name'),
    subject_code:
      optionalString(data, 'subject_code') ??
      optionalString(data, 'subject') ??
      'GENERAL',
    subject_name: optionalString(data, 'subject_name') ?? optionalString(data, 'subject'),
    section: optionalString(data, 'section') ?? 'NA',
    department: optionalString(data, 'department') ?? 'NA',
    year: optionalNumber(data, 'year') ?? 0,
    faculty_id: optionalString(data, 'faculty_id'),
    faculty_name: optionalString(data, 'faculty_name'),
    session_type:
      optionalString(data, 'session_type') === 'T' || optionalString(data, 'session_type') === 'P'
        ? (optionalString(data, 'session_type') as 'T' | 'P')
        : 'L',
    start_time: startTime ?? '',
    end_time: endTime,
    status,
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
