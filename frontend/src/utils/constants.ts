import type { Role } from '@/types/api'

export const VFSTR_BRANCHES = [
  { code: 'CS', name: 'Computer Science and Engineering', school: 'CSE' },
  { code: 'AI', name: 'Artificial Intelligence and Data Science', school: 'AI' },
  { code: 'CY', name: 'Computer Science and Engineering (Cyber Security)', school: 'CSE' },
  { code: 'DS', name: 'Computer Science and Data Science', school: 'CSE' },
  { code: 'CB', name: 'Computer Science and Engineering (AI & ML)', school: 'CSE' },
  { code: 'IT', name: 'Information Technology', school: 'CSE' },
  { code: 'BM', name: 'Biomedical Engineering', school: 'BME' },
  { code: 'EE', name: 'Electrical and Electronics Engineering', school: 'EEE' },
  { code: 'EC', name: 'Electronics and Communication Engineering', school: 'ECE' },
  { code: 'ME', name: 'Mechanical Engineering', school: 'MECH' },
  { code: 'CH', name: 'Chemical Engineering', school: 'CHEM' },
  { code: 'CE', name: 'Civil Engineering', school: 'CIVIL' },
  { code: 'RA', name: 'Robotics and Automation', school: 'MECH' },
  { code: 'TT', name: 'Textile Technology', school: 'TEXTILE' },
  { code: 'BT', name: 'Biotechnology', school: 'BIOTECH' },
  { code: 'BI', name: 'Bioinformatics', school: 'BIOTECH' },
  { code: 'FT', name: 'Food Technology', school: 'BIOTECH' },
  { code: 'AG', name: 'Agriculture Engineering', school: 'AGRI' },
]

export const YEARS = [1, 2, 3, 4]

export const SESSION_TYPES = [
  { code: 'L', label: 'Lecture' },
  { code: 'T', label: 'Tutorial' },
  { code: 'P', label: 'Practical' },
]

export const ATTENDANCE_THRESHOLDS = {
  eligible: 75,
  conditional: 65,
  warning: 85,
}

export const REVIEW_WEEKS = [4, 8, 12, 15]

export const ROLES = {
  superadmin: { label: 'Super Admin', color: 'bg-red-500' },
  admin: { label: 'Admin', color: 'bg-orange-500' },
  faculty: { label: 'Faculty', color: 'bg-blue-500' },
  viewer: { label: 'Viewer', color: 'bg-gray-500' },
  student: { label: 'Student', color: 'bg-green-500' },
}

export const ROLE_PAGES: Record<Role, string[]> = {
  superadmin: ['overview', 'attendance', 'section-attendance', 'sessions', 'override', 'students', 'student-hierarchy', 'timetable', 'summary', 'devices', 'compliance', 'leave-od', 'notifications', 'analytics', 'student-analytics', 'student-reports', 'mooc', 'users', 'audit', 'agents', 'mark-appeal', 'timetable-author', 'faculty-workload', 'placement-sync', 'hostel-sync', 'archival', 'curriculum', 'sabbatical', 'exam-console', 'grievances', 'library-gating', 'campus-config'],
  // NOTE: 'users' is superadmin-only. The backend gates GET/POST /auth/users on
  // require_role("superadmin") — "List all users (superadmin only)" — but this
  // list used to grant the page to admin as well, so admins and HODs could open
  // User Management and then hit a 403 with an empty table. Narrowed to match
  // the backend rather than widening API access to user accounts.
  admin: ['overview', 'attendance', 'section-attendance', 'sessions', 'override', 'students', 'student-hierarchy', 'timetable', 'summary', 'devices', 'compliance', 'leave-od', 'notifications', 'analytics', 'student-analytics', 'student-reports', 'mooc', 'agents', 'mark-appeal', 'timetable-author', 'faculty-workload', 'placement-sync', 'hostel-sync', 'archival', 'curriculum', 'sabbatical', 'exam-console', 'grievances', 'library-gating'],
  faculty: ['overview', 'attendance', 'section-attendance', 'sessions', 'override', 'timetable', 'summary', 'compliance', 'leave-od', 'notifications', 'analytics', 'student-analytics', 'student-reports', 'mark-appeal'],
  viewer: ['overview', 'attendance', 'summary', 'analytics', 'student-analytics', 'student-reports'],
  student: ['student/portal'],
}

// P2-15: Viewer role constraints
export const VIEWER_BLOCKED_FIELDS = [
  'phone',
  'email',
  'dob',
  'biometric_consent',
  'face_enrolled_at',
  'guardian_phone',
  'guardian_email'
];

export const VIEWER_ALLOWED_PAGES_DETAIL = {
  summary: 'aggregate-only',
  overview: 'aggregate-only',
  analytics: 'aggregate-only'
};

export const VIEWER_READONLY_NOTICE = '🛡️ Read-Only Mode: Personally Identifiable Information (PII) is automatically masked for audit compliance.';