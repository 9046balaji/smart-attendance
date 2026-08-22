import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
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
  type StudentMOOC,
} from '@/api/adapters';
import { useStudentAcademicAnalytics } from '@/hooks/useStudentAcademicAnalytics';
import { useUIStore } from '@/store/uiStore';
import type { StudentAcademicRecord } from '@/types/studentAcademic';
import type { StudentPortalAttendanceRow } from '@/types/api';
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
  LogOut,
  ShieldCheck,
  Search,
  PanelLeftClose,
  PanelLeft,
  ChevronRight,
  Sun,
  Moon,
  RefreshCw,
  Settings,
  Camera,
  Scale,
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

// Page Views & Modules
import DashboardPage from './DashboardPage';
import HistoryPage from './HistoryPage';
import ProfilePage from './ProfilePage';
import NotificationsPage from './NotificationsPage';
import CoCurricularModule from './components/activities/CoCurricularModule';
import ProgressAnalyticsModule from './components/analytics/ProgressAnalyticsModule';
import AssignmentsTracker from './components/academics/AssignmentsTracker';
import FaceRegistrationWizard from './components/onboarding/FaceRegistrationWizard';
import DisputeTrackerModal from './components/attendance/DisputeTrackerModal';
import SyncQueueDrawer, { OfflineBanner } from './components/offline/SyncQueueDrawer';
import SettingsHelpModal from './components/settings/SettingsHelpModal';

