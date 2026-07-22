import { useState, useEffect, useRef } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { useAuthStore } from '@/store/authStore'
import { useUIStore } from '@/store/uiStore'
import { canAccess } from '@/utils/roleGuard'
import { getRoleAccent } from '@/utils/roleAccent'
import { cn } from '@/utils/cn'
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
} from 'lucide-react'

// Navigation item type
interface NavItem {
  id: string
  label: string
  icon: React.ElementType
  path: string
  section?: 'main' | 'admin'
}

// Navigation configuration
const NAV_ITEMS: NavItem[] = [
  // Main section
  { id: 'overview', label: 'Overview', icon: LayoutDashboard, path: '/overview' },
  { id: 'attendance', label: 'Attendance', icon: Clock, path: '/attendance' },
  { id: 'sessions', label: 'Sessions', icon: MonitorPlay, path: '/sessions' },
  { id: 'override', label: 'Override', icon: CheckSquare, path: '/override' },
  { id: 'students', label: 'Students', icon: Users, path: '/students' },
  { id: 'student-hierarchy', label: 'Student Hierarchy', icon: GraduationCap, path: '/student-hierarchy' },
  { id: 'timetable', label: 'Timetable', icon: Calendar, path: '/timetable' },
  { id: 'summary', label: 'Summary', icon: FileText, path: '/summary' },
  { id: 'devices', label: 'Devices', icon: Camera, path: '/devices' },
  
  // New features from Docs 14-17
  { id: 'compliance', label: 'Compliance (R22)', icon: ClipboardCheck, path: '/compliance' },
  { id: 'leave-od', label: 'Leave & OD', icon: FileQuestion, path: '/leave-od' },
  { id: 'notifications', label: 'Notifications', icon: Bell, path: '/notifications' },
  { id: 'analytics', label: 'Analytics', icon: BarChart3, path: '/analytics' },
  { id: 'student-analytics', label: 'Student Analytics', icon: GraduationCap, path: '/student-analytics' },
  { id: 'student-reports', label: 'Student Reports', icon: FileText, path: '/student-reports' },
  { id: 'student/portal', label: 'Student Portal', icon: GraduationCap, path: '/student/portal' },
  { id: 'mooc', label: 'MOOC Tracking', icon: BookOpen, path: '/mooc' },
  { id: 'mark-appeal', label: 'Mark Appeal', icon: FileText, path: '/mark-appeal' },
  
  // Admin section
  { id: 'timetable-author', label: 'Timetable Author', icon: Calendar, path: '/timetable-author', section: 'admin' },
  { id: 'faculty-workload', label: 'Faculty Workload', icon: BarChart3, path: '/faculty-workload', section: 'admin' },
  { id: 'placement-sync', label: 'Placement Sync', icon: Users, path: '/placement-sync', section: 'admin' },
  { id: 'hostel-sync', label: 'Hostel Sync', icon: ShieldAlert, path: '/hostel-sync', section: 'admin' },
  { id: 'archival', label: 'Archival Console', icon: Bot, path: '/archival', section: 'admin' },
  { id: 'curriculum', label: 'Curriculum Registry', icon: BookOpen, path: '/curriculum', section: 'admin' },
  { id: 'sabbatical', label: 'Sabbatical Registry', icon: GraduationCap, path: '/sabbatical', section: 'admin' },
  { id: 'exam-console', label: 'Exam Console', icon: ClipboardCheck, path: '/exam-console', section: 'admin' },
  { id: 'grievances', label: 'Grievance Desk', icon: FileQuestion, path: '/grievances', section: 'admin' },
  { id: 'library-gating', label: 'Library Gating', icon: ShieldAlert, path: '/library-gating', section: 'admin' },
  { id: 'campus-config', label: 'Campus Config', icon: Settings, path: '/campus-config', section: 'admin' },
  { id: 'agents', label: 'Agent Ops', icon: Bot, path: '/agents', section: 'admin' },
  { id: 'users', label: 'Users', icon: Settings, path: '/users', section: 'admin' },
  { id: 'audit', label: 'Audit', icon: ShieldAlert, path: '/audit', section: 'admin' },
]

