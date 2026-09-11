import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { QueryClient, QueryClientProvider, QueryCache } from '@tanstack/react-query';
import { ReactQueryDevtools } from '@tanstack/react-query-devtools';
import { Toaster, toast } from 'react-hot-toast';
import { lazy, Suspense } from 'react';
import { useEffect } from 'react';
import { AppLayout } from '@/components/layout/AppLayout';
import { PrivateRoute } from '@/components/common/PrivateRoute';
import { ErrorBoundary } from '@/components/common/ErrorBoundary';
import { useAuthStore } from '@/store/authStore';
import { useNavigate } from 'react-router-dom';
import { decodeTokenRole } from '@/utils/jwt';
import type { AuthUser, Role } from '@/types/api';
import axios from 'axios';
import { extractErrorDetail } from '@/utils/apiError';

// ─── Lazy Page Imports (Direct File Chunks) ────────────────────────

// ─── auth ────────────────────────────────────────────────────────
const Login = lazy(() => import('@/pages/auth/Login'));

// ─── common (all authenticated roles) ───────────────────────────
const Overview = lazy(() => import('@/pages/common/Overview'));
const Attendance = lazy(() => import('@/pages/common/Attendance'));
const Timetable = lazy(() => import('@/pages/common/Timetable').then(m => ({ default: m.Timetable })));
const Summary = lazy(() => import('@/pages/common/Summary').then(m => ({ default: m.Summary })));
const Analytics = lazy(() => import('@/pages/common/Analytics'));
const StudentAnalytics = lazy(() => import('@/pages/common/StudentAnalytics'));
const StudentReports = lazy(() => import('@/pages/common/StudentReports'));
const NotFound = lazy(() => import('@/pages/common/NotFound').then(m => ({ default: m.NotFound })));

// ─── staff (faculty + admin + superadmin) ────────────────────────
const Sessions = lazy(() => import('@/pages/staff/Sessions'));
const Override = lazy(() => import('@/pages/staff/Override'));
const LeaveOD = lazy(() => import('@/pages/staff/LeaveOD'));
const Compliance = lazy(() => import('@/pages/staff/Compliance'));
const Notifications = lazy(() => import('@/pages/staff/Notifications'));
const SectionAttendanceScannerPage = lazy(() => import('@/pages/staff/SectionAttendanceScannerPage'));

// ─── admin (admin + superadmin) ──────────────────────────────────
const Students = lazy(() => import('@/pages/admin/Students'));
const StudentHierarchy = lazy(() => import('@/pages/admin/StudentHierarchy'));
const Devices = lazy(() => import('@/pages/admin/Devices'));
const MOOC = lazy(() => import('@/pages/admin/MOOC'));
const Users = lazy(() => import('@/pages/admin/Users').then(m => ({ default: m.Users })));
const Audit = lazy(() => import('@/pages/admin/Audit').then(m => ({ default: m.Audit })));
const AgentOps = lazy(() => import('@/pages/admin/AgentOps'));
const Unauthorized = lazy(() => import('@/pages/admin/Unauthorized'));

// ─── student portal (student role only) ──────────────────────────
const StudentPortal = lazy(() => import('@/pages/student/StudentPortal'));

// ─── P2 / P3 Pages ────────────────────────────────────────────────
const MarkAppeal = lazy(() => import('@/pages/staff/MarkAppeal'));
const TimetableAuthor = lazy(() => import('@/pages/admin/TimetableAuthor'));
const FacultyWorkload = lazy(() => import('@/pages/admin/FacultyWorkload'));
const PlacementSync = lazy(() => import('@/pages/admin/PlacementSync'));
const HostelSync = lazy(() => import('@/pages/admin/HostelSync'));
const ArchivalConsole = lazy(() => import('@/pages/admin/ArchivalConsole'));
const CurriculumRegistry = lazy(() => import('@/pages/admin/CurriculumRegistry'));
const SabbaticalRegistry = lazy(() => import('@/pages/admin/SabbaticalRegistry'));
const ExamConsole = lazy(() => import('@/pages/admin/ExamConsole'));
const GrievanceDesk = lazy(() => import('@/pages/admin/GrievanceDesk'));
const ParentPortal = lazy(() => import('@/pages/student/ParentPortal'));
const LibraryGating = lazy(() => import('@/pages/admin/LibraryGating'));
const CampusConfig = lazy(() => import('@/pages/admin/CampusConfig'));

// Loading fallback for Suspense — used when the whole app is loading (pre-auth)
const AppLoadingFallback = () => (
  <div className="bg-[#0a0f1e] min-h-screen flex items-center justify-center">
    <div className="text-center">
      <div className="w-12 h-12 border-4 border-cyan-500/50 border-t-transparent rounded-full animate-spin" />
      <p className="mt-4 text-slate-400 text-sm font-medium">Loading SmartClass...</p>
    </div>
  </div>
);

