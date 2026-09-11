import type { StudentPortalAttendanceRow } from '@/types/api';

export type AttendanceTableRow = StudentPortalAttendanceRow & Record<string, unknown>;

export type SubjectBarRow = {
  subject_name: string;
  percentage: number;
  session_type: 'L' | 'T' | 'P';
};

export type PortalSection =
  | 'overview'
  | 'attendance'
  | 'performance'
  | 'academics'
  | 'od-requests'
  | 'certificates'
  | 'hall-ticket'
  | 'fees'
  | 'mentor'
  | 'circulars'
  | 'ai-assistant';

export type DailyAttendanceRow = {
  date: string;
  subject: string;
  session_type: string;
  status: string;
} & Record<string, unknown>;

export type LastYearSubject = {
  code: string;
  title: string;
  credits: number;
  grade: string;
};

export type UploadedCertificate = {
  id: string;
  name: string;
  type: string;
  sizeKb: number;
  uploadedAt: string;
};

/**
 * The one name each portal section has.
 *
 * There used to be two sets, and all eleven entries disagreed: this map fed the
 * header while StudentPortal's `navCategories` hardcoded its own wording for
 * the sidebar. So the sidebar read "Attendance Ledger" while the header
 * directly above it read "Attendance & Daily Logs" — for the same section, on
 * screen at the same time.
 *
 * The sidebar's wording won, because it is what students actually navigate by
 * and it is written for a narrow column. `navCategories` now reads from here,
 * so a rename happens once.
 */
export const SECTION_LABELS: Record<PortalSection, string> = {
  overview: 'Dashboard',
  attendance: 'Attendance Ledger',
  performance: 'Academic Progress',
  academics: 'Marks & Syllabus',
  'od-requests': 'OD & Leave Requests',
  certificates: 'Co-Curricular & Hackathons',
  'hall-ticket': 'Hall Ticket & Seating',
  fees: 'Fee Dues & Receipts',
  mentor: 'Faculty Mentor Desk',
  circulars: 'Circulars & Notices',
  'ai-assistant': 'SmartClass AI Bot',
};

export const GRADE_POINTS: Record<string, number> = {
  O: 10,
  'A+': 9,
  A: 8,
  'B+': 7,
  B: 6,
  C: 5,
  P: 4,
  F: 0,
};
