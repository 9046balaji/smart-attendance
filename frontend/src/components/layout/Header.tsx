import { useState, useEffect, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuthStore } from '@/store/authStore';
import { useUIStore } from '@/store/uiStore';
import { useDeviceStatus } from '@/hooks/useRealtime';
import { cn } from '@/utils/cn';
import { getRoleLabel } from '@/utils/roleGuard';
import { ReadOnlyNotice } from '@/components/ui/ReadOnlyNotice';
import {
  Menu,
  Bell,
  ChevronDown,
  Wifi,
  WifiOff,
  AlertCircle,
  LogOut,
  Clock as ClockIcon,
  Sun,
  Moon,
} from 'lucide-react';
import type { Role } from '@/types/api';
import { ALL_NAV_ENTRIES } from '@/config/navigation';

/**
 * Longer, more descriptive titles for the header, where the map has one.
 *
 * This map used to be the ONLY source, and it silently fell back to
 * "Dashboard Console" for every route it had not been updated with — so the
 * header read "Dashboard Console" while the page below it read "Grievance
 * Desk". Anything missing here now resolves from the navigation config
 * instead of a generic fallback.
 */
const PAGE_TITLES: Record<string, string> = {
  // Alias routes: App.tsx serves the scanner at two paths, and only one of
  // them is a nav entry — so the alias fell through to the generic fallback.
  '/attendance/scan': 'Section Attendance Scanner',
  '/section-attendance': 'Section Attendance Scanner',

  '/overview': 'Overview Dashboard',
  '/attendance': 'Attendance Logs',
  '/sessions': 'Live Class Sessions',
  '/override': 'Manual Override Console',
  '/students': 'Students Directory',
  '/student-hierarchy': 'Student Hierarchy',
  '/timetable': 'Class Timetable',
  '/summary': 'Reports & Summary',
  '/devices': 'Edge Devices Console',
  '/compliance': 'R22 Compliance Ledger',
  '/leave-od': 'Leave & OD Desk',
  '/notifications': 'Notification Center',
  '/analytics': 'Analytics Console',
  '/student-analytics': 'Student Analytics',
  '/student-reports': 'Student Reports',
  '/student/portal': 'Student Portal',
  '/mooc': 'MOOC & Credit Tracking',
  '/mark-appeal': 'Mark Appeal Review',
  '/users': 'User Management',
  '/audit': 'System Audit Log',
  '/agents': 'AI Agent Operations',
};

const ROLE_COLORS: Record<Role, string> = {
  superadmin: 'bg-rose-50 dark:bg-rose-500/20 text-rose-700 dark:text-rose-400 border border-rose-200 dark:border-rose-500/30',
  admin: 'bg-amber-50 dark:bg-amber-500/20 text-amber-700 dark:text-amber-400 border border-amber-200 dark:border-amber-500/30',
  faculty: 'bg-cyan-50 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-200 dark:border-cyan-500/30',
  viewer: 'bg-slate-100 dark:bg-slate-500/20 text-slate-700 dark:text-slate-400 border border-slate-200 dark:border-slate-500/30',
  student: 'bg-emerald-50 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-500/30',
};

interface Notification {
  id: string;
  message: string;
  type: 'warning' | 'error' | 'info';
  timestamp: string;
  read: boolean;
}

const MOCK_NOTIFICATIONS: Notification[] = [
  {
    id: '1',
    message: 'Edge Node LAB-101 is offline',
    type: 'error',
    timestamp: '2 min ago',
    read: false,
  },
  {
    id: '2',
    message: '3 students below 75% cutoff threshold in CS-202',
    type: 'warning',
    timestamp: '15 min ago',
    read: false,
  },
  {
    id: '3',
    message: 'Weekly attendance review cycle completed',
    type: 'info',
    timestamp: '1 hour ago',
    read: true,
  },
];