// Page-level loading fallback — used inside AppLayout so sidebar stays visible
const PageLoadingFallback = () => (
  <div className="flex items-center justify-center min-h-[60vh]">
    <div className="text-center">
      <div className="w-10 h-10 border-4 border-cyan-500/40 border-t-cyan-500 rounded-full animate-spin mx-auto" />
      <p className="mt-3 text-slate-500 dark:text-slate-400 text-sm">Loading page...</p>
    </div>
  </div>
);

// Public route component that redirects authenticated users
const PublicRoute = ({ children }: { children: React.ReactNode }) => {
  const { isAuthenticated, role, token, hasHydrated } = useAuthStore();

  const tokenRole = token ? decodeTokenRole(token) : null;
  const effectiveAuthenticated = isAuthenticated && Boolean(token);
  const effectiveRole = role ?? tokenRole;

  if (!hasHydrated && token) {
    return null;
  }

  if (effectiveAuthenticated && effectiveRole) {
    // Students go to student portal, others go to overview
    return effectiveRole === 'student' 
      ? <Navigate to="/student/portal" replace /> 
      : <Navigate to="/overview" replace />;
  }
  
  return <>{children}</>;
};

// Auth listener for handling logout events
function AuthListener() {
  const navigate = useNavigate();

  useEffect(() => {
    const handleLogout = () => {
      queryClient.clear();
      const currentPath = window.location.pathname;
      const isStudent = currentPath.startsWith('/student') || currentPath.startsWith('/parent');
      navigate(isStudent ? '/login?tab=student' : '/login', { replace: true });
    };
    window.addEventListener('auth:logout', handleLogout);
    return () => window.removeEventListener('auth:logout', handleLogout);
  }, [navigate]);

  return null;
}

const queryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: (error) => {
      if (!axios.isAxiosError(error)) return;

      const status = error.response?.status;
      // Skip 401 (handled by auth interceptor) and 404 (expected/handled locally)
      if (status === 401 || status === 404) return;

      const detail = (error.response?.data as { detail?: unknown })?.detail;

      // A page fires several queries at once, so a role that is blocked from an
      // endpoint produced one identical toast per query — three or four stacked
      // "Required role: …" messages that buried the actual page. Keying the
      // toast by message collapses them into one.
      if (status === 403) {
        toast.error(
          'Your role does not have permission to load this data. Some values may be blank.',
          { id: 'forbidden' }
        );
        return;
      }

      const message = extractErrorDetail(detail, 'Failed to load data. Please refresh.');
      toast.error(message, { id: `query-error:${message}` });
    },
  }),
  defaultOptions: {
    queries: {
      staleTime: 0,
      refetchOnMount: 'always',
      retry: 1,
      refetchOnWindowFocus: false,
      refetchOnReconnect: true,
    },
    mutations: {
      onError: (error) => {
        if (axios.isAxiosError(error) && error.response?.status !== 404) {
          const detail = (error.response?.data as { detail?: unknown })?.detail;
          const message = extractErrorDetail(detail, 'An error occurred. Please try again.');
          toast.error(message, { id: `mutation-error:${message}` });
        }
      },
    },
  },
});

// Demo-mode controls. Lazy + flag-gated so neither the panel nor the fixtures
// reach a production bundle.
const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === '1';
const DemoPanel = lazy(() => import('@/mocks/DemoPanel').then(m => ({ default: m.DemoPanel })));

const DEV_BYPASS_KEY = 'SMARTCLASS_DEV_BYPASS_LOGIN';
const DEV_ROLE_KEY = 'SMARTCLASS_DEV_ROLE';
const DEV_ALLOWED_ROLES: Role[] = ['superadmin', 'admin', 'faculty', 'viewer'];

function resolveDevRole(value: string | null): Role {
  if (value && DEV_ALLOWED_ROLES.includes(value as Role)) {
    return value as Role;
  }
  return 'faculty';
}

function buildDevUser(role: Role): AuthUser {
  return {
    id: `dev-${role}`,
    username: `dev.${role}`,
    displayName: `Dev ${role.charAt(0).toUpperCase()}${role.slice(1)}`,
    role,
    is_active: true,
    permissions: [],
    department: 'CSE',
  };
}

