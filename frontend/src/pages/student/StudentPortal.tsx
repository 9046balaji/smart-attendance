import { useEffect, useMemo, useState, type ChangeEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ENDPOINTS } from '@/api/endpoints';
import { api } from '@/api/client';
import {
  adaptStudentEligibility,
  adaptStudentODRequests,
  adaptStudentPortalAttendanceRows,
  adaptStudentProfile,
  type StudentEligibility,
  type StudentODRequest,
  type StudentProfile,
} from '@/api/adapters';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import DataTable from '@/components/ui/DataTable';
import Badge from '@/components/ui/Badge';
import MetricCard from '@/components/ui/MetricCard';
import { AttendanceDonut } from '@/components/charts/AttendanceDonut';
import { LTPBreakdown, type LTPSubjectBreakdown } from '@/components/charts/LTPBreakdown';
import { RadialGauge } from '@/components/charts/RadialGauge';
import { SubjectBar } from '@/components/charts/SubjectBar';
import { AlertTriangle, CheckCircle2, ClipboardList, NotebookPen } from 'lucide-react';
import type { StudentPortalAttendanceRow } from '@/types/api';
import { Button } from '@/components/ui/Button';

type AttendanceTableRow = StudentPortalAttendanceRow & Record<string, unknown>;
type SubjectBarRow = {
  subject_name: string;
  percentage: number;
  session_type: 'L' | 'T' | 'P';
};

type PortalSection = 'overview' | 'attendance' | 'academics' | 'certificates';

type DailyAttendanceRow = {
  date: string;
  subject: string;
  session_type: string;
  status: string;
} & Record<string, unknown>;

type LastYearSubject = {
  code: string;
  title: string;
  credits: number;
  grade: string;
};

type UploadedCertificate = {
  id: string;
  name: string;
  type: string;
  sizeKb: number;
  uploadedAt: string;
};

const SECTION_LABELS: Record<PortalSection, string> = {
  overview: 'Overview',
  attendance: 'Attendance Details',
  academics: 'Academics & CGPA',
  certificates: 'Certificates',
};

const GRADE_POINTS: Record<string, number> = {
  O: 10,
  'A+': 9,
  A: 8,
  'B+': 7,
  B: 6,
  C: 5,
  P: 4,
  F: 0,
};

const asObject = (raw: unknown): Record<string, unknown> | null =>
  raw !== null && typeof raw === 'object' ? (raw as Record<string, unknown>) : null;

const pickString = (obj: Record<string, unknown>, keys: string[], fallback = ''): string => {
  for (const key of keys) {
    const value = obj[key];
    if (typeof value === 'string' && value.trim()) return value;
  }
  return fallback;
};

const normalizeDailyAttendance = (raw: unknown): DailyAttendanceRow[] => {
  if (!Array.isArray(raw)) return [];

  return raw
    .map((entry) => {
      const obj = asObject(entry);
      if (!obj) return null;

      const dateRaw = pickString(obj, ['date', 'session_date', 'created_at', 'timestamp'], '');
      const date = dateRaw ? new Date(dateRaw).toISOString().slice(0, 10) : '';

      return {
        date: date || '-',
        subject: pickString(obj, ['subject_name', 'subject_code', 'subject'], 'General'),
        session_type: pickString(obj, ['session_type'], 'L'),
        status: pickString(obj, ['status'], 'present').toLowerCase(),
      };
    })
    .filter((row): row is DailyAttendanceRow => row !== null);
};

