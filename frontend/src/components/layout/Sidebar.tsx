import { useState, useEffect, useRef } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuthStore } from '@/store/authStore';
import { useUIStore } from '@/store/uiStore';
import { canAccess } from '@/utils/roleGuard';
import { getRoleAccent } from '@/utils/roleAccent';
import { cn } from '@/utils/cn';
import {
  LayoutDashboard,
  Clock,
  MonitorPlay,
  CheckSquare,
  Users,
  Calendar,
  FileText,
  Camera,
  Settings,
  ShieldAlert,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  FileQuestion,
  Bell,
  BarChart3,
  GraduationCap,
  BookOpen,
  Menu,
  Bot,
  Sparkles,
} from 'lucide-react';

interface NavItem {
  id: string;
  label: string;
  icon: React.ElementType;
  path: string;
  section?: 'main' | 'admin';
}

const NAV_ITEMS: NavItem[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard, path: '/overview' },
  { id: 'student/portal', label: 'Student Portal', icon: GraduationCap, path: '/student/portal' },
  { id: 'attendance', label: 'Attendance Log', icon: Clock, path: '/attendance' },
  { id: 'sessions', label: 'Live Sessions', icon: MonitorPlay, path: '/sessions' },
  { id: 'override', label: 'Manual Override', icon: CheckSquare, path: '/override' },
  { id: 'students', label: 'Students Directory', icon: Users, path: '/students' },
  { id: 'student-hierarchy', label: 'Student Hierarchy', icon: GraduationCap, path: '/student-hierarchy' },
  { id: 'timetable', label: 'Class Timetable', icon: Calendar, path: '/timetable' },
  { id: 'summary', label: 'Reports & Summary', icon: FileText, path: '/summary' },
  { id: 'devices', label: 'Edge Vision Nodes', icon: Camera, path: '/devices' },
  { id: 'compliance', label: 'R22 Compliance', icon: ClipboardCheck, path: '/compliance' },
  { id: 'leave-od', label: 'Leave & OD Requests', icon: FileQuestion, path: '/leave-od' },
  { id: 'notifications', label: 'Notifications', icon: Bell, path: '/notifications' },
  { id: 'analytics', label: 'Analytics Console', icon: BarChart3, path: '/analytics' },
  { id: 'student-analytics', label: 'Student Analytics', icon: GraduationCap, path: '/student-analytics' },
  { id: 'student-reports', label: 'Student Reports', icon: FileText, path: '/student-reports' },
  { id: 'mooc', label: 'MOOC & Certifications', icon: BookOpen, path: '/mooc' },
  { id: 'mark-appeal', label: 'Mark Appeals', icon: FileText, path: '/mark-appeal' },

  { id: 'timetable-author', label: 'Timetable Author', icon: Calendar, path: '/timetable-author', section: 'admin' },
  { id: 'faculty-workload', label: 'Faculty Workload', icon: BarChart3, path: '/faculty-workload', section: 'admin' },
  { id: 'placement-sync', label: 'Placement Sync', icon: Users, path: '/placement-sync', section: 'admin' },
  { id: 'hostel-sync', label: 'Hostel Outings', icon: ShieldAlert, path: '/hostel-sync', section: 'admin' },
  { id: 'archival', label: 'Archival Console', icon: Bot, path: '/archival', section: 'admin' },
  { id: 'curriculum', label: 'Curriculum Registry', icon: BookOpen, path: '/curriculum', section: 'admin' },
  { id: 'sabbatical', label: 'Sabbatical Registry', icon: GraduationCap, path: '/sabbatical', section: 'admin' },
  { id: 'exam-console', label: 'Exam Console', icon: ClipboardCheck, path: '/exam-console', section: 'admin' },
  { id: 'grievances', label: 'Grievance Desk', icon: FileQuestion, path: '/grievances', section: 'admin' },
  { id: 'library-gating', label: 'Library Gating', icon: ShieldAlert, path: '/library-gating', section: 'admin' },
  { id: 'campus-config', label: 'Campus Config', icon: Settings, path: '/campus-config', section: 'admin' },
  { id: 'agents', label: 'AI Agent Ops', icon: Bot, path: '/agents', section: 'admin' },
  { id: 'users', label: 'User Management', icon: Users, path: '/users', section: 'admin' },
  { id: 'audit', label: 'System Audit Logs', icon: ShieldAlert, path: '/audit', section: 'admin' },
];

