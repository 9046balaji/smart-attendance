import { useState, useEffect, useRef } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { useAuthStore } from '@/store/authStore'
import { useUIStore } from '@/store/uiStore'
import { useDeviceStatus } from '@/hooks/useRealtime'
import { cn } from '@/utils/cn'
import { getRoleLabel } from '@/utils/roleGuard'
import {
  Menu,
  Bell,
  LogOut,
  User,
  Lock,
  ChevronDown,
  Wifi,
  WifiOff,
  AlertCircle,
} from 'lucide-react'
import type { Role } from '@/types/api'

// Page titles mapping
const PAGE_TITLES: Record<string, string> = {
  '/overview': 'Overview',
  '/attendance': 'Attendance',
  '/sessions': 'Sessions',
  '/override': 'Manual Override',
  '/students': 'Students & Enrollment',
  '/timetable': 'Timetable',
  '/summary': 'Reports & Summary',
  '/devices': 'Edge Devices',
  '/compliance': 'R22 Compliance',
  '/leave-od': 'Leave & OD Requests',
  '/notifications': 'Notifications',
  '/analytics': 'Analytics Dashboard',
  '/student/portal': 'Student Portal',
  '/mooc': 'MOOC Tracking',
  '/users': 'User Management',
  '/audit': 'Audit Log',
}

// Role badge colors
const ROLE_COLORS: Record<Role, string> = {
  superadmin: 'bg-red-500/20 text-red-400 border-red-500/30',
  admin: 'bg-orange-500/20 text-orange-400 border-orange-500/30',
  faculty: 'bg-cyan/20 text-cyan border-cyan/30',
  viewer: 'bg-gray-500/20 text-gray-400 border-gray-500/30',
  student: 'bg-green-500/20 text-green-400 border-green-500/30',
}

// Notification type
interface Notification {
  id: string
  message: string
  type: 'warning' | 'error' | 'info'
  timestamp: string
  read: boolean
}

// Mock notifications data
const MOCK_NOTIFICATIONS: Notification[] = [
  {
    id: '1',
    message: 'Device LAB-101 is offline',
    type: 'error',
    timestamp: '2 min ago',
    read: false,
  },
  {
    id: '2',
    message: '3 students below 75% attendance in CS-202',
    type: 'warning',
    timestamp: '15 min ago',
    read: false,
  },
  {
    id: '3',
    message: 'Weekly review cycle completed',
    type: 'info',
    timestamp: '1 hour ago',
    read: true,
  },
]

// Real-time clock hook
const useClock = () => {
  const [time, setTime] = useState(new Date())
  
  useEffect(() => {
    const timer = setInterval(() => setTime(new Date()), 1000)
    return () => clearInterval(timer)
  }, [])
  
  return time
}

// Format date for display
const formatDate = (date: Date): string => {
  const days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  
  const day = days[date.getDay()]
  const dateNum = date.getDate()
  const month = months[date.getMonth()]
  const year = date.getFullYear()
  
  return `${day}, ${dateNum} ${month} ${year}`
}

// Format time for display
const formatTime = (date: Date): string => {
  let hours = date.getHours()
  const minutes = date.getMinutes().toString().padStart(2, '0')
  const ampm = hours >= 12 ? 'PM' : 'AM'
  hours = hours % 12
  hours = hours ? hours : 12
  const hoursStr = hours.toString().padStart(2, '0')
  return `${hoursStr}:${minutes} ${ampm}`
}

