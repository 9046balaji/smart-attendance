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

// ─── auth ───────────────────────────────────────────────────────
const Login = lazy(() => import('@/pages/auth').then(m => ({ default: m.Login })));

// ─── common (all authenticated roles) ───────────────────────────
const Overview = lazy(() => import('@/pages/common').then(m => ({ default: m.Overview })));
const Attendance = lazy(() => import('@/pages/common').then(m => ({ default: m.Attendance })));
const Timetable = lazy(() => import('@/pages/common').then(m => ({ default: m.Timetable })));
const Summary = lazy(() => import('@/pages/common').then(m => ({ default: m.Summary })));
const Analytics = lazy(() => import('@/pages/common').then(m => ({ default: m.Analytics })));
const StudentAnalytics = lazy(() => import('@/pages/common/StudentAnalytics'));
const StudentReports = lazy(() => import('@/pages/common/StudentReports'));
const NotFound = lazy(() => import('@/pages/common').then(m => ({ default: m.NotFound })));

// ─── staff (faculty + admin + superadmin) ────────────────────────
const Sessions = lazy(() => import('@/pages/staff').then(m => ({ default: m.Sessions })));
const Override = lazy(() => import('@/pages/staff').then(m => ({ default: m.Override })));
const LeaveOD = lazy(() => import('@/pages/staff').then(m => ({ default: m.LeaveOD })));
const Compliance = lazy(() => import('@/pages/staff').then(m => ({ default: m.Compliance })));
const Notifications = lazy(() => import('@/pages/staff').then(m => ({ default: m.Notifications })));
const SectionAttendanceScannerPage = lazy(() => import('@/pages/staff/SectionAttendanceScannerPage'));

// ─── admin (admin + superadmin) ──────────────────────────────────
const Students = lazy(() => import('@/pages/admin').then(m => ({ default: m.Students })));
const StudentHierarchy = lazy(() => import('@/pages/admin').then(m => ({ default: m.StudentHierarchy })));
const Devices = lazy(() => import('@/pages/admin').then(m => ({ default: m.Devices })));
const MOOC = lazy(() => import('@/pages/admin').then(m => ({ default: m.MOOC })));
const Users = lazy(() => import('@/pages/admin').then(m => ({ default: m.Users })));
const Audit = lazy(() => import('@/pages/admin').then(m => ({ default: m.Audit })));
const AgentOps = lazy(() => import('@/pages/admin').then(m => ({ default: m.AgentOps })));
const Unauthorized = lazy(() => import('@/pages/admin').then(m => ({ default: m.Unauthorized })));

// ─── student portal (student role only) ──────────────────────────
const StudentPortal = lazy(() => import('@/pages/student').then(m => ({ default: m.StudentPortal })));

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

// Loading fallback for Suspense
const LoadingFallback = () => (
  <div className="bg-[#0a0f1e] min-h-screen flex items-center justify-center">
    <div className="text-center">
      <div className="w-12 h-12 border-4 border-cyan/50 border-t-transparent rounded-full animate-spin" />
      <p className="mt-4 text-muted">Loading SmartClass...</p>
    </div>
  </div>
);

// Public route component that redirects authenticated users
const PublicRoute = ({ children }: { children: React.ReactNode }) => {
  const { isAuthenticated, role, token, hasHydrated } = useAuthStore();

  const tokenRole = token ? decodeTokenRole(token) : null;

  if (!hasHydrated && !token) {
    return null;
  }

  const effectiveAuthenticated = isAuthenticated || !!token;
  const effectiveRole = role ?? tokenRole;

  if (effectiveAuthenticated) {
    // Students go to student portal, others go to overview
    return effectiveRole === 'student' 
      ? <Navigate to="/student/portal" replace /> 
      : <Navigate to="/overview" replace />;
  }
  
  return children;
};

// Auth listener for handling logout events
function AuthListener() {
  const navigate = useNavigate();
  const { logout } = useAuthStore();

  useEffect(() => {
    const handleLogout = () => {
      navigate('/login', { replace: true });
      // logout() called after navigation so error toast won't show on login page
      void logout();
    };
    window.addEventListener('auth:logout', handleLogout);
    return () => window.removeEventListener('auth:logout', handleLogout);
  }, [navigate, logout]);

  return null;
}

const queryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: (error) => {
      if (axios.isAxiosError(error)) {
        // Skip 401 (handled by auth interceptor) and 404 (expected/handled locally)
        if (error.response?.status === 401 || error.response?.status === 404) return;
        const detail = (error.response?.data as { detail?: string })?.detail;
        toast.error(detail || 'Failed to load data. Please refresh.');
      }
    },
  }),
  defaultOptions: {
    queries: {
      staleTime: 30 * 1000, // 30 seconds
      retry: 1,
      refetchOnWindowFocus: false,
      refetchOnReconnect: true,
    },
    mutations: {
      onError: (error) => {
        if (axios.isAxiosError(error) && error.response?.status !== 404) {
          const detail = (error.response?.data as { detail?: string })?.detail;
          toast.error(detail || 'An error occurred. Please try again.');
        }
      },
    },
  },
});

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
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <QueryClientProvider client={queryClient}>
        <AuthListener />
        <ErrorBoundary>
          <Suspense fallback={<LoadingFallback />}>
            <Routes>
              {/* ── Public Routes ── */}
              <Route path="/login" element={
                <PublicRoute>
                  <Login />
                </PublicRoute>
              } />
              
              {/* ── Student Portal (special layout — no sidebar) ── */}
              <Route path="/student/portal" element={
                <PrivateRoute pageId="student/portal" redirectTo="/login?tab=student">
                  <StudentPortal />
                </PrivateRoute>
              } />

              {/* ── Parent Portal (special layout — no sidebar) ── */}
              <Route path="/parent/portal" element={<ParentPortal />} />
              
              {/* ── Main App (with AppLayout sidebar shell) ── */}
              <Route element={<PrivateRoute><AppLayout /></PrivateRoute>}>
                
                {/* Default redirect */}
                <Route index element={<Navigate to="/overview" replace />} />
                <Route path="/" element={<Navigate to="/overview" replace />} />
                
                {/* All authenticated users */}
                <Route path="/overview" element={<Overview />} />
                <Route path="/attendance" element={
                  <PrivateRoute pageId="attendance">
                    <Attendance />
                  </PrivateRoute>
                } />
                <Route path="/timetable" element={<Timetable />} />
                <Route path="/summary" element={<Summary />} />
                <Route path="/analytics" element={<Analytics />} />
                <Route path="/student-analytics" element={<StudentAnalytics />} />
                <Route path="/student-reports" element={<StudentReports />} />
                
                {/* Faculty + admin + superadmin */}
                <Route path="/sessions" element={
                  <PrivateRoute pageId="sessions">
                    <Sessions />
                  </PrivateRoute>
                } />
                <Route path="/mark-appeal" element={
                  <PrivateRoute pageId="mark-appeal">
                    <MarkAppeal />
                  </PrivateRoute>
                } />
                <Route path="/override" element={
                  <PrivateRoute pageId="override">
                    <Override />
                  </PrivateRoute>
                } />
                <Route path="/leave-od" element={
                  <PrivateRoute pageId="leave-od">
                    <LeaveOD />
                  </PrivateRoute>
                } />
                <Route path="/section-attendance" element={
                  <PrivateRoute pageId="section-attendance">
                    <SectionAttendanceScannerPage />
                  </PrivateRoute>
                } />
                  <Route path="/attendance/scan" element={
                    <PrivateRoute pageId="section-attendance">
                      <SectionAttendanceScannerPage />
                    </PrivateRoute>
                  } />
                
                {/* Admin + superadmin only */}
                <Route path="/students" element={
                  <PrivateRoute pageId="students">
                    <Students />
                  </PrivateRoute>
                } />
                <Route path="/student-hierarchy" element={
                  <PrivateRoute pageId="student-hierarchy">
                    <StudentHierarchy />
                  </PrivateRoute>
                } />
                <Route path="/devices" element={
                  <PrivateRoute pageId="devices">
                    <Devices />
                  </PrivateRoute>
                } />
                <Route path="/compliance" element={
                  <PrivateRoute pageId="compliance">
                    <Compliance />
                  </PrivateRoute>
                } />
                <Route path="/notifications" element={
                  <PrivateRoute pageId="notifications">
                    <Notifications />
                  </PrivateRoute>
                } />
                <Route path="/mooc" element={
                  <PrivateRoute pageId="mooc">
                    <MOOC />
                  </PrivateRoute>
                } />
                <Route path="/agents" element={
                  <PrivateRoute pageId="agents">
                    <AgentOps />
                  </PrivateRoute>
                } />
                <Route path="/timetable-author" element={
                  <PrivateRoute pageId="timetable-author">
                    <TimetableAuthor />
                  </PrivateRoute>
                } />
                <Route path="/faculty-workload" element={
                  <PrivateRoute pageId="faculty-workload">
                    <FacultyWorkload />
                  </PrivateRoute>
                } />
                <Route path="/placement-sync" element={
                  <PrivateRoute pageId="placement-sync">
                    <PlacementSync />
                  </PrivateRoute>
                } />
                <Route path="/hostel-sync" element={
                  <PrivateRoute pageId="hostel-sync">
                    <HostelSync />
                  </PrivateRoute>
                } />
                <Route path="/archival" element={
                  <PrivateRoute pageId="archival">
                    <ArchivalConsole />
                  </PrivateRoute>
                } />
                <Route path="/curriculum" element={
                  <PrivateRoute pageId="curriculum">
                    <CurriculumRegistry />
                  </PrivateRoute>
                } />
                <Route path="/sabbatical" element={
                  <PrivateRoute pageId="sabbatical">
                    <SabbaticalRegistry />
                  </PrivateRoute>
                } />
                <Route path="/exam-console" element={
                  <PrivateRoute pageId="exam-console">
                    <ExamConsole />
                  </PrivateRoute>
                } />
                <Route path="/grievances" element={
                  <PrivateRoute pageId="grievances">
                    <GrievanceDesk />
                  </PrivateRoute>
                } />
                <Route path="/library-gating" element={
                  <PrivateRoute pageId="library-gating">
                    <LibraryGating />
                  </PrivateRoute>
                } />
                <Route path="/campus-config" element={
                  <PrivateRoute pageId="campus-config">
                    <CampusConfig />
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
        
        {/* React Query Devtools (dev only) */}
        {import.meta.env.DEV && <ReactQueryDevtools initialIsOpen={false} />}
        
      </QueryClientProvider>
    </BrowserRouter>
  );
}

export default App;