const Tooltip = ({ children, content }: { children: React.ReactNode; content: string }) => {
  const [show, setShow] = useState(false);

  return (
    <div className="relative" onMouseEnter={() => setShow(true)} onMouseLeave={() => setShow(false)}>
      {children}
      <AnimatePresence>
        {show && (
          <motion.div
            initial={{ opacity: 0, x: -8 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -8 }}
            className="absolute left-full top-1/2 -translate-y-1/2 ml-3 px-3 py-1.5 bg-slate-900 border border-white/10 rounded-xl text-xs font-sora font-medium whitespace-nowrap z-50 shadow-2xl text-slate-100"
          >
            {content}
            <div className="absolute left-0 top-1/2 -translate-x-1 -translate-y-1/2 w-2 h-2 bg-slate-900 border-l border-t border-white/10 rotate-45" />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

export const Sidebar = (): JSX.Element => {
  const { user, role: storeRole } = useAuthStore();
  const { sidebarCollapsed, toggleSidebar, setSidebarCollapsed } = useUIStore();
  const location = useLocation();
  const [isMobileOpen, setIsMobileOpen] = useState(false);
  const [isMobile, setIsMobile] = useState(false);
  const sidebarRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const checkMobile = () => {
      const mobile = window.innerWidth < 1024;
      setIsMobile(mobile);
      if (mobile) {
        setSidebarCollapsed(true);
      }
    };

    checkMobile();
    window.addEventListener('resize', checkMobile);
    return () => window.removeEventListener('resize', checkMobile);
  }, [setSidebarCollapsed]);

  useEffect(() => {
    setIsMobileOpen(false);
  }, [location.pathname]);

  const effectiveRole = user?.role ?? storeRole;

  if (!effectiveRole) {
    return <aside className="hidden lg:block w-20 shrink-0" />;
  }

  const mainItems = NAV_ITEMS.filter((item) => !item.section && canAccess(effectiveRole, item.id));
  const adminItems = NAV_ITEMS.filter((item) => item.section === 'admin' && canAccess(effectiveRole, item.id));

  const MobileSidebar = () => (
    <AnimatePresence>
      {isMobileOpen && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-black/75 backdrop-blur-md z-40 lg:hidden"
            onClick={() => setIsMobileOpen(false)}
          />
          <motion.aside
            initial={{ x: '-100%' }}
            animate={{ x: 0 }}
            exit={{ x: '-100%' }}
            transition={{ type: 'spring', damping: 25, stiffness: 200 }}
            data-testid="sidebar"
            className="fixed left-0 top-0 h-full w-[280px] z-50 lg:hidden bg-white/95 dark:bg-[#0a0f1e]/95 backdrop-blur-2xl border-r border-slate-200 dark:border-white/10 shadow-2xl flex flex-col text-slate-900 dark:text-slate-100"
          >
            <div className="p-5 border-b border-slate-200 dark:border-white/10 flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-[#0ea5e9] to-[#6366f1] flex items-center justify-center shadow-md">
                  <Camera className="w-5 h-5 text-white" />
                </div>
                <div>
                  <h1 className="font-sora font-bold text-base leading-tight text-slate-900 dark:text-white flex items-center gap-1">
                    SMARTCLASS <Sparkles className="w-3.5 h-3.5 text-[#0ea5e9]" />
                  </h1>
                  <p className="text-[10px] font-mono text-[#0ea5e9]">AI Platform • VFSTR</p>
                </div>
              </div>
            </div>

            <nav className="flex-1 overflow-y-auto p-4 space-y-1.5 font-mono text-xs">
              <p className="px-3 text-[10px] font-sora font-bold uppercase tracking-wider text-slate-500 mb-2">
                Main Navigation
              </p>
              {mainItems.map((item) => (
                <NavLink
                  key={item.id}
                  to={item.path}
                  onClick={() => setIsMobileOpen(false)}
                  className={({ isActive }) =>
                    cn(
                      'flex items-center gap-3 px-3.5 py-2.5 rounded-xl transition-all font-sora text-xs font-medium cursor-pointer',
                      isActive
                        ? 'bg-cyan-50 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-[#0ea5e9]/30 font-bold'
                        : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100 hover:bg-slate-100 dark:hover:bg-white/5 border border-transparent'
                    )
                  }
                >
                  <item.icon className="w-4 h-4 shrink-0" />
                  <span>{item.label}</span>
                </NavLink>
              ))}

              {adminItems.length > 0 && (
                <>
                  <div className="pt-4 mt-4 border-t border-slate-200 dark:border-white/10">
                    <p className="px-3 text-[10px] font-sora font-bold uppercase tracking-wider text-slate-500 mb-2">
                      Administration
                    </p>
                  </div>
                  {adminItems.map((item) => (
                    <NavLink
                      key={item.id}
                      to={item.path}
                      onClick={() => setIsMobileOpen(false)}
                      className={({ isActive }) =>
                        cn(
                          'flex items-center gap-3 px-3.5 py-2.5 rounded-xl transition-all font-sora text-xs font-medium cursor-pointer',
                          isActive
                            ? 'bg-[#0ea5e9]/15 dark:bg-cyan-500/20 text-[#0ea5e9] dark:text-cyan-400 border border-[#0ea5e9]/30 font-bold'
                            : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100 hover:bg-slate-100 dark:hover:bg-white/5 border border-transparent'
                        )
                      }
                    >
                      <item.icon className="w-4 h-4 shrink-0" />
                      <span>{item.label}</span>
                    </NavLink>
                  ))}
                </>
              )}
            </nav>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );

  const DesktopSidebar = () => (
    <motion.aside
      ref={sidebarRef}
      animate={{ width: sidebarCollapsed ? 80 : 260 }}
      transition={{ type: 'spring', damping: 25, stiffness: 200 }}
      data-testid="sidebar"
      className="hidden lg:flex flex-col h-full shrink-0 z-30 sticky top-0 left-0 bg-white/90 dark:bg-[#0a0f1e]/90 backdrop-blur-2xl border-r border-slate-200 dark:border-white/10 shadow-2xl transition-colors duration-200 select-none"
    >
      <div
        className={cn(
          'flex items-center border-b border-slate-200 dark:border-white/10 transition-all duration-300 h-16',
          sidebarCollapsed ? 'p-4 justify-center' : 'p-4 gap-3'
        )}
      >
        <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-[#0ea5e9] to-[#6366f1] flex items-center justify-center shrink-0 shadow-md">
          <Camera className="w-4 h-4 text-white" />
        </div>
        <AnimatePresence>
          {!sidebarCollapsed && (
            <motion.div
              initial={{ opacity: 0, width: 0 }}
              animate={{ opacity: 1, width: 'auto' }}
              exit={{ opacity: 0, width: 0 }}
              className="overflow-hidden"
            >
              <h1 className="font-sora font-bold text-sm leading-tight text-slate-900 dark:text-white whitespace-nowrap flex items-center gap-1">
                SMARTCLASS <Sparkles className="w-3.5 h-3.5 text-[#0ea5e9]" />
              </h1>
              <p className="text-[10px] font-mono text-[#0ea5e9] whitespace-nowrap">AI Platform • VFSTR</p>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <nav className="flex-1 overflow-y-auto p-3 space-y-1.5 font-mono text-xs">
        {!sidebarCollapsed && (
          <p className="px-3 text-[10px] font-sora font-bold uppercase tracking-wider text-slate-500 mb-2">
            Main Navigation
          </p>
        )}

        {mainItems.map((item) => {
          const isActive = location.pathname === item.path;
          const NavWrapper = sidebarCollapsed ? Tooltip : 'div';

          return (
            <NavWrapper key={item.id} content={item.label}>
              <NavLink
                to={item.path}
                className={cn(
                  'flex items-center gap-3 px-3 py-2 rounded-xl transition-all font-sora text-xs cursor-pointer group',
                  sidebarCollapsed && 'justify-center',
                  isActive
                    ? 'bg-[#0ea5e9]/15 dark:bg-cyan-500/20 text-[#0ea5e9] dark:text-cyan-400 border border-[#0ea5e9]/30 font-bold'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100 hover:bg-slate-100 dark:hover:bg-white/5 border border-transparent'
                )}
              >
                <item.icon
                  className={cn(
                    'w-4 h-4 shrink-0 transition-transform',
                    !sidebarCollapsed && 'group-hover:scale-110',
                    isActive && 'text-[#0ea5e9] dark:text-cyan-400'
                  )}
                />
                <AnimatePresence>
                  {!sidebarCollapsed && (
                    <motion.span
                      initial={{ opacity: 0, x: -10 }}
                      animate={{ opacity: 1, x: 0 }}
                      exit={{ opacity: 0, x: -10 }}
                      className="whitespace-nowrap"
                    >
                      {item.label}
                    </motion.span>
                  )}
                </AnimatePresence>
              </NavLink>
            </NavWrapper>
          );
        })}

        {adminItems.length > 0 && (
          <>
            <AnimatePresence>
              {!sidebarCollapsed && (
                <motion.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  className="pt-3 mt-3 border-t border-slate-200 dark:border-white/10"
                >
                  <p className="px-3 text-[10px] font-sora font-bold uppercase tracking-wider text-slate-500 mb-2">
                    Administration
                  </p>
                </motion.div>
              )}
            </AnimatePresence>
            {sidebarCollapsed && <div className="pt-3 mt-3 border-t border-slate-200 dark:border-white/10 mx-2" />}

            {adminItems.map((item) => {
              const isActive = location.pathname === item.path;
              const NavWrapper = sidebarCollapsed ? Tooltip : 'div';

              return (
                <NavWrapper key={item.id} content={item.label}>
                  <NavLink
                    to={item.path}
                    className={cn(
                      'flex items-center gap-3 px-3 py-2 rounded-xl transition-all font-sora text-xs cursor-pointer group',
                      sidebarCollapsed && 'justify-center',
                      isActive
                        ? 'bg-cyan-50 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-[#0ea5e9]/30 font-bold'
                        : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100 hover:bg-slate-100 dark:hover:bg-white/5 border border-transparent'
                    )}
                  >
                    <item.icon
                      className={cn(
                        'w-4 h-4 shrink-0 transition-transform',
                        !sidebarCollapsed && 'group-hover:scale-110',
                        isActive && 'text-cyan-700 dark:text-cyan-400'
                      )}
                    />
                    <AnimatePresence>
                      {!sidebarCollapsed && (
                        <motion.span
                          initial={{ opacity: 0, x: -10 }}
                          animate={{ opacity: 1, x: 0 }}
                          exit={{ opacity: 0, x: -10 }}
                          className="whitespace-nowrap"
                        >
                          {item.label}
                        </motion.span>
                      )}
                    </AnimatePresence>
                  </NavLink>
                </NavWrapper>
              );
            })}
          </>
        )}
      </nav>

      <div className="p-3 border-t border-slate-200 dark:border-white/10 space-y-2 font-mono text-xs">
        {!sidebarCollapsed && effectiveRole && (() => {
          getRoleAccent(effectiveRole);
          return (
            <div className="border-l-2 border-[#0ea5e9] pl-3 py-1 bg-slate-100 dark:bg-white/5 rounded-r-xl border border-slate-200 dark:border-white/5">
              <span className="inline-flex rounded-full px-2 py-0.5 text-[10px] font-sora font-bold bg-[#0ea5e9]/20 text-[#0ea5e9] border border-[#0ea5e9]/30">
                {effectiveRole.toUpperCase()}
              </span>
              {user?.displayName && <p className="text-xs text-slate-800 dark:text-slate-200 mt-1 truncate font-bold">{user.displayName}</p>}
            </div>
          );
        })()}

        <button
          onClick={toggleSidebar}
          className={cn(
            'w-full flex items-center gap-2 px-3 py-2 rounded-xl text-xs font-sora text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-white/5 hover:text-slate-900 dark:hover:text-white transition-all border border-slate-200 dark:border-white/5 cursor-pointer',
            sidebarCollapsed && 'justify-center'
          )}
        >
          {sidebarCollapsed ? (
            <ChevronRight className="w-4 h-4 text-[#0ea5e9]" />
          ) : (
            <>
              <ChevronLeft className="w-4 h-4 text-[#0ea5e9]" />
              <span className="font-semibold">Collapse Navigation</span>
            </>
          )}
        </button>
      </div>
    </motion.aside>
  );

  return (
    <>
      <MobileSidebar />
      <DesktopSidebar />
      {isMobile && (
        <button
          onClick={() => setIsMobileOpen(true)}
          className="fixed top-4 left-4 z-50 lg:hidden p-2 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-white/10 text-[#0ea5e9] shadow-xl cursor-pointer"
        >
          <Menu className="w-5 h-5" />
        </button>
      )}
    </>
  );
};

Sidebar.displayName = 'Sidebar';
