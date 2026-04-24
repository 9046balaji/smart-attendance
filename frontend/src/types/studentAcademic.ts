export interface SubjectAttendanceMetric {
  subject: string;
  subjectCode: string | null;
  percentage: number;
  attendedClasses: number | null;
  conductedClasses: number | null;
}

export interface SubjectMarkMetric {
  subject: string;
  subjectCode: string | null;
  marks: number;
  maxMarks: number | null;
  percentage: number;
  assessment: string;
}

export interface StudentAcademicSubjectRow {
  subject: string;
  subjectCode: string | null;
  attendancePercentage: number | null;
  attendedClasses: number | null;
  conductedClasses: number | null;
  marks: number | null;
  maxMarks: number | null;
  marksPercentage: number | null;
}

export interface StudentAcademicRecord {
  rollNumber: string;
  studentName: string;
  department: string;
  year: number | null;
  section: string;
  overallAttendance: number | null;
  averageMarks: number | null;
  averageRawMarks: number | null;
  attendanceBySubject: SubjectAttendanceMetric[];
  marksBySubject: SubjectMarkMetric[];
  subjectRows: StudentAcademicSubjectRow[];
  sourceFlags: {
    hasAttendance: boolean;
    hasMarks: boolean;
  };
}

export interface StudentAcademicDataset {
  students: StudentAcademicRecord[];
  meta: {
    departments: string[];
    years: number[];
    sections: string[];
    attendanceSubjectCount: number;
    marksSubjectCount: number;
    generatedAt: string;
  };
}