const useClock = () => {
  const [time, setTime] = useState(new Date());

  useEffect(() => {
    const timer = setInterval(() => setTime(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  return time;
};

const formatDate = (date: Date): string => {
  const days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  return `${days[date.getDay()]}, ${date.getDate()} ${months[date.getMonth()]} ${date.getFullYear()}`;
};

const formatTime = (date: Date): string => {
  let hours = date.getHours();
  const minutes = date.getMinutes().toString().padStart(2, '0');
  const ampm = hours >= 12 ? 'PM' : 'AM';
  hours = hours % 12 || 12;
  return `${hours.toString().padStart(2, '0')}:${minutes} ${ampm}`;
};

const UserAvatar = ({ name, size = 'md' }: { name?: string; size?: 'sm' | 'md' | 'lg' }) => {
  const safeName = (name ?? '').trim() || 'User';
  const initials = safeName
    .split(' ')
    .map((n) => n[0])
    .join('')
    .toUpperCase()
    .slice(0, 2);

  const sizeClasses = {
    sm: 'w-7 h-7 text-xs',
    md: 'w-9 h-9 text-xs font-bold',
    lg: 'w-11 h-11 text-sm font-bold',
  };

  return (
    <div
      className={cn(
        'flex items-center justify-center font-sora font-bold text-white rounded-xl shadow-md',
        sizeClasses[size]
      )}
      style={{
        background: 'linear-gradient(135deg, #0ea5e9 0%, #6366f1 100%)',
      }}
    >
      {initials}
    </div>
  );
};

const RoleBadge = ({ role, size = 'sm' }: { role: Role; size?: 'sm' | 'md' }) => {
  const sizeClasses = {
    sm: 'px-2 py-0.5 text-[10px]',
    md: 'px-2.5 py-1 text-xs',
  };

  return (
    <span className={cn('rounded-full font-sora font-semibold border', sizeClasses[size], ROLE_COLORS[role])}>
      {getRoleLabel(role)}
    </span>
  );
};

const NotificationBell = ({
  notifications,
  offlineAlerts,
}: {
  notifications: Notification[];
  offlineAlerts: number;
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const unreadCount = notifications.filter((n) => !n.read).length;

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const getNotificationIcon = (type: string) => {
    switch (type) {
      case 'error':
        return <WifiOff className="w-4 h-4 text-rose-500" />;
      case 'warning':
        return <AlertCircle className="w-4 h-4 text-amber-500" />;
      default:
        return <Wifi className="w-4 h-4 text-[#0ea5e9]" />;
    }
  };

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className={cn(
          'relative p-2 rounded-xl transition-all duration-200 cursor-pointer border',
          isOpen
            ? 'bg-slate-200 dark:bg-white/10 text-[#0ea5e9] border-[#0ea5e9]/40'
            : 'text-slate-600 dark:text-slate-300 border-slate-300 dark:border-white/5 hover:bg-slate-100 dark:hover:bg-white/5'
        )}
      >
        <Bell className="w-4 h-4" />
        {(unreadCount > 0 || offlineAlerts > 0) && (
          <span className="absolute top-1.5 right-1.5 w-2 h-2 bg-amber-500 rounded-full animate-pulse" />
        )}
      </button>

      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: 10, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.95 }}
            transition={{ duration: 0.2 }}
            className="absolute right-0 top-full mt-2 w-80 z-50 bg-white dark:bg-slate-900 border border-slate-200 dark:border-white/10 rounded-xl shadow-2xl backdrop-blur-2xl text-slate-900 dark:text-slate-100"
          >
            <div className="p-4 border-b border-slate-200 dark:border-white/10 flex items-center justify-between">
              <h3 className="font-sora font-bold text-slate-900 dark:text-white text-xs">Notifications</h3>
              {unreadCount > 0 && (
                <span className="px-2 py-0.5 bg-cyan-500/20 text-[#0ea5e9] dark:text-cyan-400 border border-cyan-500/30 text-[10px] rounded-full font-bold">
                  {unreadCount} new
                </span>
              )}
            </div>

            <div className="max-h-80 overflow-y-auto divide-y divide-slate-100 dark:divide-white/5">
              {notifications.length === 0 ? (
                <div className="p-8 text-center text-slate-500">
                  <Bell className="size-icon-tile mx-auto mb-3 opacity-40" />
                  <p className="text-xs font-medium">No notifications</p>
                </div>
              ) : (
                notifications.map((notification) => (
                  <div key={notification.id} className="p-3.5 hover:bg-slate-100 dark:hover:bg-white/5 transition-colors cursor-pointer">
                    <div className="flex items-start gap-3">
                      <div className="mt-0.5">{getNotificationIcon(notification.type)}</div>
                      <div className="flex-1 min-w-0 font-mono text-xs">
                        <p className="font-medium text-slate-800 dark:text-slate-200">{notification.message}</p>
                        <p className="text-[10px] text-slate-500 dark:text-slate-400 mt-1">{notification.timestamp}</p>
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>

            {offlineAlerts > 0 && (
              <div className="p-3 border-t border-slate-200 dark:border-white/10">
                <div className="flex items-center gap-2 px-3 py-2 bg-amber-500/10 border border-amber-500/30 rounded-xl text-xs font-mono text-amber-600 dark:text-amber-300">
                  <AlertCircle className="w-4 h-4 shrink-0" />
                  <span>{offlineAlerts} edge device(s) offline</span>
                </div>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

const UserDropdown = ({
  user,
  onLogout,
}: {
  user: { displayName: string; role: Role; email?: string };
  onLogout: () => void;
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className={cn(
          'flex items-center gap-2.5 p-1.5 pr-2.5 rounded-xl transition-all border cursor-pointer',
          isOpen
            ? 'bg-slate-200 dark:bg-white/10 border-[#0ea5e9]/40 text-slate-900 dark:text-white'
            : 'border-slate-300 dark:border-white/5 hover:bg-slate-100 dark:hover:bg-white/5 text-slate-700 dark:text-slate-300'
        )}
      >
        <UserAvatar name={user.displayName} size="md" />
        <div className="hidden md:block text-left">
          <p className="text-xs font-sora font-bold text-slate-900 dark:text-white truncate">{user.displayName || 'User'}</p>
          <RoleBadge role={user.role} size="sm" />
        </div>
        <ChevronDown
          className={cn('w-4 h-4 text-slate-500 transition-transform duration-200 hidden md:block', isOpen && 'rotate-180')}
        />
      </button>

      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: 10, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.95 }}
            transition={{ duration: 0.2 }}
            className="absolute right-0 top-full mt-2 w-72 z-50 bg-white dark:bg-slate-900 border border-slate-200 dark:border-white/10 rounded-xl shadow-2xl backdrop-blur-2xl p-4 text-slate-900 dark:text-slate-100 space-y-3 font-mono text-xs"
          >
            <div className="flex items-center gap-3 border-b border-slate-200 dark:border-white/10 pb-3">
              <UserAvatar name={user.displayName} size="lg" />
              <div className="flex-1 min-w-0">
                <p className="font-sora font-bold text-sm text-slate-900 dark:text-white truncate">{user.displayName || 'User'}</p>
                <RoleBadge role={user.role} size="sm" />
                {user.email && <p className="text-[11px] text-slate-500 mt-1 truncate">{user.email}</p>}
              </div>
            </div>

            <button
              onClick={() => {
                setIsOpen(false);
                onLogout();
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-sora font-semibold text-rose-500 hover:bg-rose-500/10 border border-rose-500/20 transition-all cursor-pointer"
            >
              <LogOut className="w-4 h-4" />
              Sign Out Session
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

export const Header = (): JSX.Element => {
  const { user, role: storeRole, logout } = useAuthStore();
  const { theme, toggleTheme, toggleSidebar, setAlerts } = useUIStore();
  const location = useLocation();
  const navigate = useNavigate();
  const time = useClock();
  const { offlineAlerts } = useDeviceStatus();

  const pageTitle =
    PAGE_TITLES[location.pathname] ??
    ALL_NAV_ENTRIES.find((entry) => entry.path === location.pathname)?.label ??
    'Dashboard Console';

  useEffect(() => {
    setAlerts(offlineAlerts);
  }, [offlineAlerts, setAlerts]);

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  const effectiveRole = user?.role ?? storeRole;
  const displayName = user?.displayName ?? '';
  const userEmail = user?.email;

  return (
    <header className="h-16 shrink-0 z-20 sticky top-0 bg-white/80 dark:bg-[#0a0f1e]/80 backdrop-blur-xl border-b border-slate-200 dark:border-white/10 transition-colors duration-200">
      <div className="h-full flex items-center justify-between px-4 lg:px-6">
        <div className="flex items-center gap-4">
          <button
            onClick={toggleSidebar}
            className="hidden lg:flex p-2 rounded-xl text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-white/10 transition-colors border border-slate-200 dark:border-white/5 cursor-pointer"
          >
            <Menu className="w-4 h-4" />
          </button>

          <motion.h1
            key={pageTitle}
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            className="font-sora font-bold text-lg md:text-xl text-slate-900 dark:text-white flex items-center gap-2"
          >
            {pageTitle}
          </motion.h1>

          {/* T7.6 — read-only is a property of the SESSION, not of a page, so it
              lives here rather than in PageShell: the header is the one element
              every route passes through. Renders nothing for roles that can
              write. */}
          <ReadOnlyNotice />
        </div>

        <div className="flex items-center gap-3">
          <div className="hidden md:flex items-center gap-2 text-xs font-mono">
            <span className="text-slate-500 dark:text-slate-400 font-bold">{formatDate(time)}</span>
            <span className="text-slate-400 font-bold">·</span>
            <span className="text-[#0ea5e9] font-bold bg-[#0ea5e9]/10 border border-[#0ea5e9]/20 px-2.5 py-1 rounded-full flex items-center gap-1">
              <ClockIcon className="w-3.5 h-3.5 text-[#0ea5e9]" />
              {formatTime(time)}
            </span>
          </div>

          <button
            type="button"
            onClick={toggleTheme}
            title={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
            className="p-2 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer transition-all flex items-center justify-center"
          >
            {theme === 'dark' ? (
              <Sun className="w-4 h-4 text-amber-400" />
            ) : (
              <Moon className="w-4 h-4 text-[#6366f1]" />
            )}
          </button>

          <div className="hidden md:block w-px h-6 bg-slate-200 dark:bg-white/10" />

          <NotificationBell notifications={MOCK_NOTIFICATIONS} offlineAlerts={offlineAlerts} />

          <UserDropdown
            user={{ displayName: displayName, role: effectiveRole ?? 'faculty', email: userEmail }}
            onLogout={handleLogout}
          />
        </div>
      </div>
    </header>
  );
};

Header.displayName = 'Header';
