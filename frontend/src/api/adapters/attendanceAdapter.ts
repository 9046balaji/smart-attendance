import { z } from 'zod';
import type {
  AttendanceAlert,
  AttendanceEvent,
  AttendanceSummaryRow,
  PaginatedResponse,
} from '@/types/api';

const AttendanceEventSchema = z.object({
  id: z.string().catch(() => String(Math.random())),
  student_id: z.string().catch(''),
  student_name: z.string().optional(),
  session_id: z.string().catch(''),
  room_id: z.string().catch(''),
  room_name: z.string().optional(),
  timestamp: z.string().catch(''),
  confidence: z.number().catch(1.0),
  status: z.enum(['present', 'absent', 'override', 'od_present', 'late']).catch('present'),
  source: z.string().or(z.object({ marked_via: z.string() }).transform(v => v.marked_via)).catch('manual').transform(v => v as AttendanceEvent['source']),
  override_reason: z.string().optional(),
});

const PaginatedAttendanceEventsSchema = z.object({
  items: z.array(AttendanceEventSchema).catch([]),
  total: z.number().catch(0),
  page: z.number().catch(1),
  page_size: z.number().catch(10),
  total_pages: z.number().catch(1),
});

const AttendanceSummarySubjectSchema = z.object({
  subject_code: z.string().catch(''),
  subject_name: z.string().catch(''),
  session_type: z.string().transform(v => v.toUpperCase()).pipe(z.enum(['L', 'T', 'P'])).catch('L'),
  attended: z.number().catch(0),
  total: z.number().catch(0),
  percentage: z.number().catch(0),
  eligibility: z.enum(['eligible', 'conditional', 'barred']).catch('eligible'),
});

const AttendanceSummaryRowSchema = z.object({
  student_id: z.string().catch(''),
  student_name: z.string().catch(''),
  roll_number: z.string().optional(),
  subjects: z.array(AttendanceSummarySubjectSchema).catch([]),
  overall_percentage: z.number().catch(0),
});

const AttendanceAlertSchema = z.object({
  student_id: z.string().catch(''),
  student_name: z.string().catch(''),
  roll_number: z.string().optional(),
  department: z.string().catch(''),
  year: z.number().catch(1),
  section: z.string().catch(''),
  subject_code: z.string().catch(''),
  subject_name: z.string().catch(''),
  attendance_rate: z.number().catch(0),
  eligible_status: z.enum(['eligible', 'conditional', 'barred']).catch('eligible'),
  threshold: z.record(z.any()).catch({}),
});

export function adaptAttendanceEvent(raw: unknown): AttendanceEvent {
  return AttendanceEventSchema.parse(raw);
}

export function adaptAttendanceEvents(raw: unknown): AttendanceEvent[] {
  return z.array(AttendanceEventSchema).catch([]).parse(raw);
}

export function adaptPaginatedAttendanceEvents(raw: unknown): PaginatedResponse<AttendanceEvent> {
  return PaginatedAttendanceEventsSchema.parse(raw);
}

export function adaptAttendanceSummaryRow(raw: unknown): AttendanceSummaryRow {
  return AttendanceSummaryRowSchema.parse(raw);
}

export function adaptAttendanceSummaryRows(raw: unknown): AttendanceSummaryRow[] {
  return z.array(AttendanceSummaryRowSchema).catch([]).parse(raw);
}

export function adaptAttendanceAlert(raw: unknown): AttendanceAlert {
  return AttendanceAlertSchema.parse(raw) as AttendanceAlert;
}

export function adaptAttendanceAlerts(raw: unknown): AttendanceAlert[] {
  return z.array(AttendanceAlertSchema).catch([]).parse(raw) as AttendanceAlert[];
}