// User avatar component
const UserAvatar = ({ name, size = 'md' }: { name?: string; size?: 'sm' | 'md' | 'lg' }) => {
  const safeName = (name ?? '').trim() || 'User'
  const initials = safeName
    .split(' ')
    .map(n => n[0])
    .join('')
    .toUpperCase()
    .slice(0, 2)
  
  const sizeClasses = {
    sm: 'w-8 h-8 text-xs',
    md: 'w-10 h-10 text-sm',
    lg: 'w-12 h-12 text-base',
  }
  
  return (
    <div 
      className={cn(
        "flex items-center justify-center font-semibold text-white rounded-full",
        sizeClasses[size]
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
const RoleBadge = ({ role, size = 'sm' }: { role: Role; size?: 'sm' | 'md' }) => {
  const sizeClasses = {
    sm: 'px-2 py-0.5 text-[10px]',
    md: 'px-2.5 py-1 text-xs',
  }
  
  return (
    <span className={cn(
      "rounded-full font-medium border",
      sizeClasses[size],
      ROLE_COLORS[role]
    )}>
      {getRoleLabel(role)}
    </span>
  )
}

// Notification bell component
const NotificationBell = ({ 
  notifications, 
  offlineAlerts 
}: { 
  notifications: Notification[]
  offlineAlerts: number 
}) => {
  const [isOpen, setIsOpen] = useState(false)
  const dropdownRef = useRef<HTMLDivElement>(null)
  const unreadCount = notifications.filter(n => !n.read).length
  
  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }
    
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])
  
  const getNotificationIcon = (type: string) => {
    switch (type) {
      case 'error':
        return <WifiOff className="w-4 h-4 text-red-400" />
      case 'warning':
        return <AlertCircle className="w-4 h-4 text-warning" />
      default:
        return <Wifi className="w-4 h-4 text-cyan" />
    }
  }
  
  return (
    <div className="relative" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className={cn(
          "relative p-2.5 rounded-xl transition-all duration-200",
          isOpen ? "bg-white/10 text-white" : "text-gray-400 hover:bg-white/5 hover:text-gray-200"
        )}
      >
        <Bell className="w-5 h-5" />
        {(unreadCount > 0 || offlineAlerts > 0) && (
          <span className="absolute top-1.5 right-1.5 w-2.5 h-2.5 bg-warning rounded-full animate-pulse" />
        )}
      </button>
      
      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: 10, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.95 }}
            transition={{ duration: 0.2 }}
            className="absolute right-0 top-full mt-2 w-80 z-50"
            style={{
              background: 'rgba(13, 21, 48, 0.95)',
              backdropFilter: 'blur(20px)',
              border: '1px solid rgba(255,255,255,0.08)',
              borderRadius: '16px',
            }}
          >
            <div className="p-4 border-b border-white/10">
              <div className="flex items-center justify-between">
                <h3 className="font-sora font-semibold text-white">Notifications</h3>
                {unreadCount > 0 && (
                  <span className="px-2 py-0.5 bg-cyan/20 text-cyan text-xs rounded-full">
                    {unreadCount} new
                  </span>
                )}
              </div>
            </div>
            
            <div className="max-h-80 overflow-y-auto">
              {notifications.length === 0 ? (
                <div className="p-8 text-center text-muted">
                  <Bell className="w-8 h-8 mx-auto mb-3 opacity-50" />
                  <p className="text-sm">No notifications</p>
                </div>
              ) : (
                notifications.map((notification, index) => (
                  <motion.div
                    key={notification.id}
                    initial={{ opacity: 0, x: -20 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: index * 0.05 }}
                    className={cn(
                      "p-4 border-b border-white/5 last:border-0 cursor-pointer transition-colors",
                      !notification.read ? "bg-white/5" : "hover:bg-white/5"
                    )}
                  >
                    <div className="flex items-start gap-3">
                      <div className="mt-0.5">
                        {getNotificationIcon(notification.type)}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className={cn(
                          "text-sm",
                          !notification.read ? "text-white font-medium" : "text-gray-300"
                        )}>
                          {notification.message}
                        </p>
                        <p className="text-xs text-muted mt-1">{notification.timestamp}</p>
                      </div>
                      {!notification.read && (
                        <div className="w-2 h-2 bg-cyan rounded-full mt-2 shrink-0" />
                      )}
                    </div>
                  </motion.div>
                ))
              )}
            </div>
            
            {offlineAlerts > 0 && (
              <div className="p-3 border-t border-white/10">
                <div className="flex items-center gap-2 px-3 py-2 bg-warning/10 border border-warning/20 rounded-lg">
                  <AlertCircle className="w-4 h-4 text-warning shrink-0" />
                  <p className="text-xs text-warning">
                    {offlineAlerts} device{offlineAlerts > 1 ? 's' : ''} offline
                  </p>
                </div>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

// User dropdown component
const UserDropdown = ({ 
  user, 
  onLogout 
}: { 
  user: { displayName: string; role: Role; email?: string }
  onLogout: () => void 
}) => {
  const [isOpen, setIsOpen] = useState(false)
  const dropdownRef = useRef<HTMLDivElement>(null)
  
  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }
    
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])
  
  return (
    <div className="relative" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className={cn(
          "flex items-center gap-3 p-1.5 pr-3 rounded-xl transition-all duration-200",
          isOpen ? "bg-white/10" : "hover:bg-white/5"
        )}
      >
        <UserAvatar name={user.displayName} size="md" />
        <div className="hidden md:block text-left">
          <p className="text-sm font-medium text-white">{user.displayName}</p>
          <RoleBadge role={user.role} size="sm" />
        </div>
        <ChevronDown className={cn(
          "w-4 h-4 text-gray-400 transition-transform duration-200 hidden md:block",
          isOpen && "rotate-180"
        )} />
      </button>
      
      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: 10, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.95 }}
            transition={{ duration: 0.2 }}
            className="absolute right-0 top-full mt-2 w-72 z-50"
            style={{
              background: 'rgba(13, 21, 48, 0.95)',
              backdropFilter: 'blur(20px)',
              border: '1px solid rgba(255,255,255,0.08)',
              borderRadius: '16px',
            }}
          >
            {/* User info */}
            <div className="p-4 border-b border-white/10">
              <div className="flex items-center gap-3">
                <UserAvatar name={user.displayName} size="lg" />
                <div className="flex-1 min-w-0">
                  <p className="font-semibold text-white truncate">{user.displayName}</p>
                  <RoleBadge role={user.role} size="md" />
                  {user.email && (
                    <p className="text-xs text-muted mt-1 truncate">{user.email}</p>
                  )}
                </div>
              </div>
            </div>
            
            {/* Menu items */}
            <div className="p-2">
              <button className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-gray-300 hover:bg-white/5 hover:text-white transition-colors">
                <User className="w-4 h-4" />
                <span className="text-sm font-medium">Profile</span>
              </button>
              <button className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-gray-300 hover:bg-white/5 hover:text-white transition-colors">
                <Lock className="w-4 h-4" />
                <span className="text-sm font-medium">Change Password</span>
              </button>
            </div>
            
            {/* Logout */}
            <div className="p-2 border-t border-white/10">
              <button
                onClick={onLogout}
                className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-red-400 hover:bg-red-500/10 transition-colors"
              >
                <LogOut className="w-4 h-4" />
                <span className="text-sm font-medium">Logout</span>
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