function App() {
  const { hasHydrated, isAuthenticated, token, role, user } = useAuthStore();

  useEffect(() => {
    if (!hasHydrated) {
      return;
    }
    if (window.location.pathname.startsWith('/login')) {
      return;
    }

    // Dev bypass: only runs in development builds; tree-shaken in production.
    if (!import.meta.env.DEV) return;
    if (window.localStorage.getItem(DEV_BYPASS_KEY) !== 'on') {
      return;
    }

    const nextRole = resolveDevRole(window.localStorage.getItem(DEV_ROLE_KEY));

    // In dev mode, bootstrap a local staff session when auth state is empty.
    if (!isAuthenticated && !token) {
      useAuthStore.setState({
        user: buildDevUser(nextRole),
        role: nextRole,
        isAuthenticated: true,
        isLoading: false,
      });
      return;
    }

    if (isAuthenticated && !token && role && !user) {
      useAuthStore.setState({ user: buildDevUser(role) });
    }
  }, [hasHydrated, isAuthenticated, role, token, user]);

  return (
    <BrowserRouter>
      <QueryClientProvider client={queryClient}>
        <AuthListener />
        {/* Outer safety net for failures above the layout (routing, providers).
            Page-level errors are caught by the route-scoped boundary inside
            AppLayout, which keeps the sidebar and header alive. */}
        <ErrorBoundary variant="page">
          <Suspense fallback={<AppLoadingFallback />}>
            <Routes>
              {/* ── Public Routes ── */}
              <Route path="/login" element={
                <PublicRoute>
                  <Login />
                </PublicRoute>
              } />
              
              {/* ── Student Portal (special layout — no sidebar) ── */}
              {/* T7.3 — the portal's 11 sections live in the URL, not in
                  component state. Two entries rather than an optional param so
                  the bare /student/portal keeps working for every existing link,
                  bookmark and redirect (PrivateRoute's own redirectTo included). */}
              <Route path="/student/portal" element={
                <PrivateRoute pageId="student/portal" redirectTo="/login?tab=student">
                  <StudentPortal />
                </PrivateRoute>
              } />
              <Route path="/student/portal/:section" element={
                <PrivateRoute pageId="student/portal" redirectTo="/login?tab=student">
                  <StudentPortal />
                </PrivateRoute>
              } />

              {/* ── Parent Portal (special layout — no sidebar) ── */}
              <Route path="/parent/portal" element={<ParentPortal />} />
              
              {/* ── Main App (with AppLayout sidebar shell) ── */}
              <Route element={<PrivateRoute><AppLayout /></PrivateRoute>}>
                <Route index element={<Navigate to="/overview" replace />} />
                <Route path="/" element={<Navigate to="/overview" replace />} />
                
                {/* All authenticated users — wrapped in per-page Suspense so sidebar stays visible */}
                <Route path="/overview" element={<Suspense fallback={<PageLoadingFallback />}><Overview /></Suspense>} />
                <Route path="/attendance" element={
                  <PrivateRoute pageId="attendance">
                    <Suspense fallback={<PageLoadingFallback />}><Attendance /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/timetable" element={<Suspense fallback={<PageLoadingFallback />}><Timetable /></Suspense>} />
                <Route path="/summary" element={<Suspense fallback={<PageLoadingFallback />}><Summary /></Suspense>} />
                <Route path="/analytics" element={<Suspense fallback={<PageLoadingFallback />}><Analytics /></Suspense>} />
                <Route path="/student-analytics" element={<Suspense fallback={<PageLoadingFallback />}><StudentAnalytics /></Suspense>} />
                <Route path="/student-reports" element={<Suspense fallback={<PageLoadingFallback />}><StudentReports /></Suspense>} />
                
                {/* Faculty + admin + superadmin */}
                <Route path="/sessions" element={
                  <PrivateRoute pageId="sessions">
                    <Suspense fallback={<PageLoadingFallback />}><Sessions /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/mark-appeal" element={
                  <PrivateRoute pageId="mark-appeal">
                    <Suspense fallback={<PageLoadingFallback />}><MarkAppeal /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/override" element={
                  <PrivateRoute pageId="override">
                    <Suspense fallback={<PageLoadingFallback />}><Override /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/leave-od" element={
                  <PrivateRoute pageId="leave-od">
                    <Suspense fallback={<PageLoadingFallback />}><LeaveOD /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/section-attendance" element={
                  <PrivateRoute pageId="section-attendance">
                    <Suspense fallback={<PageLoadingFallback />}><SectionAttendanceScannerPage /></Suspense>
                  </PrivateRoute>
                } />
                  <Route path="/attendance/scan" element={
                    <PrivateRoute pageId="section-attendance">
                      <Suspense fallback={<PageLoadingFallback />}><SectionAttendanceScannerPage /></Suspense>
                    </PrivateRoute>
                  } />
                
                {/* Admin + superadmin only */}
                <Route path="/students" element={
                  <PrivateRoute pageId="students">
                    <Suspense fallback={<PageLoadingFallback />}><Students /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/student-hierarchy" element={
                  <PrivateRoute pageId="student-hierarchy">
                    <Suspense fallback={<PageLoadingFallback />}><StudentHierarchy /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/devices" element={
                  <PrivateRoute pageId="devices">
                    <Suspense fallback={<PageLoadingFallback />}><Devices /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/compliance" element={
                  <PrivateRoute pageId="compliance">
                    <Suspense fallback={<PageLoadingFallback />}><Compliance /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/notifications" element={
                  <PrivateRoute pageId="notifications">
                    <Suspense fallback={<PageLoadingFallback />}><Notifications /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/mooc" element={
                  <PrivateRoute pageId="mooc">
                    <Suspense fallback={<PageLoadingFallback />}><MOOC /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/agents" element={
                  <PrivateRoute pageId="agents">
                    <Suspense fallback={<PageLoadingFallback />}><AgentOps /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/timetable-author" element={
                  <PrivateRoute pageId="timetable-author">
                    <Suspense fallback={<PageLoadingFallback />}><TimetableAuthor /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/faculty-workload" element={
                  <PrivateRoute pageId="faculty-workload">
                    <Suspense fallback={<PageLoadingFallback />}><FacultyWorkload /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/placement-sync" element={
                  <PrivateRoute pageId="placement-sync">
                    <Suspense fallback={<PageLoadingFallback />}><PlacementSync /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/hostel-sync" element={
                  <PrivateRoute pageId="hostel-sync">
                    <Suspense fallback={<PageLoadingFallback />}><HostelSync /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/archival" element={
                  <PrivateRoute pageId="archival">
                    <Suspense fallback={<PageLoadingFallback />}><ArchivalConsole /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/curriculum" element={
                  <PrivateRoute pageId="curriculum">
                    <Suspense fallback={<PageLoadingFallback />}><CurriculumRegistry /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/sabbatical" element={
                  <PrivateRoute pageId="sabbatical">
                    <Suspense fallback={<PageLoadingFallback />}><SabbaticalRegistry /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/exam-console" element={
                  <PrivateRoute pageId="exam-console">
                    <Suspense fallback={<PageLoadingFallback />}><ExamConsole /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/grievances" element={
                  <PrivateRoute pageId="grievances">
                    <Suspense fallback={<PageLoadingFallback />}><GrievanceDesk /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/library-gating" element={
                  <PrivateRoute pageId="library-gating">
                    <Suspense fallback={<PageLoadingFallback />}><LibraryGating /></Suspense>
                  </PrivateRoute>
                } />
                <Route path="/campus-config" element={
                  <PrivateRoute pageId="campus-config">
                    <Suspense fallback={<PageLoadingFallback />}><CampusConfig /></Suspense>
                  </PrivateRoute>
                } />
                
                {/* Users management (admin + superadmin per ROLE_PAGES) */}
                <Route path="/users" element={
                  <PrivateRoute pageId="users">
                    <Users />
                  </PrivateRoute>
                } />
                
                {/* Superadmin only */}
                <Route path="/audit" element={
                  <PrivateRoute pageId="audit">
                    <Audit />
                  </PrivateRoute>
                } />
                
                {/* Misc */}
                <Route path="/unauthorized" element={<Unauthorized />} />
              </Route>
              
              {/* Catch-all */}
              <Route path="*" element={<NotFound />} />
            </Routes>
          </Suspense>
        </ErrorBoundary>
        
        {/* Global toast notifications */}
        <Toaster
          position="top-right"
          toastOptions={{
            duration: 4000,
            style: {
              background: 'rgba(17, 24, 39, 0.95)',
              backdropFilter: 'blur(20px)',
              border: '1px solid rgba(255,255,255,0.1)',
              color: '#f1f5f9',
              fontFamily: "'DM Sans', sans-serif",
              borderRadius: '12px',
              fontSize: '14px',
            },
            success: { iconTheme: { primary: '#10b981', secondary: '#f1f5f9' } },
            error:   { iconTheme: { primary: '#ef4444', secondary: '#f1f5f9' } },
          }}
        />
        
        {/* Demo state switcher (Ctrl+Shift+D) — demo builds only */}
        {DEMO_MODE && (
          <Suspense fallback={null}>
            <DemoPanel />
          </Suspense>
        )}

        {/* React Query Devtools (dev only) */}
        {import.meta.env.DEV && <ReactQueryDevtools initialIsOpen={false} />}
        
      </QueryClientProvider>
    </BrowserRouter>
  );
}

export default App;