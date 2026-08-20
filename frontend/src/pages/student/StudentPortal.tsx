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
  adaptStudentInternalMarks,
  adaptStudentSemesterResults,
  adaptStudentBacklogs,
  adaptStudentMentor,
  adaptStudentHallTicket,
  adaptStudentFeeDues,
  adaptStudentCirculars,
  adaptStudentMOOCs,
  type StudentEligibility,
  type StudentODRequest,
  type StudentProfile,
  type StudentInternalMarks,
  type StudentSemesterResult,
  type StudentBacklog,
  type StudentMentor,
  type StudentHallTicket,
  type StudentFeeDues,
  type StudentCircular,
  type StudentMOOC,
} from '@/api/adapters';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import { useStudentAcademicAnalytics } from '@/hooks/useStudentAcademicAnalytics';
import type { StudentAcademicRecord } from '@/types/studentAcademic';
import type { StudentPortalAttendanceRow } from '@/types/api';
import type { LTPSubjectBreakdown } from '@/components/charts/LTPBreakdown';
import { toSafeNumber } from '@/utils/number';
import {
  LayoutDashboard,
  CalendarCheck,
  BarChart3,
  BookOpenCheck,
  FileText,
  Award,
  CreditCard,
  UserCheck,
  Bell,
  Bot,
  Radio,
  Menu,
  X,
  Sun,
  Moon,
  LogOut,
} from 'lucide-react';
import {
  OverviewSection,
  AttendanceSection,
  PerformanceSection,
  AcademicsSection,
  ODRequestsSection,
  CertificatesSection,
  HallTicketSection,
  FeesSection,
  MentorSection,
  CircularsSection,
  AIAssistantSection,
  BleCheckInModal,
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

const SECTION_ICONS: Record<PortalSection, React.ReactNode> = {
  overview: <LayoutDashboard className="w-4 h-4" />,
  attendance: <CalendarCheck className="w-4 h-4" />,
  performance: <BarChart3 className="w-4 h-4" />,
  academics: <BookOpenCheck className="w-4 h-4" />,
  'od-requests': <FileText className="w-4 h-4" />,
  certificates: <Award className="w-4 h-4" />,
  'hall-ticket': <FileText className="w-4 h-4 text-cyan-400" />,
  fees: <CreditCard className="w-4 h-4 text-emerald-400" />,
  mentor: <UserCheck className="w-4 h-4 text-violet-400" />,
  circulars: <Bell className="w-4 h-4 text-amber-400" />,
  'ai-assistant': <Bot className="w-4 h-4 text-cyan-400" />,
};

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
  const [isBleModalOpen, setIsBleModalOpen] = useState<boolean>(false);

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

  const marksQuery = useQuery<StudentInternalMarks[]>({
    queryKey: ['student', 'marks'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.MARKS)).data,
    select: (raw) => adaptStudentInternalMarks(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const resultsQuery = useQuery<StudentSemesterResult[]>({
    queryKey: ['student', 'results'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.RESULTS)).data,
    select: (raw) => adaptStudentSemesterResults(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const backlogsQuery = useQuery<StudentBacklog[]>({
    queryKey: ['student', 'backlogs'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.BACKLOGS)).data,
    select: (raw) => adaptStudentBacklogs(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const mentorQuery = useQuery<StudentMentor>({
    queryKey: ['student', 'mentor'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.MENTOR)).data,
    select: (raw) => adaptStudentMentor(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const hallTicketQuery = useQuery<StudentHallTicket>({
    queryKey: ['student', 'hall-ticket'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.HALL_TICKET)).data,
    select: (raw) => adaptStudentHallTicket(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const feesQuery = useQuery<StudentFeeDues>({
    queryKey: ['student', 'fees'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.FEES)).data,
    select: (raw) => adaptStudentFeeDues(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const circularsQuery = useQuery<StudentCircular[]>({
    queryKey: ['student', 'circulars'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.CIRCULARS)).data,
    select: (raw) => adaptStudentCirculars(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const moocQuery = useQuery<StudentMOOC[]>({
    queryKey: ['student', 'mooc'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.MOOC)).data,
    select: (raw) => adaptStudentMOOCs(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  // Academic analytics
  const academicDataQuery = useStudentAcademicAnalytics();

  const myAcademicData = useMemo<StudentAcademicRecord | null>(() => {
    if (!meQuery.data?.roll_number || !academicDataQuery.data?.students) return null;

    const rollNumber = meQuery.data.roll_number.toUpperCase().replace(/[^A-Z0-9]/g, '');
    return (
      academicDataQuery.data.students.find(
        (s) => s.rollNumber.toUpperCase().replace(/[^A-Z0-9]/g, '') === rollNumber,
      ) || null
    );
  }, [meQuery.data, academicDataQuery.data]);

  // Load saved local items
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
        // Fallback
      }
    }

    if (savedCertificates) {
      try {
        const parsed = JSON.parse(savedCertificates) as UploadedCertificate[];
        if (Array.isArray(parsed)) setCertificates(parsed);
      } catch {
        // Fallback
      }
    }
  }, []);

  // Responsive layout listener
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

  // Save changes to localStorage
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

  // Auth guard check
  useEffect(() => {
    const { token, role, checkAuth } = useAuthStore.getState();
    if (token && (role === 'student' || !role)) {
      checkAuth().catch(() => { });
    }
  }, []);

  // Styles
  const cardToneClass = isLightMode ? '!bg-white/95 !border-slate-200/80 !shadow-sm text-slate-900' : '';

  const inputClass = isLightMode
    ? 'bg-white border border-slate-300 rounded-lg px-3 py-2 text-sm text-slate-900 placeholder:text-slate-500 focus:ring-2 focus:ring-cyan-500 focus:outline-none'
    : 'bg-[#0a0f1e]/80 border border-white/10 rounded-lg px-3 py-2 text-sm text-primary placeholder:text-slate-500 focus:ring-2 focus:ring-cyan-500 focus:outline-none';

  const removeActionClass = isLightMode
    ? 'text-xs text-rose-700 hover:text-rose-600 font-semibold cursor-pointer'
    : 'text-xs text-rose-300 hover:text-rose-200 font-semibold cursor-pointer';

  const sectionButtonClass = (active: boolean): string => {
    if (active) {
      return isLightMode
        ? 'w-full flex items-center gap-2.5 rounded-xl border px-3.5 py-3 text-xs font-sora font-semibold transition-all border-cyan-500/60 bg-cyan-50 text-cyan-700 shadow-sm cursor-pointer'
        : 'w-full flex items-center gap-2.5 rounded-xl border px-3.5 py-3 text-xs font-sora font-semibold transition-all border-cyan-500/40 bg-cyan-500/20 text-cyan-400 shadow-lg shadow-cyan-950/20 cursor-pointer';
    }

    return isLightMode
      ? 'w-full flex items-center gap-2.5 rounded-xl border px-3.5 py-3 text-xs font-sora font-medium transition-all border-slate-200 bg-white text-slate-700 hover:text-slate-900 hover:bg-slate-100 cursor-pointer'
      : 'w-full flex items-center gap-2.5 rounded-xl border px-3.5 py-3 text-xs font-sora font-medium transition-all border-white/5 bg-white/5 text-slate-400 hover:text-slate-100 hover:bg-white/10 cursor-pointer';
  };

  const handleSectionSelect = (section: PortalSection) => {
    setActiveSection(section);
    if (!isDesktopLayout) {
      setIsMenuOpen(false);
    }
  };

  // Computations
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

        return {
          subject: row.subject_name,
          lecture: {
            attended: lectureAttended,
            total: lectureTotal,
            percentage: lectureTotal > 0 ? toSafeNumber((lectureAttended / lectureTotal) * 100) : 0,
          },
          tutorial: {
            attended: tutorialAttended,
            total: tutorialTotal,
            percentage: tutorialTotal > 0 ? toSafeNumber((tutorialAttended / tutorialTotal) * 100) : 0,
          },
          practical: {
            attended: practicalAttended,
            total: practicalTotal,
            percentage: practicalTotal > 0 ? toSafeNumber((practicalAttended / practicalTotal) * 100) : 0,
          },
        };
      }

      return {
        subject: row.subject_name,
        pendingApiField: true,
        lecture: { attended: row.attended, total: row.total, percentage: row.percentage },
        tutorial: { attended: row.attended, total: row.total, percentage: row.percentage },
        practical: { attended: row.attended, total: row.total, percentage: row.percentage },
      };
    });
  }, [attendanceQuery.data]);

  const attendanceBreakdown = useMemo(() => {
    return {
      present: sessionStats.attendedSessions,
      absent: sessionStats.missedSessions,
    };
  }, [sessionStats]);

  // Sidebar section menu
  const renderSectionMenu = () => (
    <GlassCard className={`p-3 space-y-2 ${isDesktopLayout ? 'sticky top-20' : ''} ${cardToneClass}`}>
      <div className="flex items-center justify-between px-2 pb-2 border-b border-white/10">
        <p className="text-[10px] uppercase font-sora font-bold tracking-wider text-muted">Portal Navigation</p>
        {!isDesktopLayout && (
          <button
            type="button"
            onClick={() => setIsMenuOpen(false)}
            className="text-slate-400 hover:text-white cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      <nav className="space-y-1.5">
        {(Object.keys(SECTION_LABELS) as PortalSection[]).map((section) => (
          <button
            key={section}
            type="button"
            onClick={() => handleSectionSelect(section)}
            className={sectionButtonClass(activeSection === section)}
          >
            {SECTION_ICONS[section]}
            <span className="truncate">{SECTION_LABELS[section]}</span>
          </button>
        ))}
      </nav>
    </GlassCard>
  );

  // Render active section component
  const renderSection = () => {
    switch (activeSection) {
      case 'overview':
        if (meQuery.isError) return <QueryError message="Unable to load profile. Please refresh." />;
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
            onNavigateSection={setActiveSection}
            onOpenBleCheckIn={() => setIsBleModalOpen(true)}
          />
        );

      case 'attendance':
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
            internalMarks={marksQuery.data}
            semesterResults={resultsQuery.data}
            backlogs={backlogsQuery.data}
            isLoading={marksQuery.isLoading}
            cardToneClass={cardToneClass}
            inputClass={inputClass}
            removeActionClass={removeActionClass}
          />
        );

      case 'od-requests':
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
            moocCourses={moocQuery.data}
            certificates={certificates}
            setCertificates={setCertificates}
            isLoading={moocQuery.isLoading}
            cardToneClass={cardToneClass}
            removeActionClass={removeActionClass}
          />
        );

      case 'hall-ticket':
        return (
          <HallTicketSection
            hallTicket={hallTicketQuery.data}
            isLoading={hallTicketQuery.isLoading}
            cardToneClass={cardToneClass}
          />
        );

      case 'fees':
        return (
          <FeesSection
            feeData={feesQuery.data}
            isLoading={feesQuery.isLoading}
            cardToneClass={cardToneClass}
            inputClass={inputClass}
            refetchFees={feesQuery.refetch}
          />
        );

      case 'mentor':
        return (
          <MentorSection
            mentorData={mentorQuery.data}
            isLoading={mentorQuery.isLoading}
            cardToneClass={cardToneClass}
            inputClass={inputClass}
          />
        );

      case 'circulars':
        return (
          <CircularsSection
            circulars={circularsQuery.data}
            isLoading={circularsQuery.isLoading}
            cardToneClass={cardToneClass}
            inputClass={inputClass}
          />
        );

      case 'ai-assistant':
        return <AIAssistantSection cardToneClass={cardToneClass} inputClass={inputClass} />;

      default:
        return null;
    }
  };

  return (
    <div
      className={`space-y-6 rounded-2xl p-3 md:p-6 transition-colors duration-300 min-h-screen ${isLightMode
          ? 'student-portal-light bg-gradient-to-b from-slate-100 via-slate-50 to-slate-100 text-slate-900'
          : 'bg-[#0a0f1e] text-slate-100'
        }`}
    >
      {/* Top Header Bar */}
      <div className="flex flex-col md:flex-row md:items-start justify-between gap-6 border-b border-white/10 pb-6">
        <div className="flex-1">
          <PageHeader
            title="SmartClass Student Portal"
            subtitle="Real-time attendance, internal marks, hall tickets, fees, and AI assistant"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {/* BLE Live Check-In Launcher */}
          <button
            type="button"
            onClick={() => setIsBleModalOpen(true)}
            className="flex items-center gap-1.5 rounded-xl border border-cyan-500/40 bg-cyan-500/10 px-3 py-2 text-xs font-sora font-semibold text-cyan-400 hover:bg-cyan-500/20 cursor-pointer transition-all"
          >
            <Radio className="w-4 h-4 animate-pulse" />
            <span>BLE Check-In</span>
          </button>

          {/* Theme Toggle Button */}
          <button
            type="button"
            onClick={() => setIsLightMode((prev) => !prev)}
            className={
              isLightMode
                ? 'flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 cursor-pointer transition-all'
                : 'flex items-center gap-1.5 rounded-xl border-2 border-amber-500 bg-amber-500/20 px-3 py-2 text-xs font-semibold text-amber-200 hover:bg-amber-500/30 cursor-pointer transition-all shadow-lg'
            }
          >
            {isLightMode ? (
              <>
                <Moon className="w-4 h-4 text-violet-600" /> Dark Mode
              </>
            ) : (
              <>
                <Sun className="w-4 h-4 text-amber-400" /> Light Mode
              </>
            )}
          </button>

          {/* Mobile Drawer Trigger */}
          {!isDesktopLayout && (
            <button
              type="button"
              onClick={() => setIsMenuOpen((prev) => !prev)}
              className="flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-xs font-semibold text-cyan-400 hover:bg-white/10 cursor-pointer"
            >
              <Menu className="w-4 h-4" />
              <span>Menu</span>
            </button>
          )}

          {/* Logout */}
          <button
            type="button"
            onClick={() => useAuthStore.getState().logout()}
            className="flex items-center gap-1.5 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs font-semibold text-rose-400 hover:bg-rose-500/20 cursor-pointer"
          >
            <LogOut className="w-4 h-4" />
            <span>Logout</span>
          </button>
        </div>
      </div>

      {/* Off-canvas mobile menu drawer overlay */}
      {!isDesktopLayout && (
        <>
          <div
            className={`fixed inset-0 z-40 bg-black/60 backdrop-blur-md transition-opacity duration-200 ${isMenuOpen ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'
              }`}
            onClick={() => setIsMenuOpen(false)}
            aria-hidden="true"
          />
          <aside
            className={`fixed left-3 top-3 bottom-3 z-50 w-[min(21rem,calc(100vw-1.5rem))] transition-transform duration-250 ease-out ${isMenuOpen ? 'translate-x-0' : '-translate-x-[110%]'
              }`}
          >
            {renderSectionMenu()}
          </aside>
        </>
      )}

      {/* Mobile Sticky Horizontal Pill Slider */}
      {!isDesktopLayout && (
        <nav className="flex gap-2 overflow-x-auto pb-2 sticky top-0 z-30 bg-[#0a0f1e]/90 backdrop-blur-md -mx-3 px-3 scrollbar-hide border-b border-white/10">
          {(Object.keys(SECTION_LABELS) as PortalSection[]).map((section) => (
            <button
              key={section}
              type="button"
              onClick={() => setActiveSection(section)}
              className={`flex items-center gap-1.5 flex-none px-3.5 py-2 rounded-full text-xs font-sora font-semibold whitespace-nowrap transition-all cursor-pointer ${activeSection === section
                  ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 shadow-lg shadow-cyan-950/30'
                  : isLightMode
                    ? 'text-slate-600 border border-slate-300 bg-white'
                    : 'text-slate-400 border border-white/10 bg-white/5'
                }`}
            >
              {SECTION_ICONS[section]}
              <span>{SECTION_LABELS[section]}</span>
            </button>
          ))}
        </nav>
      )}

      {/* Main Grid Layout */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        {isDesktopLayout && isMenuOpen && <aside className="xl:col-span-3">{renderSectionMenu()}</aside>}

        <section className={`min-w-0 ${isDesktopLayout && isMenuOpen ? 'xl:col-span-9' : 'xl:col-span-12'}`}>
          {renderSection()}
        </section>
      </div>

      {/* Edge BLE Check-In Modal */}
      <BleCheckInModal isOpen={isBleModalOpen} onClose={() => setIsBleModalOpen(false)} />
    </div>
  );
}