// Main Header Component
export const Header = (): JSX.Element => {
  const { user, logout } = useAuthStore()
  const { toggleSidebar, setAlerts } = useUIStore()
  const location = useLocation()
  const navigate = useNavigate()
  const time = useClock()
  const { offlineAlerts } = useDeviceStatus()
  
  // Get current page title
  const pageTitle = PAGE_TITLES[location.pathname] || 'Dashboard'
  
  useEffect(() => {
    setAlerts(offlineAlerts)
  }, [offlineAlerts, setAlerts])
  
  const handleLogout = () => {
    logout()
    navigate('/login', { replace: true })
  }
  
  if (!user) return <></>
  
  return (
    <header 
      className="h-16 shrink-0 z-20 sticky top-0"
      style={{
        background: 'rgba(13, 21, 48, 0.8)',
        backdropFilter: 'blur(20px)',
        borderBottom: '1px solid rgba(255,255,255,0.08)',
      }}
    >
      <div className="h-full flex items-center justify-between px-4 lg:px-6">
        {/* Left: Toggle + Page Title */}
        <div className="flex items-center gap-4">
          {/* Sidebar toggle (visible on desktop) */}
          <button
            onClick={toggleSidebar}
            className="hidden lg:flex p-2 rounded-xl text-gray-400 hover:bg-white/5 hover:text-gray-200 transition-colors"
          >
            <Menu className="w-5 h-5" />
          </button>
          
          {/* Page Title */}
          <motion.h1 
            key={pageTitle}
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            className="font-sora font-bold text-xl text-white"
          >
            {pageTitle}
          </motion.h1>
        </div>
        
        {/* Right: Clock + Notifications + User */}
        <div className="flex items-center gap-2 md:gap-4">
          {/* Real-time clock (hidden on mobile) */}
          <div className="hidden md:flex items-center gap-2 text-sm">
            <span className="text-muted">{formatDate(time)}</span>
            <span className="text-gray-200 font-mono font-medium">·</span>
            <span className="text-cyan font-mono font-medium">{formatTime(time)}</span>
          </div>
          
          {/* Divider */}
          <div className="hidden md:block w-px h-6 bg-white/10" />
          
          {/* Notifications */}
          <NotificationBell 
            notifications={MOCK_NOTIFICATIONS} 
            offlineAlerts={offlineAlerts} 
          />
          
          {/* User dropdown */}
          <UserDropdown 
            user={{ displayName: user.displayName, role: user.role, email: user.email }}
            onLogout={handleLogout}
          />
        </div>
      </div>
    </header>
  )
}

Header.displayName = 'Header'