// Tooltip component for collapsed mode
const Tooltip = ({ children, content }: { children: React.ReactNode; content: string }) => {
  const [show, setShow] = useState(false)
  
  return (
    <div 
      className="relative"
      onMouseEnter={() => setShow(true)}
      onMouseLeave={() => setShow(false)}
    >
      {children}
      <AnimatePresence>
        {show && (
          <motion.div
            initial={{ opacity: 0, x: -8 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -8 }}
            className="absolute left-full top-1/2 -translate-y-1/2 ml-3 px-3 py-1.5 bg-white border border-slate-200 rounded-lg text-sm whitespace-nowrap z-50 shadow-xl text-black"
          >
            {content}
            <div className="absolute left-0 top-1/2 -translate-x-1 -translate-y-1/2 w-2 h-2 bg-white border-l border-t border-slate-200 rotate-45" />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

// Main Sidebar Component
export const Sidebar = (): JSX.Element => {
  const { user, role: storeRole } = useAuthStore()
  const { sidebarCollapsed, toggleSidebar, setSidebarCollapsed } = useUIStore()
  const location = useLocation()
  const [isMobileOpen, setIsMobileOpen] = useState(false)
  const [isMobile, setIsMobile] = useState(false)
  const sidebarRef = useRef<HTMLDivElement>(null)
  
  // Handle responsive behavior
  useEffect(() => {
    const checkMobile = () => {
      const mobile = window.innerWidth < 1024
      setIsMobile(mobile)
      if (mobile) {
        setSidebarCollapsed(true)
      }
    }
    
    checkMobile()
    window.addEventListener('resize', checkMobile)
    return () => window.removeEventListener('resize', checkMobile)
  }, [setSidebarCollapsed])
  
  // Close mobile sidebar when route changes
  useEffect(() => {
    setIsMobileOpen(false)
  }, [location.pathname])

  // Use the persisted role (available immediately from localStorage) so nav items
  // render on first paint — before the async checkAuth() populates `user`.
  const effectiveRole = user?.role ?? storeRole

  // No role means not authenticated — PrivateRoute will redirect, render nothing.
  if (!effectiveRole) {
    return <aside className="hidden lg:block w-20 shrink-0" />
  }

  const mainItems = NAV_ITEMS.filter(item => !item.section && canAccess(effectiveRole, item.id))
  const adminItems = NAV_ITEMS.filter(item => item.section === 'admin' && canAccess(effectiveRole, item.id))
  
  // Mobile drawer sidebar
  const MobileSidebar = () => (
    <AnimatePresence>
      {isMobileOpen && (
        <>
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-black/60 backdrop-blur-sm z-40 lg:hidden"
            onClick={() => setIsMobileOpen(false)}
          />
          {/* Drawer */}
          <motion.aside
            initial={{ x: '-100%' }}
            animate={{ x: 0 }}
            exit={{ x: '-100%' }}
            transition={{ type: 'spring', damping: 25, stiffness: 200 }}
            data-testid="sidebar"
            className="fixed left-0 top-0 h-full w-[280px] z-50 lg:hidden bg-white border-r border-slate-200 shadow-2xl"
          >
            {/* Logo */}
            <div className="p-6 border-b border-slate-200">
              <div className="flex items-center gap-3">
                <div 
                  className="w-10 h-10 rounded-xl flex items-center justify-center shadow-lg"
                  style={{
                    background: 'linear-gradient(135deg, #00d4ff 0%, #7c3aed 100%)',
                  }}
                >
                  <Camera className="w-5 h-5 text-white" />
                </div>
                <div>
                  <h1 className="font-sora font-bold text-lg leading-tight">
                    <span className="text-black">VIGNAN</span>
                    <span className="text-gradient ml-1">SMARTCLASS</span>
                  </h1>
                  <p className="text-xs text-slate-600 mt-0.5">VFSTR — Guntur, AP</p>
                </div>
              </div>
            </div>
            
            {/* Navigation */}
            <nav className="flex-1 overflow-y-auto p-4 space-y-2">
              {mainItems.map((item) => (
                <NavLink
                  key={item.id}
                  to={item.path}
                  onClick={() => setIsMobileOpen(false)}
                  className={({ isActive }) => cn(
                    'flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 shadow-sm',
                    isActive
                      ? 'bg-gradient-to-r from-blue-50 to-violet-50 text-blue-700 border border-blue-200 shadow-md'
                      : 'text-slate-700 hover:bg-slate-50 hover:shadow-md border border-transparent hover:border-slate-200'
                  )}
                >
                  <item.icon className="w-5 h-5 shrink-0" />
                  <span className="font-medium text-sm">{item.label}</span>
                </NavLink>
              ))}
              
              {adminItems.length > 0 && (
                <>
                  <div className="pt-4 mt-4 border-t border-slate-200">
                    <p className="px-4 text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">
                      Administration
                    </p>
                  </div>
                  {adminItems.map((item) => (
                    <NavLink
                      key={item.id}
                      to={item.path}
                      onClick={() => setIsMobileOpen(false)}
                      className={({ isActive }) => cn(
                        'flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 shadow-sm',
                        isActive
                          ? 'bg-gradient-to-r from-blue-50 to-violet-50 text-blue-700 border border-blue-200 shadow-md'
                          : 'text-slate-700 hover:bg-slate-50 hover:shadow-md border border-transparent hover:border-slate-200'
                      )}
                    >
                      <item.icon className="w-5 h-5 shrink-0" />
                      <span className="font-medium text-sm">{item.label}</span>
                    </NavLink>
                  ))}
                </>
              )}
            </nav>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  )
  
  // Desktop sidebar
  const DesktopSidebar = () => (
    <motion.aside
      ref={sidebarRef}
      animate={{ width: sidebarCollapsed ? 80 : 256 }}
      transition={{ type: 'spring', damping: 25, stiffness: 200 }}
      data-testid="sidebar"
      className="hidden lg:flex flex-col h-screen shrink-0 z-30 bg-white border-r border-slate-200 shadow-xl"
    >
      {/* Logo Section */}
      <div className={cn(
        "flex items-center border-b border-slate-200 transition-all duration-300 bg-gradient-to-r from-slate-50 to-white",
        sidebarCollapsed ? "p-4 justify-center h-20" : "p-6 gap-3 h-20"
      )}>
        <div 
          className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0 shadow-lg"
          style={{
            background: 'linear-gradient(135deg, #00d4ff 0%, #7c3aed 100%)',
          }}
        >
          <Camera className="w-5 h-5 text-white" />
        </div>
        <AnimatePresence>
          {!sidebarCollapsed && (
            <motion.div
              initial={{ opacity: 0, width: 0 }}
              animate={{ opacity: 1, width: 'auto' }}
              exit={{ opacity: 0, width: 0 }}
              className="overflow-hidden"
            >
              <h1 className="font-sora font-bold text-lg leading-tight whitespace-nowrap">
                <span className="text-black">VIGNAN</span>
                <span className="text-gradient ml-1">SMARTCLASS</span>
              </h1>
              <p className="text-xs text-slate-600 mt-0.5 whitespace-nowrap">VFSTR — Guntur, AP</p>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      
      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto p-3 space-y-2">
        {mainItems.map((item) => {
          const isActive = location.pathname === item.path
          const NavWrapper = sidebarCollapsed ? Tooltip : 'div'
          
          return (
            <NavWrapper key={item.id} content={item.label}>
              <NavLink
                to={item.path}
                className={cn(
                  'flex items-center gap-3 px-3 py-2.5 rounded-xl transition-all duration-200 group shadow-sm',
                  sidebarCollapsed && 'justify-center',
                  isActive
                    ? 'bg-gradient-to-r from-blue-50 to-violet-50 text-blue-700 border border-blue-200 shadow-md'
                    : 'text-slate-700 hover:bg-slate-50 hover:shadow-md border border-transparent hover:border-slate-200'
                )}
              >
                <item.icon className={cn(
                  "w-5 h-5 shrink-0 transition-transform",
                  !sidebarCollapsed && "group-hover:scale-110"
                )} />
                <AnimatePresence>
                  {!sidebarCollapsed && (
                    <motion.span
                      initial={{ opacity: 0, x: -10 }}
                      animate={{ opacity: 1, x: 0 }}
                      exit={{ opacity: 0, x: -10 }}
                      className="font-medium text-sm whitespace-nowrap"
                    >
                      {item.label}
                    </motion.span>
                  )}
                </AnimatePresence>
              </NavLink>
            </NavWrapper>
          )
        })}
        
        {adminItems.length > 0 && (
          <>
            <AnimatePresence>
              {!sidebarCollapsed && (
                <motion.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  className="pt-4 mt-4 border-t border-slate-200"
                >
                  <p className="px-3 text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">
                    Administration
                  </p>
                </motion.div>
              )}
            </AnimatePresence>
            {sidebarCollapsed && <div className="pt-4 mt-4 border-t border-slate-200 mx-3" />}
            {adminItems.map((item) => {
              const isActive = location.pathname === item.path
              const NavWrapper = sidebarCollapsed ? Tooltip : 'div'
              
              return (
                <NavWrapper key={item.id} content={item.label}>
                  <NavLink
                    to={item.path}
                    className={cn(
                      'flex items-center gap-3 px-3 py-2.5 rounded-xl transition-all duration-200 group shadow-sm',
                      sidebarCollapsed && 'justify-center',
                      isActive
                        ? 'bg-gradient-to-r from-blue-50 to-violet-50 text-blue-700 border border-blue-200 shadow-md'
                        : 'text-slate-700 hover:bg-slate-50 hover:shadow-md border border-transparent hover:border-slate-200'
                    )}
                  >
                    <item.icon className={cn(
                      "w-5 h-5 shrink-0 transition-transform",
                      !sidebarCollapsed && "group-hover:scale-110"
                    )} />
                    <AnimatePresence>
                      {!sidebarCollapsed && (
                        <motion.span
                          initial={{ opacity: 0, x: -10 }}
                          animate={{ opacity: 1, x: 0 }}
                          exit={{ opacity: 0, x: -10 }}
                          className="font-medium text-sm whitespace-nowrap"
                        >
                          {item.label}
                        </motion.span>
                      )}
                    </AnimatePresence>
                  </NavLink>
                </NavWrapper>
              )
            })}
          </>
        )}
      </nav>
      
      {/* UI-07: Role Badge + Collapse Toggle */}
      <div className="p-3 border-t border-slate-200 space-y-2">
        {/* Role-based accent badge */}
        {!sidebarCollapsed && effectiveRole && (() => {
          const accent = getRoleAccent(effectiveRole)
          return (
            <div className={`border-l-2 ${accent.border} pl-3`}>
              <span className={`inline-flex rounded-full px-2 py-0.5 text-[10px] font-bold ${accent.bg} ${accent.text}`}>
                {effectiveRole.toUpperCase()}
              </span>
              {user?.displayName && (
                <p className="text-xs text-slate-500 mt-0.5 truncate">{user.displayName}</p>
              )}
            </div>
          )
        })()}
        <button
          onClick={toggleSidebar}
          className={cn(
            "w-full flex items-center gap-2 px-3 py-2 rounded-xl text-slate-600 hover:bg-slate-50 hover:text-black transition-all duration-200 border border-transparent hover:border-slate-200 shadow-sm hover:shadow-md",
            sidebarCollapsed && "justify-center"
          )}
        >
          {sidebarCollapsed ? (
            <ChevronRight className="w-5 h-5" />
          ) : (
            <>
              <ChevronLeft className="w-5 h-5" />
              <span className="text-sm font-medium">Collapse</span>
            </>
          )}
        </button>
      </div>
    </motion.aside>
  )
  
  return (
    <>
      <MobileSidebar />
      <DesktopSidebar />
      {/* Mobile Menu Button */}
      {isMobile && (
        <button
          onClick={() => setIsMobileOpen(true)}
          className="fixed top-4 left-4 z-50 lg:hidden p-2 rounded-xl bg-white border border-slate-200 text-black shadow-lg"
        >
          <Menu className="w-6 h-6" />
        </button>
      )}
    </>
  )
}

Sidebar.displayName = 'Sidebar'
