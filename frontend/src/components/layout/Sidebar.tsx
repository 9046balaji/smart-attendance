import { useState, useEffect, useRef } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { useAuthStore } from '@/store/authStore'
import { useUIStore } from '@/store/uiStore'
import { canAccess, getRoleLabel } from '@/utils/roleGuard'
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
  LogOut,
  ClipboardCheck,
  FileQuestion,
  Bell,
  BarChart3,
  GraduationCap,
  BookOpen,
  Menu,
} from 'lucide-react'
import type { Role } from '@/types/api'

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
  { id: 'student/portal', label: 'Student Portal', icon: GraduationCap, path: '/student/portal' },
  { id: 'mooc', label: 'MOOC Tracking', icon: BookOpen, path: '/mooc' },
  
  // Admin section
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
            className="absolute left-full top-1/2 -translate-y-1/2 ml-3 px-3 py-1.5 bg-slate-800 border border-white/10 rounded-lg text-sm whitespace-nowrap z-50 shadow-xl"
          >
            {content}
            <div className="absolute left-0 top-1/2 -translate-x-1 -translate-y-1/2 w-2 h-2 bg-slate-800 border-l border-t border-white/10 rotate-45" />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

// User avatar with initials
const UserAvatar = ({ name, collapsed }: { name?: string; collapsed: boolean }) => {
  const safeName = (name ?? '').trim() || 'User'
  const initials = safeName
    .split(' ')
    .map(n => n[0])
    .join('')
    .toUpperCase()
    .slice(0, 2)
  
  return (
    <div 
      className={cn(
        "flex items-center justify-center font-semibold text-white",
        collapsed ? "w-10 h-10 rounded-full text-xs" : "w-9 h-9 rounded-full text-sm"
      )}
      style={{
        background: 'linear-gradient(135deg, #00d4ff 0%, #7c3aed 100%)',
      }}
    >
      {initials}
    </div>
  )
}

// Role badge component
const RoleBadge = ({ role }: { role: Role }) => {
  const colors: Record<Role, string> = {
    superadmin: 'bg-red-500/20 text-red-400 border-red-500/30',
    admin: 'bg-orange-500/20 text-orange-400 border-orange-500/30',
    faculty: 'bg-cyan/20 text-cyan border-cyan/30',
    viewer: 'bg-gray-500/20 text-gray-400 border-gray-500/30',
    student: 'bg-green-500/20 text-green-400 border-green-500/30',
  }
  
  return (
    <span className={cn(
      "px-2 py-0.5 rounded-full text-xs font-medium border",
      colors[role]
    )}>
      {getRoleLabel(role)}
    </span>
  )
}

