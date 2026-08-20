import { z } from 'zod';
import type {
  PaginatedResponse,
  Student,
  StudentPortalAttendanceRow,
  StudentStats,
} from '@/types/api';

export interface StudentProfile {
  id: string;
  name: string;
  department?: string;
  section?: string;
  year?: number;
  roll_number?: string;
}

export interface StudentODRequest {
  id: string;
  event_name: string;
  status: 'pending' | 'approved' | 'rejected';
  requested_at: string;
  event_date?: string;
  reason?: string;
  duration?: string;
}

export interface StudentEligibility {
  overall_percentage: number;
  overall_status: 'eligible' | 'conditional' | 'barred';
  subjects: StudentPortalAttendanceRow[];
}

const StudentSchema = z.object({
  id: z.string(),
  name: z.string(),
  roll_number: z.string().optional(),
  department: z.string(),
  year: z.number(),
  section: z.string(),
  email: z.string().optional().nullable().transform(v => v || undefined),
  phone: z.string().optional().nullable().transform(v => v || undefined),
  face_enrolled: z.boolean().optional().default(false),
  face_enrolled_at: z.string().optional().nullable().transform(v => v || undefined),
  face_images_count: z.number().optional().default(0),
  biometric_consent: z.boolean().optional().default(false),
  dob: z.string().optional().nullable().transform(v => v || undefined),
  student_portal_enabled: z.boolean().optional().default(false),
  is_active: z.boolean().optional().default(true),
  created_at: z.string(),
});

