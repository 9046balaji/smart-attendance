export type Role = 'superadmin' | 'admin' | 'faculty' | 'viewer' | 'student'

export interface User {
  id: string
  username: string
  email?: string
  displayName: string
  role: Role
  is_active: boolean
  department?: string
  permissions?: string[]
  avatar?: string
}

export interface AuthUser {
  id: string
  username: string
  email?: string
  displayName: string
  role: Role
  is_active: boolean
  department?: string
  permissions?: string[]
}

export interface StaffMeResponse {
  id?: string | number
  username?: string
  email?: string
  full_name?: string
  name?: string
  role?: Role
  is_active?: boolean
  department?: string
  permissions?: string[]
}

export interface StudentMeResponse {
  id?: string | number
  username?: string
  email?: string
  full_name?: string
  name?: string
  role?: Role
  is_active?: boolean
  department?: string
  permissions?: string[]
  student_id?: string
}

export interface StaffUserResponse {
  id?: string | number
  username?: string
  email?: string
  full_name?: string
  name?: string
  role?: Role
  is_active?: boolean
  department?: string
  permissions?: string[]
}

export interface AuthResponse {
  access_token: string
  token_type: string
  user: User
}

export interface LoginCredentials {
  username: string
  password: string
}

export interface DashboardStats {
  present_today: number
  total_students: number
  events_today: number
  active_sessions: number
  online_devices: number
  total_devices: number
  offline_alerts: number
}

export interface AttendanceEvent {
  id: string
  student_id: string
  student_name?: string
  session_id: string
  room_id: string
  room_name?: string
  timestamp: string
  confidence: number
  status: 'present' | 'absent' | 'override' | 'od_present' | 'late'
  source: 'face_recognition' | 'manual' | 'override' | 'od'
  override_reason?: string
}

export interface Session {
  id: string
  room_id: string
  room_name?: string
  subject_code: string
  subject_name?: string
  section: string
  department: string
  year: number
  faculty_id?: string
  faculty_name?: string
  substitute_faculty_id?: string | null
  substitute_faculty_name?: string | null
  substitute_reason?: string | null
  session_type: 'L' | 'T' | 'P'
  start_time: string
  end_time?: string | null
  status: 'active' | 'ended' | 'scheduled'
  attendance_count?: number
  total_students?: number
  timetable_slot_id?: string
}

export interface Student {
  id: string
  student_id?: string
  name: string
  roll_number?: string
  department: string
  year: number
  section: string
  email?: string
  phone?: string
  face_enrolled: boolean
  face_enrolled_at?: string
  face_images_count: number
  biometric_consent: boolean
  dob?: string
  student_portal_enabled: boolean
  is_active: boolean
  created_at: string
}

export interface StudentStats {
  total: number
  face_enrolled: number
  pending_enrollment: number
  by_department: Record<string, number>
}

export interface Device {
  id: string
  device_id: string
  room_id: string
  room_name?: string
  device_name: string
  status: 'online' | 'offline'
  last_seen: string
  events_today?: number
  software_version?: string
  ip_address?: string
}

export interface TimetableSlot {
  id: string
  day_of_week: 1 | 2 | 3 | 4 | 5 | 6 | 7
  period_number: number
  start_time: string
  end_time: string
  subject_code: string
  subject_name?: string
  faculty_id?: string
  faculty_name?: string
  room_id: string
  room_name?: string
  section: string
  department: string
  year: number
  session_type: 'L' | 'T' | 'P'
  is_lab: boolean
}

export interface AttendanceSummaryRow {
  student_id: string
  student_name: string
  roll_number?: string
  subjects: Array<{
    subject_code: string
    subject_name: string
    session_type: 'L' | 'T' | 'P'
    attended: number
    total: number
    percentage: number
    eligibility: 'eligible' | 'conditional' | 'barred'
  }>
  overall_percentage: number
}

export interface StudentPortalAttendanceRow {
  subject_name: string
  attended: number
  total: number
  percentage: number
  eligibility?: 'eligible' | 'conditional' | 'barred'
  lecture_count?: number
  lecture_attended?: number
  tutorial_count?: number
  tutorial_attended?: number
  practical_count?: number
  practical_attended?: number
}

export interface AttendanceAlert {
  student_id: string
  student_name: string
  roll_number?: string
  department: string
  year: number
  section: string
  subject_code: string
  subject_name: string
  attendance_rate: number
  eligible_status: 'eligible' | 'conditional' | 'barred'
  threshold: typeof ATTENDANCE_THRESHOLDS
}

export interface AttendanceFilter {
  date?: string
  department?: string
  year?: number
  section?: string
  subject?: string
  room?: string
  status?: 'present' | 'absent' | 'late' | 'all'
}

export interface SessionFilter {
  status?: 'active' | 'ended' | 'scheduled'
  department?: string
  year?: number
  section?: string
  subject?: string
  date?: string
}

export interface ReviewCycle {
  id: number
  week_number: number
  start_date: string
  end_date: string
  status: 'active' | 'completed'
  reviewed_by?: string
  reviewed_at?: string
}

export interface ApprovalHistoryItem {
  step: string
  role_label: string
  status: 'pending' | 'complete' | 'rejected' | string
  actor_id?: string
  timestamp?: string
  comment?: string
}