// Main Sidebar Component
export const Sidebar = (): JSX.Element => {
  const { user, logout } = useAuthStore()
  const { sidebarCollapsed, toggleSidebar, setSidebarCollapsed } = useUIStore()
  const location = useLocation()
  const navigate = useNavigate()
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
  
  if (!user) return <></>
  
  const mainItems = NAV_ITEMS.filter(item => !item.section && canAccess(user.role, item.id))
  const adminItems = NAV_ITEMS.filter(item => item.section === 'admin' && canAccess(user.role, item.id))
  
  const handleLogout = () => {
    logout()
    navigate('/login', { replace: true })
  }
  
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
            className="fixed left-0 top-0 h-full w-[280px] z-50 lg:hidden"
            style={{
              background: '#0d1530',
              borderRight: '1px solid rgba(255,255,255,0.08)',
            }}
          >
            {/* Logo */}
            <div className="p-6 border-b border-white/10">
              <div className="flex items-center gap-3">
                <div 
                  className="w-10 h-10 rounded-xl flex items-center justify-center"
                  style={{
                    background: 'linear-gradient(135deg, #00d4ff 0%, #7c3aed 100%)',
                  }}
                >
                  <Camera className="w-5 h-5 text-white" />
                </div>
                <div>
                  <h1 className="font-sora font-bold text-lg leading-tight">
                    <span className="text-white">VIGNAN</span>
                    <span className="text-gradient ml-1">SMARTCLASS</span>
                  </h1>
                  <p className="text-xs text-muted mt-0.5">VFSTR — Guntur, AP</p>
                </div>
              </div>
            </div>
            
            {/* Navigation */}
            <nav className="flex-1 overflow-y-auto p-4 space-y-1">
              {mainItems.map((item) => (
                <NavLink
                  key={item.id}
                  to={item.path}
                  onClick={() => setIsMobileOpen(false)}
                  className={({ isActive }) => cn(
                    'flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200',
                    isActive
                      ? 'bg-cyan/10 text-cyan border-l-2 border-cyan'
                      : 'text-gray-400 hover:bg-white/5 hover:text-gray-200'
                  )}
                >
                  <item.icon className="w-5 h-5 shrink-0" />
                  <span className="font-medium text-sm">{item.label}</span>
                </NavLink>
              ))}
              
              {adminItems.length > 0 && (
                <>
                  <div className="pt-4 mt-4 border-t border-white/10">
                    <p className="px-4 text-xs font-semibold text-muted uppercase tracking-wider mb-2">
                      Administration
                    </p>
                  </div>
                  {adminItems.map((item) => (
                    <NavLink
                      key={item.id}
                      to={item.path}
                      onClick={() => setIsMobileOpen(false)}
                      className={({ isActive }) => cn(
                        'flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200',
                        isActive
                          ? 'bg-cyan/10 text-cyan border-l-2 border-cyan'
                          : 'text-gray-400 hover:bg-white/5 hover:text-gray-200'
                      )}
                    >
                      <item.icon className="w-5 h-5 shrink-0" />
                      <span className="font-medium text-sm">{item.label}</span>
                    </NavLink>
                  ))}
                </>
              )}
            </nav>
            
            {/* User section */}
            <div className="p-4 border-t border-white/10">
              <div className="flex items-center gap-3 mb-4">
                <UserAvatar name={user.displayName} collapsed={false} />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-white truncate">{user.displayName}</p>
                  <RoleBadge role={user.role} />
                </div>
              </div>
              <button
                onClick={handleLogout}
                data-testid="sidebar-logout-button"
                className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-medium text-red-400 hover:bg-red-500/10 transition-colors"
              >
                <LogOut className="w-4 h-4" />
                Logout
              </button>
            </div>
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
      className="hidden lg:flex flex-col h-screen shrink-0 z-30"
      style={{
        background: 'rgba(13, 21, 48, 0.95)',
        backdropFilter: 'blur(20px)',
        borderRight: '1px solid rgba(255,255,255,0.08)',
      }}
    >
      {/* Logo Section */}
      <div className={cn(
        "flex items-center border-b border-white/10 transition-all duration-300",
        sidebarCollapsed ? "p-4 justify-center h-20" : "p-6 gap-3 h-20"
      )}>
        <div 
          className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0"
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
                <span className="text-white">VIGNAN</span>
                <span className="text-gradient ml-1">SMARTCLASS</span>
              </h1>
              <p className="text-xs text-muted mt-0.5 whitespace-nowrap">VFSTR — Guntur, AP</p>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      
      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto p-3 space-y-1">
        {mainItems.map((item) => {
          const isActive = location.pathname === item.path
          const NavWrapper = sidebarCollapsed ? Tooltip : 'div'
          
          return (
            <NavWrapper key={item.id} content={item.label}>
              <NavLink
                to={item.path}
                className={cn(
                  'flex items-center gap-3 px-3 py-2.5 rounded-xl transition-all duration-200 group',
                  sidebarCollapsed && 'justify-center',
                  isActive
                    ? 'bg-cyan/10 text-cyan border-l-2 border-cyan'
                    : 'text-gray-400 hover:bg-white/5 hover:text-gray-200'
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
                  className="pt-4 mt-4 border-t border-white/10"
                >
                  <p className="px-3 text-xs font-semibold text-muted uppercase tracking-wider mb-2">
                    Administration
                  </p>
                </motion.div>
              )}
            </AnimatePresence>
            {sidebarCollapsed && <div className="pt-4 mt-4 border-t border-white/10 mx-3" />}
            {adminItems.map((item) => {
              const isActive = location.pathname === item.path
              const NavWrapper = sidebarCollapsed ? Tooltip : 'div'
              
              return (
                <NavWrapper key={item.id} content={item.label}>
                  <NavLink
                    to={item.path}
                    className={cn(
                      'flex items-center gap-3 px-3 py-2.5 rounded-xl transition-all duration-200 group',
                      sidebarCollapsed && 'justify-center',
                      isActive
                        ? 'bg-cyan/10 text-cyan border-l-2 border-cyan'
                        : 'text-gray-400 hover:bg-white/5 hover:text-gray-200'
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
      
      {/* Collapse Toggle */}
      <div className="p-3 border-t border-white/10">
        <button
          onClick={toggleSidebar}
          className={cn(
            "w-full flex items-center gap-2 px-3 py-2 rounded-xl text-gray-400 hover:bg-white/5 hover:text-gray-200 transition-all duration-200",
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
      
      {/* User Section */}
      <div className={cn(
        "border-t border-white/10 transition-all duration-300",
        sidebarCollapsed ? "p-3" : "p-4"
      )}>
        {sidebarCollapsed ? (
          <div className="flex flex-col items-center gap-3">
            <Tooltip content={user.displayName}>
              <UserAvatar name={user.displayName} collapsed={true} />
            </Tooltip>
            <Tooltip content="Logout">
              <button
                onClick={handleLogout}
                data-testid="sidebar-logout-button"
                className="p-2 rounded-xl text-red-400 hover:bg-red-500/10 transition-colors"
              >
                <LogOut className="w-5 h-5" />
              </button>
            </Tooltip>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex items-center gap-3">
              <UserAvatar name={user.displayName} collapsed={false} />
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-white truncate">{user.displayName}</p>
                <RoleBadge role={user.role} />
              </div>
            </div>
            <button
              onClick={handleLogout}
              data-testid="sidebar-logout-button"
              className="w-full flex items-center justify-center gap-2 px-4 py-2 rounded-xl text-sm font-medium text-red-400 hover:bg-red-500/10 transition-colors"
            >
              <LogOut className="w-4 h-4" />
              Logout
            </button>
          </div>
        )}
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
          className="fixed top-4 left-4 z-50 lg:hidden p-2 rounded-xl bg-slate-800/80 border border-white/10 text-white"
        >
          <Menu className="w-6 h-6" />
        </button>
      )}
    </>
  )
}

Sidebar.displayName = 'Sidebar'