const PaginatedStudentsSchema = z.object({
  items: z.array(StudentSchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
  total_pages: z.number(),
});

const StudentStatsSchema = z.object({
  total: z.number(),
  face_enrolled: z.number(),
  pending_enrollment: z.number(),
  by_department: z.record(z.string(), z.number()),
});

const StudentProfileSchema = z.object({
  id: z.string().or(z.object({ id: z.string() }).transform(v => v.id)).or(z.object({ student_id: z.string() }).transform(v => v.student_id)),
  name: z.string().or(z.object({ name: z.string() }).transform(v => v.name)).or(z.object({ full_name: z.string() }).transform(v => v.full_name)).or(z.object({ displayName: z.string() }).transform(v => v.displayName)).or(z.object({ username: z.string() }).transform(v => v.username)).catch('Student'),
  department: z.string().optional(),
  section: z.string().optional(),
  year: z.number().optional(),
  roll_number: z.string().or(z.object({ username: z.string() }).transform(v => v.username)).optional(),
});

/** JSON numbers may be Infinity; z.number() accepts Infinity and breaks charting libs. */
const portalNonNegFinite = z.coerce.number().finite().nonnegative().catch(0)

const StudentPortalAttendanceRowSchema = z.object({
  subject_name: z.string(),
  attended: portalNonNegFinite,
  total: portalNonNegFinite,
  percentage: portalNonNegFinite,
  eligibility: z.enum(['eligible', 'conditional', 'barred']).optional().nullable().transform(v => v || undefined),
  lecture_count: z.number().finite().nonnegative().optional().nullable().transform(v => (v === null || v === undefined || !Number.isFinite(v) ? undefined : v)),
  lecture_attended: z.number().finite().nonnegative().optional().nullable().transform(v => (v === null || v === undefined || !Number.isFinite(v) ? undefined : v)),
  tutorial_count: z.number().finite().nonnegative().optional().nullable().transform(v => (v === null || v === undefined || !Number.isFinite(v) ? undefined : v)),
  tutorial_attended: z.number().finite().nonnegative().optional().nullable().transform(v => (v === null || v === undefined || !Number.isFinite(v) ? undefined : v)),
  practical_count: z.number().finite().nonnegative().optional().nullable().transform(v => (v === null || v === undefined || !Number.isFinite(v) ? undefined : v)),
  practical_attended: z.number().finite().nonnegative().optional().nullable().transform(v => (v === null || v === undefined || !Number.isFinite(v) ? undefined : v)),
});

const StudentODRequestSchema = z.object({
  id: z.string().or(z.object({ id: z.string() }).transform(v => v.id)).or(z.object({ request_id: z.string() }).transform(v => v.request_id)).catch(() => String(Math.random())),
  event_name: z.string().or(z.object({ event_name: z.string() }).transform(v => v.event_name)).or(z.object({ title: z.string() }).transform(v => v.title)).catch('OD Request'),
  status: z.enum(['pending', 'approved', 'rejected']).catch('pending'),
  requested_at: z.string().or(z.object({ requested_at: z.string() }).transform(v => v.requested_at)).or(z.object({ created_at: z.string() }).transform(v => v.created_at)).catch(''),
});

const StudentEligibilitySchema = z.object({
  overall_percentage: portalNonNegFinite.optional().default(0),
  overall_status: z.enum(['eligible', 'conditional', 'barred']).catch('eligible'),
  subjects: z.array(StudentPortalAttendanceRowSchema).catch([]).default([]),
});

export function adaptStudent(raw: unknown): Student {
  return StudentSchema.parse(raw);
}

export function adaptPaginatedStudents(raw: unknown): PaginatedResponse<Student> {
  if (Array.isArray(raw)) {
    const items = z.array(StudentSchema).catch([]).parse(raw);
    return {
      items,
      total: items.length,
      page: 1,
      page_size: Math.max(items.length, 10),
      total_pages: 1,
    };
  }
  return PaginatedStudentsSchema.parse(raw);
}

export function adaptStudentStats(raw: unknown): StudentStats {
  return StudentStatsSchema.parse(raw);
}

export function adaptStudentProfile(raw: unknown): StudentProfile {
  return StudentProfileSchema.parse(raw);
}

export function adaptStudentPortalAttendanceRow(raw: unknown): StudentPortalAttendanceRow {
  return StudentPortalAttendanceRowSchema.parse(raw);
}

export function adaptStudentPortalAttendanceRows(raw: unknown): StudentPortalAttendanceRow[] {
  return z.array(StudentPortalAttendanceRowSchema).parse(raw);
}

export function adaptStudentODRequest(raw: unknown): StudentODRequest {
  return StudentODRequestSchema.parse(raw);
}

export function adaptStudentODRequests(raw: unknown): StudentODRequest[] {
  return z.array(StudentODRequestSchema).parse(raw);
}

export function adaptStudentEligibility(raw: unknown): StudentEligibility {
  return StudentEligibilitySchema.parse(raw);
}

// ── Phase 3 Extended Student Adapters ──────────────────────────────────────────

export interface StudentInternalMarks {
  subject_code: string;
  subject_name: string;
  semester: string;
  mid1: number;
  mid2: number;
  assignment: number;
  attendance: number;
  total_obtained: number;
  total_max: number;
}

export interface StudentSemesterSubject {
  subject_code: string;
  subject_name: string;
  grade: string;
  credits: number;
  grade_points: number;
}

export interface StudentSemesterResult {
  semester: string;
  sgpa: number;
  cgpa: number;
  subjects: StudentSemesterSubject[];
}

export interface StudentBacklog {
  id?: number;
  subject_code: string;
  subject_name: string;
  semester_failed: string;
  attempts: number;
  next_exam_window: string;
  status: string;
}

export interface StudentMentor {
  mentor_name: string;
  mentor_email: string;
  mentor_phone: string;
  office_hours: string;
  department: string;
  designation: string;
}

export interface ExamTimetableSlot {
  subject_code: string;
  subject_name: string;
  exam_date: string;
  exam_time: string;
  room_no: string;
  seat_no: string;
}

export interface StudentHallTicket {
  student_id: string;
  student_name: string;
  roll_number: string;
  department: string;
  semester: string;
  exam_center: string;
  hall_ticket_number: string;
  overall_attendance_pct: number;
  condonation_status: string;
  barcode: string;
  timetable: ExamTimetableSlot[];
}

export interface FeeLedgerEntry {
  id?: number;
  receipt_no: string;
  payment_date: string;
  amount: number;
  payment_mode: string;
  status: string;
}

export interface StudentFeeDues {
  tuition_fee: number;
  exam_fee: number;
  other_fee: number;
  total_fee: number;
  paid_amount: number;
  due_amount: number;
  status: string;
  payment_history: FeeLedgerEntry[];
}

export interface StudentCircular {
  id: number;
  title: string;
  description: string;
  publish_date: string;
  category: string;
}

export interface StudentMOOC {
  id: string | number;
  platform: string;
  course_name: string;
  course_code?: string;
  completion_status: 'enrolled' | 'in_progress' | 'completed';
  certificate_url?: string;
  credits_eligible?: number;
}

export interface StudentChatResponse {
  query: string;
  answer: string;
  pii_flagged?: boolean;
}

const StudentInternalMarksSchema = z.object({
  subject_code: z.string().catch('SUB101'),
  subject_name: z.string().catch('Subject'),
  semester: z.string().catch('Sem 1'),
  mid1: portalNonNegFinite,
  mid2: portalNonNegFinite,
  assignment: portalNonNegFinite,
  attendance: portalNonNegFinite,
  total_obtained: portalNonNegFinite,
  total_max: portalNonNegFinite.default(30),
});

const StudentSemesterSubjectSchema = z.object({
  subject_code: z.string().catch('SUB'),
  subject_name: z.string().catch('Subject'),
  grade: z.string().catch('A'),
  credits: portalNonNegFinite.default(3),
  grade_points: portalNonNegFinite.default(8),
});

const StudentSemesterResultSchema = z.object({
  semester: z.string().catch('Semester'),
  sgpa: portalNonNegFinite,
  cgpa: portalNonNegFinite,
  subjects: z.array(StudentSemesterSubjectSchema).catch([]).default([]),
});

const StudentBacklogSchema = z.object({
  id: z.number().optional(),
  subject_code: z.string().catch(''),
  subject_name: z.string().catch(''),
  semester_failed: z.string().catch(''),
  attempts: portalNonNegFinite.default(1),
  next_exam_window: z.string().catch('Next Exam'),
  status: z.string().catch('PENDING_REAPPEARANCE'),
});

const StudentMentorSchema = z.object({
  mentor_name: z.string().catch('Faculty Mentor'),
  mentor_email: z.string().catch('mentor@institution.edu'),
  mentor_phone: z.string().catch('+91 9876543210'),
  office_hours: z.string().catch('Mon - Fri 3:00 PM - 5:00 PM'),
  department: z.string().catch('Computer Science & Engineering'),
  designation: z.string().catch('Assistant Professor'),
});

const ExamTimetableSlotSchema = z.object({
  subject_code: z.string().catch(''),
  subject_name: z.string().catch(''),
  exam_date: z.string().catch(''),
  exam_time: z.string().catch('09:30 AM - 12:30 PM'),
  room_no: z.string().catch('A-101'),
  seat_no: z.string().catch('S-01'),
});

const StudentHallTicketSchema = z.object({
  student_id: z.string().catch(''),
  student_name: z.string().catch(''),
  roll_number: z.string().catch(''),
  department: z.string().catch('CSE'),
  semester: z.string().catch('VI'),
  exam_center: z.string().catch('Main Campus Block A'),
  hall_ticket_number: z.string().catch('HT-2026-001'),
  overall_attendance_pct: portalNonNegFinite,
  condonation_status: z.string().catch('ELIGIBLE'),
  barcode: z.string().catch('||||||||||||||||||'),
  timetable: z.array(ExamTimetableSlotSchema).catch([]).default([]),
});

const FeeLedgerEntrySchema = z.object({
  id: z.number().optional(),
  receipt_no: z.string().catch('REC-000'),
  payment_date: z.string().catch(''),
  amount: portalNonNegFinite,
  payment_mode: z.string().catch('UPI'),
  status: z.string().catch('SUCCESS'),
});

const StudentFeeDuesSchema = z.object({
  tuition_fee: portalNonNegFinite,
  exam_fee: portalNonNegFinite,
  other_fee: portalNonNegFinite,
  total_fee: portalNonNegFinite,
  paid_amount: portalNonNegFinite,
  due_amount: portalNonNegFinite,
  status: z.string().catch('NO_DUES'),
  payment_history: z.array(FeeLedgerEntrySchema).catch([]).default([]),
});

const StudentCircularSchema = z.object({
  id: z.number().catch(1),
  title: z.string().catch('Notice'),
  description: z.string().catch(''),
  publish_date: z.string().catch(''),
  category: z.string().catch('General'),
});

const StudentMOOCSchema = z.object({
  id: z.union([z.string(), z.number()]).catch('1'),
  platform: z.string().catch('NPTEL'),
  course_name: z.string().catch('Course'),
  course_code: z.string().optional(),
  completion_status: z.enum(['enrolled', 'in_progress', 'completed']).catch('enrolled'),
  certificate_url: z.string().optional(),
  credits_eligible: portalNonNegFinite.optional(),
});

const StudentChatResponseSchema = z.object({
  query: z.string(),
  answer: z.string(),
  pii_flagged: z.boolean().optional().default(false),
});

export function adaptStudentInternalMarks(raw: unknown): StudentInternalMarks[] {
  return z.array(StudentInternalMarksSchema).parse(raw);
}

export function adaptStudentSemesterResults(raw: unknown): StudentSemesterResult[] {
  return z.array(StudentSemesterResultSchema).parse(raw);
}

export function adaptStudentBacklogs(raw: unknown): StudentBacklog[] {
  return z.array(StudentBacklogSchema).parse(raw);
}

export function adaptStudentMentor(raw: unknown): StudentMentor {
  return StudentMentorSchema.parse(raw);
}

export function adaptStudentHallTicket(raw: unknown): StudentHallTicket {
  return StudentHallTicketSchema.parse(raw);
}

export function adaptStudentFeeDues(raw: unknown): StudentFeeDues {
  return StudentFeeDuesSchema.parse(raw);
}

export function adaptStudentCirculars(raw: unknown): StudentCircular[] {
  return z.array(StudentCircularSchema).parse(raw);
}

export function adaptStudentMOOCs(raw: unknown): StudentMOOC[] {
  return z.array(StudentMOOCSchema).parse(raw);
}

export function adaptStudentChatResponse(raw: unknown): StudentChatResponse {
  return StudentChatResponseSchema.parse(raw);
}