export default function StudentPortal() {
  const [activeSection, setActiveSection] = useState<PortalSection>('overview');
  const [isLightMode, setIsLightMode] = useState<boolean>(false);
  const [isMenuOpen, setIsMenuOpen] = useState<boolean>(true);
  const [isDesktopLayout, setIsDesktopLayout] = useState<boolean>(
    typeof window !== 'undefined' ? window.innerWidth >= 1280 : true,
  );
  const [selectedDailyDate, setSelectedDailyDate] = useState<string>('');
  const [cgpa, setCgpa] = useState<number>(0);
  const [lastYearSubjects, setLastYearSubjects] = useState<LastYearSubject[]>([]);
  const [certificates, setCertificates] = useState<UploadedCertificate[]>([]);
  const [newSubject, setNewSubject] = useState<LastYearSubject>({
    code: '',
    title: '',
    credits: 3,
    grade: 'A',
  });

  const meQuery = useQuery<StudentProfile>({
    queryKey: ['student', 'me'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.ME)).data,
    select: (raw) => adaptStudentProfile(raw, 'student.portal.me'),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const eligibilityQuery = useQuery<StudentEligibility>({
    queryKey: ['student', 'eligibility'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.ELIGIBILITY)).data,
    select: (raw) => adaptStudentEligibility(raw, 'student.portal.eligibility'),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const attendanceQuery = useQuery<StudentPortalAttendanceRow[]>({
    queryKey: ['student', 'attendance'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.ATTENDANCE)).data,
    select: (raw) => adaptStudentPortalAttendanceRows(raw, 'student.portal.attendance'),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const odQuery = useQuery<StudentODRequest[]>({
    queryKey: ['student', 'od-requests'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.OD_REQUESTS)).data,
    select: (raw) => adaptStudentODRequests(raw, 'student.portal.od-requests'),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const dailyReportQuery = useQuery<DailyAttendanceRow[]>({
    queryKey: ['student', 'daily-report'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.REPORT)).data,
    select: (raw) => normalizeDailyAttendance(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  useEffect(() => {
    if (typeof window !== 'undefined' && window.innerWidth < 1280) {
      setIsMenuOpen(false);
      setIsDesktopLayout(false);
    }

    const savedTheme = localStorage.getItem('student-portal-theme');
    if (savedTheme === 'light') setIsLightMode(true);

    const savedCgpa = localStorage.getItem('student-portal-cgpa');
    const savedSubjects = localStorage.getItem('student-portal-last-year-subjects');
    const savedCertificates = localStorage.getItem('student-portal-certificates');

    if (savedCgpa) {
      const parsed = Number(savedCgpa);
      if (!Number.isNaN(parsed)) setCgpa(parsed);
    }

    if (savedSubjects) {
      try {
        const parsed = JSON.parse(savedSubjects) as LastYearSubject[];
        if (Array.isArray(parsed)) setLastYearSubjects(parsed);
      } catch {
        // Keep defaults if parse fails.
      }
    }

    if (savedCertificates) {
      try {
        const parsed = JSON.parse(savedCertificates) as UploadedCertificate[];
        if (Array.isArray(parsed)) setCertificates(parsed);
      } catch {
        // Keep defaults if parse fails.
      }
    }
  }, []);

  useEffect(() => {
    if (typeof window === 'undefined') return;

    const mediaQuery = window.matchMedia('(min-width: 1280px)');

    const handleBreakpointChange = (event: MediaQueryListEvent) => {
      setIsDesktopLayout(event.matches);
      if (event.matches) {
        setIsMenuOpen(true);
      } else {
        setIsMenuOpen(false);
      }
    };

    setIsDesktopLayout(mediaQuery.matches);
    mediaQuery.addEventListener('change', handleBreakpointChange);

    return () => {
      mediaQuery.removeEventListener('change', handleBreakpointChange);
    };
  }, []);

  useEffect(() => {
    localStorage.setItem('student-portal-cgpa', String(cgpa));
  }, [cgpa]);

  useEffect(() => {
    localStorage.setItem('student-portal-last-year-subjects', JSON.stringify(lastYearSubjects));
  }, [lastYearSubjects]);

  useEffect(() => {
    localStorage.setItem('student-portal-certificates', JSON.stringify(certificates));
  }, [certificates]);

  useEffect(() => {
    localStorage.setItem('student-portal-theme', isLightMode ? 'light' : 'dark');
  }, [isLightMode]);

  const cardToneClass = isLightMode
    ? '!bg-white/95 !border-slate-200/80 !shadow-sm'
    : '';

  const inputClass = isLightMode
    ? 'bg-white border border-slate-300 rounded-lg px-3 py-2 text-sm text-slate-900 placeholder:text-slate-500'
    : 'bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm text-primary';

  const removeActionClass = isLightMode
    ? 'text-xs text-rose-700 hover:text-rose-600'
    : 'text-xs text-rose-300 hover:text-rose-200';

  const sectionButtonClass = (active: boolean): string => {
    if (active) {
      return isLightMode
        ? 'w-full text-left rounded-lg border px-3 py-2.5 text-sm transition-all border-cyan-500/60 bg-cyan-50 text-cyan-700'
        : 'w-full text-left rounded-lg border px-3 py-2.5 text-sm transition-all border-cyan/50 bg-cyan/20 text-cyan';
    }

    return isLightMode
      ? 'w-full text-left rounded-lg border px-3 py-2.5 text-sm transition-all border-slate-200 bg-white text-slate-700 hover:text-slate-900 hover:bg-slate-100'
      : 'w-full text-left rounded-lg border px-3 py-2.5 text-sm transition-all border-white/10 bg-white/5 text-muted hover:text-primary hover:bg-white/10';
  };

  const handleSectionSelect = (section: PortalSection) => {
    setActiveSection(section);
    if (!isDesktopLayout) {
      setIsMenuOpen(false);
    }
  };

  const renderSectionMenu = () => (
    <GlassCard className={`p-3 ${isDesktopLayout ? 'sticky top-20' : ''} ${cardToneClass}`}>
      <div className="flex items-center justify-between px-1 pb-2">
        <p className="px-1 text-xs uppercase tracking-wide text-muted">Sections</p>
        <button
          type="button"
          onClick={() => setIsMenuOpen(false)}
          className={isLightMode
            ? 'rounded-md border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-100'
            : 'rounded-md border border-white/15 px-2 py-1 text-xs text-primary hover:bg-white/10'}
        >
          Close
        </button>
      </div>
      <nav className="space-y-2">
        {(Object.keys(SECTION_LABELS) as PortalSection[]).map((section) => (
          <button
            key={section}
            type="button"
            onClick={() => handleSectionSelect(section)}
            className={sectionButtonClass(activeSection === section)}
          >
            {SECTION_LABELS[section]}
          </button>
        ))}
      </nav>
    </GlassCard>
  );

  const overall = useMemo(() => {
    if (eligibilityQuery.data?.overall_percentage !== undefined) {
      return Math.round(eligibilityQuery.data.overall_percentage);
    }
    const rows = attendanceQuery.data ?? [];
    if (!rows.length) return 0;
    return Math.round(rows.reduce((sum, row) => sum + row.percentage, 0) / rows.length);
  }, [attendanceQuery.data, eligibilityQuery.data]);

  const sessionStats = useMemo(() => {
    const rows = attendanceQuery.data ?? [];
    const totalSessions = rows.reduce((sum, row) => sum + row.total, 0);
    const attendedSessions = rows.reduce((sum, row) => sum + row.attended, 0);
    const missedSessions = Math.max(totalSessions - attendedSessions, 0);
    const atRiskSubjects = rows.filter((row) => row.percentage < 75).length;
    return { totalSessions, attendedSessions, missedSessions, atRiskSubjects };
  }, [attendanceQuery.data]);

  const odSummary = useMemo(() => {
    const rows = odQuery.data ?? [];
    return {
      pending: rows.filter((row) => row.status === 'pending').length,
      approved: rows.filter((row) => row.status === 'approved').length,
      rejected: rows.filter((row) => row.status === 'rejected').length,
    };
  }, [odQuery.data]);

  const subjectBarData = useMemo<SubjectBarRow[]>(() => {
    const rows = attendanceQuery.data ?? [];
    return rows
      .map((row) => ({
        subject_name: row.subject_name,
        percentage: row.percentage,
        // Backend currently returns subject summary rows; default to lecture type.
        session_type: 'L' as const,
      }))
      .sort((a, b) => a.percentage - b.percentage);
  }, [attendanceQuery.data]);

  const ltpSubjects = useMemo<LTPSubjectBreakdown[]>(() => {
    const rows = attendanceQuery.data ?? [];
    if (!rows.length) return [];

    // TODO(api): Replace this fallback mapping when student attendance response includes
    // dedicated L/T/P fields such as lecture_count/tutorial_count/practical_count.
    return rows.map((row) => {
      const hasLtpFields =
        row.lecture_count !== undefined &&
        row.lecture_attended !== undefined &&
        row.tutorial_count !== undefined &&
        row.tutorial_attended !== undefined &&
        row.practical_count !== undefined &&
        row.practical_attended !== undefined;

      if (hasLtpFields) {
        const lectureTotal = row.lecture_count ?? 0;
        const lectureAttended = row.lecture_attended ?? 0;
        const tutorialTotal = row.tutorial_count ?? 0;
        const tutorialAttended = row.tutorial_attended ?? 0;
        const practicalTotal = row.practical_count ?? 0;
        const practicalAttended = row.practical_attended ?? 0;

        const lecturePercentage = lectureTotal > 0 ? (lectureAttended / lectureTotal) * 100 : 0;
        const tutorialPercentage = tutorialTotal > 0 ? (tutorialAttended / tutorialTotal) * 100 : 0;
        const practicalPercentage = practicalTotal > 0 ? (practicalAttended / practicalTotal) * 100 : 0;

        return {
          subject: row.subject_name,
          lecture: {
            attended: lectureAttended,
            total: lectureTotal,
            percentage: lecturePercentage,
          },
          tutorial: {
            attended: tutorialAttended,
            total: tutorialTotal,
            percentage: tutorialPercentage,
          },
          practical: {
            attended: practicalAttended,
            total: practicalTotal,
            percentage: practicalPercentage,
          },
        };
      }

      return {
        subject: row.subject_name,
        pendingApiField: true,
        lecture: {
          attended: row.attended,
          total: row.total,
          percentage: row.percentage,
          pendingApiField: true,
        },
        tutorial: {
          attended: row.attended,
          total: row.total,
          percentage: row.percentage,
          pendingApiField: true,
        },
        practical: {
          attended: row.attended,
          total: row.total,
          percentage: row.percentage,
          pendingApiField: true,
        },
      };
    });
  }, [attendanceQuery.data]);

  const attendanceBreakdown = useMemo(() => {
    return {
      present: sessionStats.attendedSessions,
      absent: sessionStats.missedSessions,
    };
  }, [sessionStats]);

  const visibleDailyRows = useMemo(() => {
    const rows = dailyReportQuery.data ?? [];
    if (!selectedDailyDate) return rows;
    return rows.filter((row) => row.date === selectedDailyDate);
  }, [dailyReportQuery.data, selectedDailyDate]);

  const calculatedSgpa = useMemo(() => {
    if (!lastYearSubjects.length) return 0;
    const totalCredits = lastYearSubjects.reduce((sum, item) => sum + item.credits, 0);
    if (!totalCredits) return 0;
    const weightedPoints = lastYearSubjects.reduce((sum, item) => {
      const gradePoint = GRADE_POINTS[item.grade.toUpperCase()] ?? 0;
      return sum + gradePoint * item.credits;
    }, 0);
    return Number((weightedPoints / totalCredits).toFixed(2));
  }, [lastYearSubjects]);

  const handleAddSubject = () => {
    if (!newSubject.code.trim() || !newSubject.title.trim()) return;
    setLastYearSubjects((prev) => [
      ...prev,
      {
        code: newSubject.code.trim().toUpperCase(),
        title: newSubject.title.trim(),
        credits: Math.max(1, newSubject.credits),
        grade: newSubject.grade.toUpperCase(),
      },
    ]);
    setNewSubject({ code: '', title: '', credits: 3, grade: 'A' });
  };

  const handleRemoveSubject = (code: string) => {
    setLastYearSubjects((prev) => prev.filter((row) => row.code !== code));
  };

  const handleCertificateUpload = (event: ChangeEvent<HTMLInputElement>) => {
    const files = event.target.files;
    if (!files?.length) return;

    const next = Array.from(files).map<UploadedCertificate>((file) => ({
      id: `${file.name}-${file.lastModified}`,
      name: file.name,
      type: file.type || 'application/octet-stream',
      sizeKb: Math.round(file.size / 1024),
      uploadedAt: new Date().toISOString(),
    }));

    setCertificates((prev) => {
      const existing = new Set(prev.map((row) => row.id));
      return [...prev, ...next.filter((row) => !existing.has(row.id))];
    });

    event.currentTarget.value = '';
  };

  const handleRemoveCertificate = (id: string) => {
    setCertificates((prev) => prev.filter((row) => row.id !== id));
  };

  const renderSection = () => {
    if (activeSection === 'attendance') {
      return (
        <div className="space-y-4">
          <GlassCard className={`p-4 ${cardToneClass}`}>
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
              <div>
                <h3 className="font-sora font-semibold text-primary">Daily Attendance Log</h3>
                <p className="text-xs text-muted mt-1">Filter by date to review session-level attendance entries.</p>
              </div>
              <input
                type="date"
                value={selectedDailyDate}
                onChange={(event) => setSelectedDailyDate(event.target.value)}
                className={inputClass}
              />
            </div>
          </GlassCard>

          <DataTable<DailyAttendanceRow>
            loading={dailyReportQuery.isLoading}
            data={visibleDailyRows}
            theme={isLightMode ? 'light' : 'dark'}
            columns={[
              { key: 'date', header: 'Date', sortable: true },
              { key: 'subject', header: 'Subject', sortable: true },
              { key: 'session_type', header: 'Type' },
              {
                key: 'status',
                header: 'Status',
                render: (row: DailyAttendanceRow) => <Badge variant={row.status} label={row.status} />,
              },
            ]}
            emptyMessage="Daily attendance rows are not available yet for this student."
          />

          <GlassCard className={`p-4 ${cardToneClass}`}>
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-sora font-semibold text-primary">Subject Performance</h3>
              <span className="text-xs text-muted">Reference line at 75%</span>
            </div>
            <SubjectBar data={subjectBarData} loading={attendanceQuery.isLoading} />
          </GlassCard>

          <GlassCard className={`p-0 overflow-hidden ${cardToneClass}`}>
            <div className="p-4 border-b border-white/10">
              <h3 className="font-sora font-semibold text-primary">Subject-wise Attendance</h3>
            </div>
            <DataTable<AttendanceTableRow>
              loading={attendanceQuery.isLoading}
              data={(attendanceQuery.data ?? []) as AttendanceTableRow[]}
              theme={isLightMode ? 'light' : 'dark'}
              columns={[
                { key: 'subject_name', header: 'Subject' },
                {
                  key: 'attended',
                  header: 'Sessions',
                  render: (row: AttendanceTableRow) => `${row.attended}/${row.total}`,
                },
                {
                  key: 'percentage',
                  header: 'Attendance %',
                  render: (row: AttendanceTableRow) => `${row.percentage}%`,
                },
                {
                  key: 'eligibility',
                  header: 'Status',
                  render: (row: AttendanceTableRow) => <Badge variant={row.eligibility ?? 'pending'} />,
                },
              ]}
              emptyMessage="No attendance data available"
            />
          </GlassCard>

          <GlassCard className={`p-4 ${cardToneClass}`}>
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-sora font-semibold text-primary">R22 L/T/P Breakdown</h3>
              <span className="text-xs px-2 py-1 rounded border border-amber-300/40 bg-amber-500/10 text-amber-200">
                pending API field
              </span>
            </div>
            <LTPBreakdown
              subjects={ltpSubjects}
              loading={attendanceQuery.isLoading}
              emptyMessage="No attendance rows available to map into L/T/P split yet."
              compact
            />
          </GlassCard>
        </div>
      );
    }

    if (activeSection === 'academics') {
      return (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <GlassCard className={`p-4 ${cardToneClass}`}>
              <p className="text-sm text-muted">Current CGPA</p>
              <input
                type="number"
                min={0}
                max={10}
                step={0.01}
                value={cgpa}
                onChange={(event) => setCgpa(Number(event.target.value) || 0)}
                className={`mt-2 w-full ${inputClass}`}
              />
            </GlassCard>
            <GlassCard className={`p-4 ${cardToneClass}`}>
              <p className="text-sm text-muted">Last Year SGPA (Calculated)</p>
              <p className="mt-3 text-2xl font-sora font-semibold text-primary">{calculatedSgpa}</p>
            </GlassCard>
            <GlassCard className={`p-4 ${cardToneClass}`}>
              <p className="text-sm text-muted">Subjects Added</p>
              <p className="mt-3 text-2xl font-sora font-semibold text-primary">{lastYearSubjects.length}</p>
            </GlassCard>
          </div>

          <GlassCard className={`p-4 ${cardToneClass}`}>
            <h3 className="font-sora font-semibold text-primary mb-3">Add Last Year Subject Details</h3>
            <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
              <input
                type="text"
                placeholder="Code"
                value={newSubject.code}
                onChange={(event) => setNewSubject((prev) => ({ ...prev, code: event.target.value }))}
                className={inputClass}
              />
              <input
                type="text"
                placeholder="Subject title"
                value={newSubject.title}
                onChange={(event) => setNewSubject((prev) => ({ ...prev, title: event.target.value }))}
                className={`${inputClass} md:col-span-2`}
              />
              <input
                type="number"
                min={1}
                max={10}
                value={newSubject.credits}
                onChange={(event) => setNewSubject((prev) => ({ ...prev, credits: Number(event.target.value) || 1 }))}
                className={inputClass}
              />
              <select
                value={newSubject.grade}
                onChange={(event) => setNewSubject((prev) => ({ ...prev, grade: event.target.value }))}
                className={inputClass}
              >
                {Object.keys(GRADE_POINTS).map((grade) => (
                  <option key={grade} value={grade}>
                    {grade}
                  </option>
                ))}
              </select>
            </div>
            <div className="mt-3">
              <Button type="button" onClick={handleAddSubject}>Add Subject</Button>
            </div>
          </GlassCard>

          <DataTable<LastYearSubject & Record<string, unknown>>
            data={lastYearSubjects as Array<LastYearSubject & Record<string, unknown>>}
            theme={isLightMode ? 'light' : 'dark'}
            columns={[
              { key: 'code', header: 'Code' },
              { key: 'title', header: 'Subject' },
              { key: 'credits', header: 'Credits' },
              { key: 'grade', header: 'Grade' },
              {
                key: 'action',
                header: 'Action',
                render: (row: LastYearSubject) => (
                  <button
                    type="button"
                    onClick={() => handleRemoveSubject(row.code)}
                    className={removeActionClass}
                  >
                    Remove
                  </button>
                ),
              },
            ]}
            emptyMessage="No last year subjects added yet."
          />
        </div>
      );
    }

    if (activeSection === 'certificates') {
      return (
        <div className="space-y-4">
          <GlassCard className={`p-4 ${cardToneClass}`}>
            <h3 className="font-sora font-semibold text-primary mb-2">Upload Certificates</h3>
            <p className="text-xs text-muted mb-3">Upload participation, internship, or course certificates (PDF/JPG/PNG).</p>
            <input
              type="file"
              multiple
              accept=".pdf,.jpg,.jpeg,.png"
              onChange={handleCertificateUpload}
              className="block w-full text-sm text-muted file:mr-4 file:rounded-lg file:border-0 file:bg-cyan/20 file:px-4 file:py-2 file:text-cyan"
            />
          </GlassCard>

          <DataTable<UploadedCertificate & Record<string, unknown>>
            data={certificates as Array<UploadedCertificate & Record<string, unknown>>}
            theme={isLightMode ? 'light' : 'dark'}
            columns={[
              { key: 'name', header: 'File Name' },
              {
                key: 'type',
                header: 'Type',
                render: (row: UploadedCertificate) => row.type.split('/').pop()?.toUpperCase() ?? 'FILE',
              },
              { key: 'sizeKb', header: 'Size (KB)' },
              {
                key: 'uploadedAt',
                header: 'Uploaded At',
                render: (row: UploadedCertificate) => new Date(row.uploadedAt).toLocaleString(),
              },
              {
                key: 'action',
                header: 'Action',
                render: (row: UploadedCertificate) => (
                  <button
                    type="button"
                    onClick={() => handleRemoveCertificate(row.id)}
                    className={removeActionClass}
                  >
                    Remove
                  </button>
                ),
              },
            ]}
            emptyMessage="No certificates uploaded yet."
          />
        </div>
      );
    }

    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
          <MetricCard
            title="Total Sessions"
            value={sessionStats.totalSessions}
            icon={<ClipboardList className="w-full h-full" />}
            glow="cyan"
            loading={attendanceQuery.isLoading}
            subtitle="All registered classes"
          />
          <MetricCard
            title="Sessions Attended"
            value={sessionStats.attendedSessions}
            icon={<CheckCircle2 className="w-full h-full" />}
            glow="green"
            loading={attendanceQuery.isLoading}
            subtitle="Present / OD present"
          />
          <MetricCard
            title="Sessions Missed"
            value={sessionStats.missedSessions}
            icon={<AlertTriangle className="w-full h-full" />}
            glow="red"
            loading={attendanceQuery.isLoading}
            subtitle="Requires attention"
          />
          <MetricCard
            title="At-Risk Subjects"
            value={sessionStats.atRiskSubjects}
            icon={<NotebookPen className="w-full h-full" />}
            glow="violet"
            loading={attendanceQuery.isLoading}
            subtitle="Below 75% threshold"
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <GlassCard className={`p-4 ${cardToneClass}`}>
            <p className="text-sm text-muted">Student</p>
            <p className="text-lg font-sora font-semibold text-primary">{meQuery.data?.name ?? '-'}</p>
            <p className="text-xs text-muted mt-1">{meQuery.data?.roll_number ?? ''}</p>
          </GlassCard>
          <GlassCard className={`p-4 ${cardToneClass}`}>
            <p className="text-sm text-muted">Program</p>
            <p className="text-lg font-sora font-semibold text-primary">
              {meQuery.data?.department ?? '-'} {meQuery.data?.year ? `• Y${meQuery.data.year}` : ''}
            </p>
            <p className="text-xs text-muted mt-1">Section {meQuery.data?.section ?? '-'}</p>
          </GlassCard>
          <GlassCard className={`p-4 ${cardToneClass}`}>
            <p className="text-sm text-muted">Overall Attendance</p>
            <p className="text-lg font-sora font-semibold text-primary">{overall}%</p>
            <p className="text-xs text-muted mt-1">Across all subjects</p>
          </GlassCard>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
          <GlassCard className={`p-4 xl:col-span-1 ${cardToneClass}`}>
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-sora font-semibold text-primary">Eligibility</h3>
              <Badge
                variant={eligibilityQuery.data?.overall_status ?? 'pending'}
                label={eligibilityQuery.data?.overall_status ?? 'pending'}
              />
            </div>
            <div className="flex items-center justify-center py-2">
              <RadialGauge value={overall} label="Overall" size={190} />
            </div>
            <p className="text-xs text-muted mt-3">
              R22 threshold guide: Eligible at 75%+, Conditional at 65-74%, Barred below 65%.
            </p>
          </GlassCard>

          <GlassCard className={`p-4 xl:col-span-2 ${cardToneClass}`}>
            <h3 className="font-sora font-semibold text-primary mb-3">Attendance Split</h3>
            <AttendanceDonut
              present={attendanceBreakdown.present}
              absent={attendanceBreakdown.absent}
              size="md"
              loading={attendanceQuery.isLoading}
            />
          </GlassCard>
        </div>

        <GlassCard className={`p-4 ${cardToneClass}`}>
          <h3 className="font-sora font-semibold text-primary mb-3">OD Request Snapshot</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="rounded-xl border border-amber-300/30 bg-amber-500/10 p-3">
              <p className="text-xs text-muted">Pending</p>
              <p className="text-xl font-sora font-semibold text-amber-300">{odSummary.pending}</p>
            </div>
            <div className="rounded-xl border border-emerald-300/30 bg-emerald-500/10 p-3">
              <p className="text-xs text-muted">Approved</p>
              <p className="text-xl font-sora font-semibold text-emerald-300">{odSummary.approved}</p>
            </div>
            <div className="rounded-xl border border-rose-300/30 bg-rose-500/10 p-3">
              <p className="text-xs text-muted">Rejected</p>
              <p className="text-xl font-sora font-semibold text-rose-300">{odSummary.rejected}</p>
            </div>
          </div>
        </GlassCard>
      </div>
    );
  };

  return (
    <div className={`space-y-6 rounded-2xl p-3 md:p-4 ${isLightMode ? 'student-portal-light bg-gradient-to-b from-slate-100 to-slate-50' : ''}`}>
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <PageHeader title="Student Portal" subtitle="Attendance, eligibility, and OD request tracking" />
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setIsMenuOpen((prev) => !prev)}
            className={isLightMode
              ? 'rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 hover:bg-slate-100'
              : 'rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-sm text-primary hover:bg-white/10'}
          >
            {isMenuOpen ? 'Close Menu' : 'Open Menu'}
          </button>
          <button
            type="button"
            onClick={() => setIsLightMode((prev) => !prev)}
            className={isLightMode
              ? 'rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 hover:bg-slate-100'
              : 'rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-sm text-primary hover:bg-white/10'}
          >
            {isLightMode ? 'Dark Mode' : 'Light Mode'}
          </button>
        </div>
      </div>

      {!isDesktopLayout && (
        <>
          <div
            className={`fixed inset-0 z-40 bg-black/50 backdrop-blur-sm transition-opacity duration-200 ${isMenuOpen ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'}`}
            onClick={() => setIsMenuOpen(false)}
            aria-hidden="true"
          />
          <aside
            className={`fixed left-3 top-3 bottom-3 z-50 w-[min(21rem,calc(100vw-1.5rem))] transition-transform duration-250 ease-out ${isMenuOpen ? 'translate-x-0' : '-translate-x-[110%]'}`}
          >
            {renderSectionMenu()}
          </aside>
        </>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {isDesktopLayout && isMenuOpen && (
          <aside className="xl:col-span-3">
            {renderSectionMenu()}
          </aside>
        )}

        <section className={`min-w-0 ${isDesktopLayout && isMenuOpen ? 'xl:col-span-9' : 'xl:col-span-12'}`}>
          {renderSection()}
        </section>
      </div>
    </div>
  );
}