export interface ODRequest {
  id: string
  student_id: string
  student_name?: string
  department?: string
  year?: number
  section?: string
  reason: string
  event_type?: 'college_event' | 'external_event' | 'medical' | 'other' | string
  event_name?: string
  event_dates?: string[]
  session_ids?: string[]
  supporting_document?: string
  supporting_doc_path?: string
  applied_on?: string
  created_at?: string
  requested_by?: string
  requested_at?: string
  status: 'pending' | 'faculty_approved' | 'hod_approved' | 'approved' | 'rejected'
  faculty_approved_by?: string
  hod_approved_by?: string
  reviewed_by?: string
  reviewed_at?: string
  review_note?: string
  college_approval?: string
  rejection_reason?: string
  resolved_at?: string
  approval_history?: ApprovalHistoryItem[]
}

export interface CondonationRequest {
  id: string
  student_id: string
  student_name?: string
  roll_number?: string
  department?: string
  year?: number
  section?: string
  subject_id?: number
  subject_code?: string
  subject_name?: string
  attendance_rate?: number
  required_rate?: number
  reason: string
  supporting_doc_path?: string
  applied_on?: string
  created_at?: string
  hod_id?: string
  hod_decision?: 'pending' | 'approved' | 'rejected'
  hod_remarks?: string
  sessions_condoned?: number
  resolved_at?: string
  reviewed_by?: string
  reviewed_at?: string
  review_note?: string
  status?: 'pending' | 'approved' | 'rejected' | 'hod_approved' | 'vc_approved' | 'vc_rejected'
  approval_history?: ApprovalHistoryItem[]
  condonation_ground?: CondonationGround | string
  vc_decision?: 'approved' | 'rejected' | null
  vc_remarks?: string | null
  vc_decided_by?: string | null
  vc_decided_at?: string | null
}

export interface Holiday {
  id: string
  name: string
  date: string
  type: 'college' | 'government' | 'regional'
  description?: string
  academic_year: string
}

export interface AuditLog {
  id: string
  timestamp: string
  user_id: string
  user_name: string
  action: string
  resource: string
  ip_address?: string
  details: Record<string, unknown>
}

export interface NotificationLog {
  id: string
  sent_at: string
  recipient: string
  type: 'sms' | 'email' | 'portal'
  message: string
  status: 'success' | 'failed'
  provider_response?: string
  sms_credits_used?: number
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface AnalyticsTrend {
  date: string
  present: number
  absent: number
  total_sessions: number
  avg_attendance: number
}

export interface DayOfWeekStats {
  day_of_week: 1 | 2 | 3 | 4 | 5 | 6 | 7
  day_name: string
  attendance: number
  sessions: number
}

export interface PeriodAnalysis {
  period_number: number
  start_time: string
  end_time: string
  attendance: number
  attendance_rate: number
  sessions: number
}

export interface Guardian {
  id: string
  student_id: string
  name: string
  relation: 'father' | 'mother' | 'guardian'
  phone: string
  email?: string
  is_primary: boolean
}

export interface NotificationPreference {
  id: string
  student_id: string
  guardian_id: string
  enabled: boolean
  types: Array<'low_attendance' | 'attendance_alert' | 'defaulter' | 'daily_summary'>
  frequency: 'daily' | 'weekly' | 'monthly'
  whatsapp_enabled: boolean
  sms_enabled: boolean
  email_enabled: boolean
}

export const ATTENDANCE_THRESHOLDS = Object.freeze({
  eligible: 75,
  conditional: 65,
  warning: 85,
})

// ── Condonation ──────────────────────────────────────────────────────────────

/** The 4 VFSTR R22-valid grounds for attendance condonation. */
export type CondonationGround =
  | 'ill-health'
  | 'social-obligation'
  | 'sports-cultural'
  | 'placement'

export const CONDONATION_GROUND_LABELS: Record<CondonationGround, string> = {
  'ill-health': 'Ill-Health / Medical',
  'social-obligation': 'Social Obligation',
  'sports-cultural': 'Sports / Cultural Event',
  'placement': 'Placement Activity',
}

export const CONDONATION_GROUND_ICONS: Record<CondonationGround, string> = {
  'ill-health': '🏥',
  'social-obligation': '🎓',
  'sports-cultural': '🏆',
  'placement': '💼',
}

export const CONDONATION_GROUND_DOC_LABELS: Record<CondonationGround, string> = {
  'ill-health': 'Medical certificate required',
  'social-obligation': 'Marriage / bereavement certificate required',
  'sports-cultural': 'Institutional participation certificate required',
  'placement': 'Placement cell authorisation letter required',
}

export interface VCDecision {
  id: number
  decision: 'approved' | 'rejected'
  remarks: string
}

// ── Backup & System ───────────────────────────────────────────────────────────

export interface BackupHistoryItem {
  id: string
  created_at: string
  filename: string
  size_bytes: number
  status: 'success' | 'failed'
  triggered_by: 'manual' | 'scheduled'
  row_counts?: Record<string, number>
}

export interface ScheduledBackupStatus {
  enabled: boolean
  cron_expression?: string
  next_run_at?: string
  last_run_at?: string
  last_run_status?: 'success' | 'failed'
}

// ── FAISS ─────────────────────────────────────────────────────────────────────

export interface FaissLockStatus {
  is_locked: boolean
  locked_by?: string
  locked_at?: string
  operation?: string
  active_scanner_sessions: number
  estimated_safe_window?: string
}