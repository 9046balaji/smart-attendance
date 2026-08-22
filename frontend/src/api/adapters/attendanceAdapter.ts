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

// Backend legacy endpoint returns AttendanceSummaryResponse (object with .students array)
// where each student uses: id, name, subjects (dict), total_percentage
// This remaps that shape into the frontend AttendanceSummaryRow array format.
function remapBackendStudentToRow(raw: Record<string, unknown>): Record<string, unknown> {
  // If already in frontend format, return as-is
  if ('student_id' in raw) return raw;

  // Remap backend format: id -> student_id, name -> student_name, total_percentage -> overall_percentage
  const subjects = raw.subjects;
  let subjectsArray: Record<string, unknown>[] = [];
  if (subjects && typeof subjects === 'object' && !Array.isArray(subjects)) {
    // subjects is a dict: { 'CS601': { attended, conducted, percentage }, ... }
    subjectsArray = Object.entries(subjects as Record<string, Record<string, unknown>>).map(
      ([code, sa]) => ({
        subject_code: code,
        subject_name: code,
        session_type: 'L',
        attended: Number((sa as Record<string, unknown>).attended ?? 0),
        total: Number((sa as Record<string, unknown>).conducted ?? 0),
        percentage: Number((sa as Record<string, unknown>).percentage ?? 0),
        eligibility:
          Number((sa as Record<string, unknown>).percentage ?? 0) < 65
            ? 'barred'
            : Number((sa as Record<string, unknown>).percentage ?? 0) < 75
            ? 'conditional'
            : 'eligible',
      })
    );
  } else if (Array.isArray(subjects)) {
    subjectsArray = subjects as Record<string, unknown>[];
  }

  return {
    student_id: String(raw.id ?? raw.student_id ?? ''),
    student_name: String(raw.name ?? raw.student_name ?? ''),
    roll_number: raw.roll_number as string | undefined,
    subjects: subjectsArray,
    overall_percentage: Number(raw.total_percentage ?? raw.overall_percentage ?? 0),
  };
}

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
  // Handle backend object shape: { department, year, section, students: [...], ... }
  let rowsRaw: unknown = raw;
  if (raw && typeof raw === 'object' && !Array.isArray(raw)) {
    const obj = raw as Record<string, unknown>;
    if (Array.isArray(obj.students)) {
      rowsRaw = obj.students;
    } else if (Array.isArray(obj.items)) {
      rowsRaw = obj.items;
    }
  }
  // Remap each row from backend field names to frontend field names
  const remapped = Array.isArray(rowsRaw)
    ? (rowsRaw as Record<string, unknown>[]).map(remapBackendStudentToRow)
    : [];
  return z.array(AttendanceSummaryRowSchema).catch([]).parse(remapped);
}

export function adaptAttendanceAlert(raw: unknown): AttendanceAlert {
  return AttendanceAlertSchema.parse(raw) as AttendanceAlert;
}

export function adaptAttendanceAlerts(raw: unknown): AttendanceAlert[] {
  return z.array(AttendanceAlertSchema).catch([]).parse(raw) as AttendanceAlert[];
}
