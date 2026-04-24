import type { StudentPortalAttendanceRow } from '@/types/api';

export type AttendanceTableRow = StudentPortalAttendanceRow & Record<string, unknown>;

export type SubjectBarRow = {
  subject_name: string;
  percentage: number;
  session_type: 'L' | 'T' | 'P';
};

export type PortalSection = 'overview' | 'attendance' | 'performance' | 'academics' | 'od-requests' | 'certificates';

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

export const SECTION_LABELS: Record<PortalSection, string> = {
  overview: 'Overview',
  attendance: 'Attendance Details',
  performance: 'Academic Performance',
  academics: 'Academics & CGPA',
  'od-requests': 'OD Requests',
  certificates: 'Certificates',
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
