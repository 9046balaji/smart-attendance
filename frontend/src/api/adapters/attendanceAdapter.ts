import { z } from 'zod';
import type {
  AttendanceAlert,
  AttendanceEvent,
  AttendanceSummaryRow,
  PaginatedResponse,
} from '@/types/api';

const AttendanceEventSchema = z.object({
  id: z.string(),
  student_id: z.string(),
  student_name: z.string().optional(),
  session_id: z.string(),
  room_id: z.string(),
  room_name: z.string().optional(),
  timestamp: z.string(),
  confidence: z.number(),
  status: z.enum(['present', 'absent', 'override', 'od_present', 'late']),
  source: z.string().or(z.object({ marked_via: z.string() }).transform(v => v.marked_via)).catch('manual').transform(v => v as AttendanceEvent['source']),
  override_reason: z.string().optional(),
});

const PaginatedAttendanceEventsSchema = z.object({
  items: z.array(AttendanceEventSchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
  total_pages: z.number(),
});

const AttendanceSummarySubjectSchema = z.object({
  subject_code: z.string(),
  subject_name: z.string(),
  session_type: z.enum(['L', 'T', 'P']),
  attended: z.number(),
  total: z.number(),
  percentage: z.number(),
  eligibility: z.enum(['eligible', 'conditional', 'barred']),
});

const AttendanceSummaryRowSchema = z.object({
  student_id: z.string(),
  student_name: z.string(),
  roll_number: z.string().optional(),
  subjects: z.array(AttendanceSummarySubjectSchema),
  overall_percentage: z.number(),
});

const AttendanceAlertSchema = z.object({
  student_id: z.string(),
  student_name: z.string(),
  roll_number: z.string().optional(),
  department: z.string(),
  year: z.number(),
  section: z.string(),
  subject_code: z.string(),
  subject_name: z.string(),
  attendance_rate: z.number(),
  eligible_status: z.enum(['eligible', 'conditional', 'barred']),
  threshold: z.record(z.any()), // Assuming threshold can be any object or specific type defined in AttendanceAlert
});

export function adaptAttendanceEvent(raw: unknown): AttendanceEvent {
  return AttendanceEventSchema.parse(raw);
}

export function adaptAttendanceEvents(raw: unknown): AttendanceEvent[] {
  return z.array(AttendanceEventSchema).parse(raw);
}

export function adaptPaginatedAttendanceEvents(raw: unknown): PaginatedResponse<AttendanceEvent> {
  return PaginatedAttendanceEventsSchema.parse(raw);
}

export function adaptAttendanceSummaryRow(raw: unknown): AttendanceSummaryRow {
  return AttendanceSummaryRowSchema.parse(raw);
}

export function adaptAttendanceSummaryRows(raw: unknown): AttendanceSummaryRow[] {
  return z.array(AttendanceSummaryRowSchema).parse(raw);
}

export function adaptAttendanceAlert(raw: unknown): AttendanceAlert {
  return AttendanceAlertSchema.parse(raw) as AttendanceAlert;
}

export function adaptAttendanceAlerts(raw: unknown): AttendanceAlert[] {
  return z.array(AttendanceAlertSchema).parse(raw) as AttendanceAlert[];
}
