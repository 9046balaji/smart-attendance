import { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ENDPOINTS } from '@/api/endpoints';
import { api } from '@/api/client';
import { useAuthStore } from '@/store/authStore';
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
import { useStudentAcademicAnalytics } from '@/hooks/useStudentAcademicAnalytics';
import type { StudentAcademicRecord } from '@/types/studentAcademic';
import type { StudentPortalAttendanceRow } from '@/types/api';
import type { LTPSubjectBreakdown } from '@/components/charts/LTPBreakdown';
import { toSafeNumber } from '@/utils/number';
import {
  OverviewSection,
  AttendanceSection,
  PerformanceSection,
  AcademicsSection,
  ODRequestsSection,
  CertificatesSection,
} from './components';
import type {
  AttendanceTableRow,
  SubjectBarRow,
  DailyAttendanceRow,
  LastYearSubject,
  UploadedCertificate,
  PortalSection,
} from './types';
import { SECTION_LABELS } from './types';
import { normalizeDailyAttendance } from './utils';


function QueryError({ message }: { message: string }) {
  return (
    <div className="rounded-xl border border-red-500/20 bg-red-500/10 px-4 py-6 text-center text-sm text-red-300">
      <p className="font-medium mb-1">Could not load data</p>
      <p className="text-xs text-red-400/70">{message}</p>
    </div>
  );
}