// Component Sections
import {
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

import type { UploadedCertificate, PortalSection } from './types';
import { SECTION_LABELS } from './types';

const SECTION_ICONS: Record<PortalSection, React.ReactNode> = {
  overview: <LayoutDashboard className="w-4 h-4" />,
  attendance: <CalendarCheck className="w-4 h-4" />,
  performance: <BarChart3 className="w-4 h-4" />,
  academics: <BookOpenCheck className="w-4 h-4" />,
  'od-requests': <FileText className="w-4 h-4" />,
  certificates: <Award className="w-4 h-4" />,
  'hall-ticket': <FileText className="w-4 h-4 text-[#0ea5e9]" />,
  fees: <CreditCard className="w-4 h-4 text-[#10b981]" />,
  mentor: <UserCheck className="w-4 h-4 text-[#6366f1]" />,
  circulars: <Bell className="w-4 h-4 text-amber-500" />,
  'ai-assistant': <Bot className="w-4 h-4 text-[#0ea5e9]" />,
};

export default function StudentPortal() {
  const [activeSection, setActiveSection] = useState<PortalSection>('overview');
  const [isLoadingScreen, setIsLoadingScreen] = useState<boolean>(true);
  const [loadingProgress, setLoadingProgress] = useState<number>(0);
  const [isSidebarOpen, setIsSidebarOpen] = useState<boolean>(true);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState<boolean>(false);
  const [searchQuery, setSearchQuery] = useState<string>('');

  const { theme, toggleTheme, setTheme } = useUIStore();

  const [certificates, setCertificates] = useState<UploadedCertificate[]>([]);
  const [isBleModalOpen, setIsBleModalOpen] = useState<boolean>(false);

  // Modals state
  const [isWizardOpen, setIsWizardOpen] = useState<boolean>(false);
  const [isDisputeOpen, setIsDisputeOpen] = useState<boolean>(false);
  const [isSyncOpen, setIsSyncOpen] = useState<boolean>(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState<boolean>(false);

  // Sync theme class on mount
  useEffect(() => {
    setTheme(theme);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Initial Loading progress
  useEffect(() => {
    const timer = setInterval(() => {
      setLoadingProgress((prev) => {
        if (prev >= 100) {
          clearInterval(timer);
          setTimeout(() => setIsLoadingScreen(false), 200);
          return 100;
        }
        return prev + 25;
      });
    }, 100);

    return () => clearInterval(timer);
  }, []);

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

  const moocQuery = useQuery<StudentMOOC[]>({
    queryKey: ['student', 'mooc'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.MOOC)).data,
    select: (raw) => adaptStudentMOOCs(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const academicDataQuery = useStudentAcademicAnalytics();

  const myAcademicData = useMemo<StudentAcademicRecord | null>(() => {
    if (!meQuery.data?.roll_number || !academicDataQuery.data?.students) return null;
    const rollNumber = meQuery.data.roll_number.toUpperCase().replace(/[^A-Z0-9]/g, '');
    return (
      academicDataQuery.data.students.find(
        (s) => s.rollNumber.toUpperCase().replace(/[^A-Z0-9]/g, '') === rollNumber
      ) || null
    );
  }, [meQuery.data, academicDataQuery.data]);

  const overall = useMemo(() => {
    const fromEligibility = eligibilityQuery.data?.overall_percentage;
    if (fromEligibility !== undefined && Number.isFinite(fromEligibility)) {
      return Math.round(fromEligibility);
    }
    const rows = attendanceQuery.data ?? [];
    if (!rows.length) return 84.5;
    const sumPct = rows.reduce((sum, row) => sum + toSafeNumber(row.percentage), 0);
    const avg = sumPct / rows.length;
    return Number.isFinite(avg) ? Math.round(avg * 10) / 10 : 84.5;
  }, [attendanceQuery.data, eligibilityQuery.data]);

  const cardToneClass = '';
  const inputClass =
    'bg-slate-100 dark:bg-slate-900/90 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-xs font-mono text-slate-900 dark:text-white placeholder:text-slate-500 focus:border-cyan-400 focus:outline-none';
  const removeActionClass = 'text-xs text-rose-500 dark:text-rose-400 hover:underline font-mono cursor-pointer';

  const navigate = useNavigate();
  const { logout } = useAuthStore();

  const [time, setTime] = useState('');
  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      setTime(
        now.toLocaleTimeString('en-US', {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
          hour12: false,
        })
      );
    };
    updateTime();
    const interval = setInterval(updateTime, 1000);
    return () => clearInterval(interval);
  }, []);

  const handleLogout = async () => {
    await logout();
    navigate('/login?tab=student', { replace: true });
  };

  const navCategories = [
    {
      title: 'Academics & Analytics',
      items: [
        { id: 'overview' as PortalSection, label: 'Dashboard', icon: <LayoutDashboard className="w-4 h-4" /> },
        { id: 'academics' as PortalSection, label: 'Marks & Syllabus', icon: <BookOpenCheck className="w-4 h-4" /> },
        { id: 'performance' as PortalSection, label: 'Academic Progress', icon: <BarChart3 className="w-4 h-4" /> },
      ],
    },
    {
      title: 'Attendance & Vision',
      items: [
        { id: 'attendance' as PortalSection, label: 'Attendance Ledger', icon: <CalendarCheck className="w-4 h-4" /> },
        { id: 'certificates' as PortalSection, label: 'Co-Curricular & Hackathons', icon: <Award className="w-4 h-4" /> },
      ],
    },
    {
      title: 'Exams & Administration',
      items: [
        { id: 'hall-ticket' as PortalSection, label: 'Hall Ticket & Seating', icon: <FileText className="w-4 h-4 text-cyan-400" /> },
        { id: 'fees' as PortalSection, label: 'Fee Dues & Receipts', icon: <CreditCard className="w-4 h-4 text-emerald-400" /> },
        { id: 'od-requests' as PortalSection, label: 'OD & Leave Requests', icon: <FileText className="w-4 h-4 text-amber-400" /> },
      ],
    },
    {
      title: 'Support & AI',
      items: [
        { id: 'ai-assistant' as PortalSection, label: 'SmartClass AI Bot', icon: <Bot className="w-4 h-4 text-cyan-400" /> },
        { id: 'mentor' as PortalSection, label: 'Faculty Mentor Desk', icon: <UserCheck className="w-4 h-4 text-indigo-400" /> },
        { id: 'circulars' as PortalSection, label: 'Circulars & Notices', icon: <Bell className="w-4 h-4 text-amber-400" /> },
      ],
    },
  ];

  const sectionButtonClass = (active: boolean): string => {
    if (active) {
      return 'w-full flex items-center gap-3 rounded-xl border px-3.5 py-2.5 text-xs font-sora font-semibold transition-all duration-200 border-cyan-400/40 bg-cyan-500/10 text-cyan-700 dark:text-cyan-400 shadow-xs cursor-pointer relative';
    }
    return 'w-full flex items-center gap-3 rounded-xl border px-3.5 py-2.5 text-xs font-sora font-medium transition-all duration-200 border-transparent text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100 hover:bg-slate-200/60 dark:hover:bg-white/5 cursor-pointer';
  };

  const handleSectionSelect = (section: PortalSection) => {
    setActiveSection(section);
    setIsMobileMenuOpen(false);
  };

  // Render Sidebar Navigation
  const renderSidebarNav = (collapsed = false) => (
    <div className="flex flex-col h-full bg-white/90 dark:bg-[#0a0f1e]/95 backdrop-blur-2xl border-r border-slate-200 dark:border-white/10 p-3 space-y-4">
      {/* Sidebar Header Brand */}
      <div className="flex items-center justify-between px-2 py-2 border-b border-slate-200 dark:border-white/10">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-indigo-500 to-cyan-400 p-0.5 shadow-md shadow-indigo-500/20">
            <div className="w-full h-full bg-white dark:bg-[#070a14] rounded-[10px] flex items-center justify-center">
              <ShieldCheck className="w-5 h-5 text-cyan-400" />
            </div>
          </div>
          {!collapsed && (
            <div>
              <h3 className="text-xs font-bold font-sora text-slate-900 dark:text-white tracking-tight">SMARTCLASS AI</h3>
              <p className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">Student Intelligence</p>
            </div>
          )}
        </div>

        {/* Toggle Button Inside Sidebar Header */}
        <button
          type="button"
          onClick={() => setIsSidebarOpen(!isSidebarOpen)}
          className="hidden xl:flex items-center justify-center w-7 h-7 rounded-lg text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer transition-colors"
          title={isSidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
        >
          {isSidebarOpen ? <PanelLeftClose className="w-4 h-4" /> : <PanelLeft className="w-4 h-4" />}
        </button>
      </div>

      {/* Navigation Links Grouped by Category */}
      <nav className="flex-1 space-y-4 overflow-y-auto scrollbar-thin scrollbar-thumb-slate-300 dark:scrollbar-thumb-white/10 pr-1">
        {navCategories.map((cat, catIdx) => (
          <div key={catIdx} className="space-y-1">
            {!collapsed && (
              <p className="px-3 text-[10px] font-mono font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                {cat.title}
              </p>
            )}
            {cat.items.map((item) => {
              const isActive = activeSection === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleSectionSelect(item.id)}
                  title={item.label}
                  className={sectionButtonClass(isActive)}
                >
                  <div className="shrink-0">{item.icon}</div>
                  {!collapsed && <span className="truncate">{item.label}</span>}
                  {isActive && !collapsed && (
                    <motion.div
                      layoutId="studentNavActive"
                      className="absolute left-0 top-1.5 bottom-1.5 w-1 bg-cyan-400 rounded-r-full"
                    />
                  )}
                </button>
              );
            })}
          </div>
        ))}
      </nav>

      {/* Quick Face Onboarding Wizard Trigger */}
      {!collapsed && (
        <div className="p-3 rounded-2xl bg-gradient-to-r from-indigo-500/10 to-cyan-500/10 border border-cyan-500/20 text-xs font-mono space-y-2">
          <div className="font-bold font-sora text-slate-900 dark:text-white flex items-center gap-1.5">
            <Camera className="w-4 h-4 text-cyan-400" /> Face Biometrics
          </div>
          <p className="text-[11px] text-slate-500 dark:text-slate-400">SCRFD AI Recognition Profile</p>
          <button
            type="button"
            onClick={() => setIsWizardOpen(true)}
            className="w-full py-1.5 rounded-lg bg-gradient-to-r from-indigo-500 to-cyan-500 text-white font-sora font-semibold text-[11px] cursor-pointer hover:opacity-90 transition-opacity shadow-xs"
          >
            Update Photo Embeddings
          </button>
        </div>
      )}

      {/* Student Profile Quick Tile */}
      {!collapsed && (
        <div className="pt-3 border-t border-slate-200 dark:border-white/10">
          <button
            type="button"
            onClick={() => handleSectionSelect('mentor')}
            className="w-full p-2.5 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 flex items-center justify-between text-xs font-mono text-slate-700 dark:text-slate-300 hover:border-cyan-500/40 cursor-pointer transition-all shadow-xs"
          >
            <div className="flex items-center gap-2.5 truncate">
              <div className="w-8 h-8 rounded-lg bg-cyan-500/20 text-cyan-600 dark:text-cyan-400 flex items-center justify-center font-sora font-bold text-xs shrink-0">
                {meQuery.data?.name?.charAt(0) || 'S'}
              </div>
              <div className="text-left truncate">
                <div className="text-slate-900 dark:text-white font-bold truncate font-sora">{meQuery.data?.name || 'Student Portal'}</div>
                <div className="text-[10px] text-cyan-600 dark:text-cyan-400 font-mono font-bold">{meQuery.data?.roll_number || '22CS1A0541'}</div>
              </div>
            </div>
            <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" />
          </button>
        </div>
      )}
    </div>
  );

  const renderSection = () => {
    switch (activeSection) {
      case 'overview':
        return (
          <DashboardPage
            studentName={meQuery.data?.name || 'Balaji R'}
            overallAttendance={overall}
            onNavigateNotifications={() => setActiveSection('circulars')}
            onNavigateSection={(section) => setActiveSection(section as PortalSection)}
          />
        );

      case 'attendance':
        return (
          <div className="space-y-6">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-sora font-bold text-slate-900 dark:text-white">Attendance Log & Disputes</h2>
              <button
                type="button"
                onClick={() => setIsDisputeOpen(true)}
                className="px-4 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs cursor-pointer shadow-md"
              >
                <Scale className="w-4 h-4 inline mr-1.5" /> Raise Attendance Dispute
              </button>
            </div>
            <HistoryPage />
          </div>
        );

      case 'performance':
        return (
          <div className="space-y-6">
            <ProgressAnalyticsModule />
            <PerformanceSection
              academicData={myAcademicData}
              isLoading={academicDataQuery.isLoading}
              cardToneClass={cardToneClass}
            />
          </div>
        );

      case 'academics':
        return (
          <div className="space-y-6">
            <AssignmentsTracker />
            <AcademicsSection
              internalMarks={marksQuery.data}
              semesterResults={resultsQuery.data}
              backlogs={backlogsQuery.data}
              isLoading={marksQuery.isLoading}
              cardToneClass={cardToneClass}
              inputClass={inputClass}
              removeActionClass={removeActionClass}
            />
          </div>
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
          <div className="space-y-6">
            <CoCurricularModule />
            <CertificatesSection
              moocCourses={moocQuery.data}
              certificates={certificates}
              setCertificates={setCertificates}
              isLoading={moocQuery.isLoading}
              cardToneClass={cardToneClass}
              removeActionClass={removeActionClass}
            />
          </div>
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
          <div className="space-y-6">
            <ProfilePage />
            <MentorSection
              mentorData={mentorQuery.data}
              isLoading={mentorQuery.isLoading}
              cardToneClass={cardToneClass}
              inputClass={inputClass}
            />
          </div>
        );

      case 'circulars':
        return (
          <div className="space-y-6">
            <NotificationsPage />
            <CircularsSection
              circulars={undefined}
              isLoading={false}
              cardToneClass={cardToneClass}
              inputClass={inputClass}
            />
          </div>
        );

      case 'ai-assistant':
        return <AIAssistantSection cardToneClass={cardToneClass} inputClass={inputClass} />;

      default:
        return <DashboardPage overallAttendance={overall} />;
    }
  };

  if (isLoadingScreen) {
    return (
      <div className="fixed inset-0 z-50 bg-slate-50 dark:bg-[#070a14] flex flex-col items-center justify-center text-center p-6">
        <motion.div
          initial={{ scale: 0.8, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          className="relative mb-6"
        >
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-tr from-[#6366f1] to-[#0ea5e9] p-0.5 shadow-xl shadow-[#6366f1]/30">
            <div className="w-full h-full bg-white dark:bg-[#070a14] rounded-[14px] flex items-center justify-center">
              <ShieldCheck className="w-8 h-8 text-[#0ea5e9] animate-pulse" />
            </div>
          </div>
        </motion.div>

        <h1 className="text-xl font-bold font-sora text-slate-900 dark:text-white tracking-tight">SMARTCLASS AI PORTAL</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400 font-mono mt-1">Initializing Edge Biometric Vector Cache...</p>

        <div className="w-56 h-1.5 bg-slate-200 dark:bg-slate-900 rounded-full mt-6 overflow-hidden border border-slate-300 dark:border-slate-800">
          <motion.div
            className="h-full bg-gradient-to-r from-[#6366f1] to-[#0ea5e9]"
            style={{ width: `${loadingProgress}%` }}
            transition={{ duration: 0.2 }}
          />
        </div>
        <span className="text-xs font-mono text-slate-500 mt-2">{loadingProgress}%</span>
      </div>
    );
  }

  return (
    <div className="bg-slate-50 dark:bg-[#070a14] text-slate-900 dark:text-slate-100 h-screen max-h-screen overflow-hidden flex flex-col font-sans transition-colors duration-200">
      {/* Offline Status Banner */}
      <OfflineBanner />

      {/* Top Header Bar */}
      <header className="sticky top-0 z-40 bg-white/90 dark:bg-[#0a0f1e]/90 backdrop-blur-2xl border-b border-slate-200 dark:border-white/10 px-4 py-3 shadow-xs">
        <div className="flex items-center justify-between gap-4 max-w-[1920px] mx-auto">
          {/* Left: Sidebar Toggle + Brand / Breadcrumb */}
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setIsSidebarOpen(!isSidebarOpen)}
              className="hidden xl:flex items-center justify-center p-2 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white cursor-pointer transition-all"
              title="Toggle Sidebar Navigation"
            >
              <PanelLeft className="w-4 h-4 text-cyan-400" />
            </button>

            <button
              type="button"
              onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)}
              className="xl:hidden flex items-center justify-center p-2 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 cursor-pointer"
            >
              <Menu className="w-5 h-5 text-cyan-400" />
            </button>

            <div className="flex items-center gap-2">
              <span className="text-xs font-mono font-semibold text-slate-500 dark:text-slate-400 hidden sm:inline">SmartClass</span>
              <span className="text-slate-400 dark:text-slate-600 hidden sm:inline">/</span>
              <span className="text-xs font-sora font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                {SECTION_ICONS[activeSection]}
                <span>{SECTION_LABELS[activeSection]}</span>
              </span>
            </div>
          </div>

          {/* Middle: Universal Search Bar & Live Digital Clock */}
          <div className="hidden md:flex items-center gap-4 flex-1 max-w-lg">
            <div className="flex items-center flex-1 relative">
              <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400 dark:text-slate-500" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search subjects, attendance, hall ticket..."
                className="w-full bg-slate-100 dark:bg-slate-900/80 border border-slate-200 dark:border-white/10 rounded-xl py-1.5 pl-10 pr-9 text-xs text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:border-cyan-400 transition-colors"
              />
              <span className="absolute right-3 top-1/2 -translate-y-1/2 px-1.5 py-0.5 rounded text-[10px] font-mono bg-slate-200 dark:bg-white/10 text-slate-500 dark:text-slate-400">
                /
              </span>
            </div>

            {/* Live IST Clock & Biometric Badge */}
            <div className="hidden lg:flex items-center gap-2 shrink-0">
              <div className="px-3 py-1.5 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 font-mono text-xs text-slate-700 dark:text-slate-300 flex items-center gap-1.5 shadow-xs">
                <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                <span>{time} IST</span>
              </div>
              <div className="px-3 py-1.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 font-mono text-xs text-emerald-600 dark:text-emerald-400 flex items-center gap-1.5 shadow-xs">
                <ShieldCheck className="w-3.5 h-3.5 text-emerald-500" />
                <span className="font-bold">Biometrics Active</span>
              </div>
            </div>
          </div>

          {/* Right: Controls & Theme Toggle */}
          <div className="flex items-center gap-2 sm:gap-3">
            {/* Sync Drawer Button */}
            <button
              type="button"
              onClick={() => setIsSyncOpen(true)}
              className="p-2 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white cursor-pointer transition-all"
              title="View Offline Sync Queue"
            >
              <RefreshCw className="w-4 h-4 text-cyan-400" />
            </button>

            {/* Settings Modal Button */}
            <button
              type="button"
              onClick={() => setIsSettingsOpen(true)}
              className="p-2 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white cursor-pointer transition-all"
              title="Settings & Support Desk"
            >
              <Settings className="w-4 h-4 text-indigo-400" />
            </button>

            {/* Dark / Light Theme Toggle Button */}
            <button
              type="button"
              onClick={toggleTheme}
              className="p-2 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white cursor-pointer transition-all"
              title={`Switch to ${theme === 'dark' ? 'Light' : 'Dark'} Mode`}
            >
              {theme === 'dark' ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-indigo-600" />}
            </button>

            {/* BLE Check-In */}
            <button
              type="button"
              onClick={() => setIsBleModalOpen(true)}
              className="flex items-center gap-2 px-3 py-1.5 rounded-xl border border-cyan-400/40 bg-cyan-500/10 text-xs font-sora font-semibold text-cyan-700 dark:text-cyan-400 hover:bg-cyan-500/20 cursor-pointer transition-all shadow-xs"
            >
              <Radio className="w-4 h-4 animate-pulse text-cyan-400" />
              <span className="hidden sm:inline">BLE Check-In</span>
            </button>

            {/* Notifications */}
            <button
              type="button"
              onClick={() => handleSectionSelect('circulars')}
              className="relative p-2 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white cursor-pointer transition-all"
            >
              <Bell className="w-4 h-4 text-amber-400" />
              <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-rose-500 text-white font-mono text-[9px] font-bold flex items-center justify-center animate-pulse">
                3
              </span>
            </button>

            {/* Logout */}
            <button
              type="button"
              onClick={handleLogout}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-rose-500/30 bg-rose-500/10 text-xs font-sora font-semibold text-rose-600 dark:text-rose-400 hover:bg-rose-500/20 cursor-pointer transition-all shadow-xs"
            >
              <LogOut className="w-4 h-4" />
              <span className="hidden sm:inline">Logout</span>
            </button>
          </div>
        </div>
      </header>

      {/* Main Body with Sidebar + Content */}
      <div className="flex-1 flex overflow-hidden">
        {/* Desktop Collapsible Sidebar */}
        <aside
          className={`hidden xl:block transition-all duration-300 ease-in-out shrink-0 ${
            isSidebarOpen ? 'w-64' : 'w-20'
          }`}
        >
          {renderSidebarNav(!isSidebarOpen)}
        </aside>

        {/* Mobile Off-Canvas Drawer */}
        <AnimatePresence>
          {isMobileMenuOpen && (
            <>
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="fixed inset-0 z-40 bg-black/60 backdrop-blur-xs xl:hidden"
                onClick={() => setIsMobileMenuOpen(false)}
              />
              <motion.aside
                initial={{ x: '-100%' }}
                animate={{ x: 0 }}
                exit={{ x: '-100%' }}
                transition={{ type: 'spring', damping: 25, stiffness: 250 }}
                className="fixed left-0 top-0 bottom-0 z-50 w-72 xl:hidden"
              >
                {renderSidebarNav(false)}
              </motion.aside>
            </>
          )}
        </AnimatePresence>

        {/* Content View */}
        <main className="flex-1 overflow-y-auto p-4 md:p-8 min-w-0">
          <motion.div
            key={activeSection}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25, ease: 'easeOut' }}
          >
            {renderSection()}
          </motion.div>
        </main>
      </div>

      {/* Edge BLE Check-In Modal */}
      <BleCheckInModal isOpen={isBleModalOpen} onClose={() => setIsBleModalOpen(false)} />

      {/* Face Registration Wizard Modal */}
      <FaceRegistrationWizard isOpen={isWizardOpen} onClose={() => setIsWizardOpen(false)} />

      {/* Attendance Dispute Modal */}
      <DisputeTrackerModal isOpen={isDisputeOpen} onClose={() => setIsDisputeOpen(false)} />

      {/* Offline Sync Queue Drawer */}
      <SyncQueueDrawer isOpen={isSyncOpen} onClose={() => setIsSyncOpen(false)} />

      {/* Settings & Help Modal */}
      <SettingsHelpModal isOpen={isSettingsOpen} onClose={() => setIsSettingsOpen(false)} />
    </div>
  );
}
