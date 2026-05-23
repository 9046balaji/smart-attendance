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