export default function StudentPortal() {
  const [activeSection, setActiveSection] = useState<PortalSection>('overview');
  const [isLightMode, setIsLightMode] = useState<boolean>(false);
  const [isMenuOpen, setIsMenuOpen] = useState<boolean>(true);
  const [isDesktopLayout, setIsDesktopLayout] = useState<boolean>(
    typeof window !== 'undefined' ? window.innerWidth >= 1280 : true,
  );
  const [cgpa, setCgpa] = useState<number>(0);
  const [lastYearSubjects, setLastYearSubjects] = useState<LastYearSubject[]>([]);
  const [certificates, setCertificates] = useState<UploadedCertificate[]>([]);

  // API Queries
  const meQuery = useQuery<StudentProfile>({
    queryKey: ['student', 'me'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.ME)).data,
    select: (raw) => adaptStudentProfile(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const eligibilityQuery = useQuery<StudentEligibility>({
    queryKey: ['student', 'eligibility'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.ELIGIBILITY)).data,
    select: (raw) => adaptStudentEligibility(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const attendanceQuery = useQuery<StudentPortalAttendanceRow[]>({
    queryKey: ['student', 'attendance'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.ATTENDANCE)).data,
    select: (raw) => adaptStudentPortalAttendanceRows(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const odQuery = useQuery<StudentODRequest[]>({
    queryKey: ['student', 'od-requests'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.OD_REQUESTS)).data,
    select: (raw) => adaptStudentODRequests(raw),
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

  // Fetch academic analytics data
  const academicDataQuery = useStudentAcademicAnalytics();

  // Find current student's academic data
  const myAcademicData = useMemo<StudentAcademicRecord | null>(() => {
    if (!meQuery.data?.roll_number || !academicDataQuery.data?.students) return null;

    const rollNumber = meQuery.data.roll_number.toUpperCase().replace(/[^A-Z0-9]/g, '');
    return (
      academicDataQuery.data.students.find(
        (s) => s.rollNumber.toUpperCase().replace(/[^A-Z0-9]/g, '') === rollNumber,
      ) || null
    );
  }, [meQuery.data, academicDataQuery.data]);

  // Load saved data from localStorage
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
        // Keep defaults if parse fails
      }
    }

    if (savedCertificates) {
      try {
        const parsed = JSON.parse(savedCertificates) as UploadedCertificate[];
        if (Array.isArray(parsed)) setCertificates(parsed);
      } catch {
        // Keep defaults if parse fails
      }
    }
  }, []);

  // Handle responsive layout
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

  // Save to localStorage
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

  // Styling classes
  const cardToneClass = isLightMode ? '!bg-white/95 !border-slate-200/80 !shadow-sm' : '';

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

  // Computed values
  const sessionStats = useMemo(() => {
    const rows = attendanceQuery.data ?? [];
    const totalSessions = rows.reduce((sum, row) => sum + toSafeNumber(row.total), 0);
    const attendedSessions = rows.reduce((sum, row) => sum + toSafeNumber(row.attended), 0);
    const missedSessions = Math.max(totalSessions - attendedSessions, 0);
    const atRiskSubjects = rows.filter((row) => toSafeNumber(row.percentage) < 75).length;
    return { totalSessions, attendedSessions, missedSessions, atRiskSubjects };
  }, [attendanceQuery.data]);

  const overall = useMemo(() => {
    const fromEligibility = eligibilityQuery.data?.overall_percentage;
    if (fromEligibility !== undefined && Number.isFinite(fromEligibility)) {
      return Math.round(fromEligibility);
    }
    const rows = attendanceQuery.data ?? [];
    if (!rows.length) return 0;
    const sumPct = rows.reduce((sum, row) => sum + toSafeNumber(row.percentage), 0);
    const avg = sumPct / rows.length;
    return Number.isFinite(avg) ? Math.round(avg) : 0;
  }, [attendanceQuery.data, eligibilityQuery.data]);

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
        percentage: toSafeNumber(row.percentage),
        session_type: 'L' as const,
      }))
      .sort((a, b) => a.percentage - b.percentage);
  }, [attendanceQuery.data]);

  const ltpSubjects = useMemo<LTPSubjectBreakdown[]>(() => {
    const rows = attendanceQuery.data ?? [];
    if (!rows.length) return [];

    return rows.map((row) => {
      const hasLtpFields =
        row.lecture_count !== undefined &&
        row.lecture_attended !== undefined &&
        row.tutorial_count !== undefined &&
        row.tutorial_attended !== undefined &&
        row.practical_count !== undefined &&
        row.practical_attended !== undefined;

      if (hasLtpFields) {
        const lectureTotal = toSafeNumber(row.lecture_count);
        const lectureAttended = toSafeNumber(row.lecture_attended);
        const tutorialTotal = toSafeNumber(row.tutorial_count);
        const tutorialAttended = toSafeNumber(row.tutorial_attended);
        const practicalTotal = toSafeNumber(row.practical_count);
        const practicalAttended = toSafeNumber(row.practical_attended);

        const lecturePercentage = lectureTotal > 0 ? toSafeNumber((lectureAttended / lectureTotal) * 100) : 0;
        const tutorialPercentage = tutorialTotal > 0 ? toSafeNumber((tutorialAttended / tutorialTotal) * 100) : 0;
        const practicalPercentage = practicalTotal > 0 ? toSafeNumber((practicalAttended / practicalTotal) * 100) : 0;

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

  // Render section menu
  const renderSectionMenu = () => (
    <GlassCard className={`p-3 ${isDesktopLayout ? 'sticky top-20' : ''} ${cardToneClass}`}>
      <div className="flex items-center justify-between px-1 pb-2">
        <p className="px-1 text-xs uppercase tracking-wide text-muted">Sections</p>
        <button
          type="button"
          onClick={() => setIsMenuOpen(false)}
          className={
            isLightMode
              ? 'rounded-md border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-100'
              : 'rounded-md border border-white/15 px-2 py-1 text-xs text-primary hover:bg-white/10'
          }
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

  // ── Auth guard: Student Portal bypasses AppLayout, so call checkAuth here ──
  useEffect(() => {
    const { token, role, checkAuth } = useAuthStore.getState();
    if (token && (role === 'student' || !role)) {
      checkAuth().catch(() => {
        // AuthListener will handle redirect
      });
    }
  }, []);

  // Render active section
  const renderSection = () => {
    switch (activeSection) {
      case 'overview':
        if (meQuery.isError) return <QueryError message="Unable to load your profile. Please refresh the page." />;
        if (meQuery.isLoading || attendanceQuery.isLoading) {
          return (
            <div className="space-y-3">
              {Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="h-20 rounded-xl bg-white/5 animate-pulse" />
              ))}
            </div>
          );
        }
        return (
          <OverviewSection
            meData={meQuery.data}
            eligibilityData={eligibilityQuery.data}
            overall={overall}
            sessionStats={sessionStats}
            odSummary={odSummary}
            attendanceBreakdown={attendanceBreakdown}
            isLoading={attendanceQuery.isLoading}
            cardToneClass={cardToneClass}
          />
        );

      case 'attendance':
        if (attendanceQuery.isError) return <QueryError message="Attendance data unavailable. Please try again later." />;
        if (attendanceQuery.isLoading) {
          return (
            <div className="space-y-3">
              {Array.from({ length: 6 }).map((_, i) => (
                <div key={i} className="h-14 rounded-xl bg-white/5 animate-pulse" />
              ))}
            </div>
          );
        }
        return (
          <AttendanceSection
            attendanceData={(attendanceQuery.data ?? []) as AttendanceTableRow[]}
            dailyReportData={dailyReportQuery.data ?? []}
            subjectBarData={subjectBarData}
            ltpSubjects={ltpSubjects}
            isLoading={attendanceQuery.isLoading}
            isDailyLoading={dailyReportQuery.isLoading}
            cardToneClass={cardToneClass}
            inputClass={inputClass}
          />
        );

      case 'performance':
        if (academicDataQuery.isError) return <QueryError message="Performance data could not be loaded." />;
        if (academicDataQuery.isLoading) {
          return (
            <div className="space-y-3">
              {Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="h-16 rounded-xl bg-white/5 animate-pulse" />
              ))}
            </div>
          );
        }
        return (
          <PerformanceSection
            academicData={myAcademicData}
            isLoading={academicDataQuery.isLoading}
            cardToneClass={cardToneClass}
          />
        );

      case 'academics':
        return (
          <AcademicsSection
            cgpa={cgpa}
            setCgpa={setCgpa}
            lastYearSubjects={lastYearSubjects}
            setLastYearSubjects={setLastYearSubjects}
            cardToneClass={cardToneClass}
            inputClass={inputClass}
            removeActionClass={removeActionClass}
          />
        );

      case 'od-requests':
        if (odQuery.isError) return <QueryError message="OD request data unavailable. Please try again." />;
        if (odQuery.isLoading) {
          return (
            <div className="space-y-3">
              {Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="h-14 rounded-xl bg-white/5 animate-pulse" />
              ))}
            </div>
          );
        }
        return (
          <ODRequestsSection
            odRequests={odQuery.data ?? []}
            isLoading={odQuery.isLoading}
            cardToneClass={cardToneClass}
            inputClass={inputClass}
          />
        );

      case 'certificates':
        return (
          <CertificatesSection
            certificates={certificates}
            setCertificates={setCertificates}
            cardToneClass={cardToneClass}
            removeActionClass={removeActionClass}
          />
        );

      default:
        return null;
    }
  };

  return (
    <div
      className={`space-y-6 rounded-2xl p-3 md:p-4 ${
        isLightMode ? 'student-portal-light bg-gradient-to-b from-slate-100 to-slate-50' : ''
      }`}
    >
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <PageHeader title="Student Portal" subtitle="Attendance, eligibility, and academic performance tracking" />
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setIsMenuOpen((prev) => !prev)}
            className={
              isLightMode
                ? 'rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 hover:bg-slate-100'
                : 'rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-sm text-primary hover:bg-white/10'
            }
          >
            {isMenuOpen ? 'Close Menu' : 'Open Menu'}
          </button>
          <button
            type="button"
            onClick={() => setIsLightMode((prev) => !prev)}
            className={
              isLightMode
                ? 'rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 hover:bg-slate-100'
                : 'rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-sm text-primary hover:bg-white/10'
            }
          >
            {isLightMode ? 'Dark Mode' : 'Light Mode'}
          </button>
        </div>
      </div>

      {!isDesktopLayout && (
        <>
          <div
            className={`fixed inset-0 z-40 bg-black/50 backdrop-blur-sm transition-opacity duration-200 ${
              isMenuOpen ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'
            }`}
            onClick={() => setIsMenuOpen(false)}
            aria-hidden="true"
          />
          <aside
            className={`fixed left-3 top-3 bottom-3 z-50 w-[min(21rem,calc(100vw-1.5rem))] transition-transform duration-250 ease-out ${
              isMenuOpen ? 'translate-x-0' : '-translate-x-[110%]'
            }`}
          >
            {renderSectionMenu()}
          </aside>
        </>
      )}

      {/* UI-03: Sticky mobile tab bar — always visible on small screens */}
      {!isDesktopLayout && (
        <nav className="flex gap-2 overflow-x-auto pb-2 sticky top-0 z-30 bg-[#0a0f1e]/80 backdrop-blur-sm -mx-3 px-3 scrollbar-hide">
          {(Object.keys(SECTION_LABELS) as PortalSection[]).map((section) => (
            <button
              key={section}
              type="button"
              onClick={() => setActiveSection(section)}
              className={`flex-none px-3 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition-all
                ${activeSection === section
                  ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/40'
                  : isLightMode
                    ? 'text-slate-600 border border-slate-300 bg-white'
                    : 'text-slate-400 border border-white/10 bg-white/5'
                }`}
            >
              {SECTION_LABELS[section]}
            </button>
          ))}
        </nav>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {isDesktopLayout && isMenuOpen && <aside className="xl:col-span-3">{renderSectionMenu()}</aside>}

        <section className={`min-w-0 ${isDesktopLayout && isMenuOpen ? 'xl:col-span-9' : 'xl:col-span-12'}`}>
          {renderSection()}
        </section>
      </div>
    </div>
  );
}
