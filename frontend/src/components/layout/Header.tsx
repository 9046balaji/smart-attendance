import { useState, useEffect, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuthStore } from '@/store/authStore';
import { useUIStore } from '@/store/uiStore';
import { useDeviceStatus } from '@/hooks/useRealtime';
import { cn } from '@/utils/cn';
import { getRoleLabel } from '@/utils/roleGuard';
import {
  Menu,
  Bell,
  ChevronDown,
  Wifi,
  WifiOff,
  AlertCircle,
  LogOut,
  Sparkles,
  Clock as ClockIcon,
} from 'lucide-react';
import type { Role } from '@/types/api';

// Page titles mapping
const PAGE_TITLES: Record<string, string> = {
  '/overview': 'Overview Dashboard',
  '/attendance': 'Attendance Logs',
  '/sessions': 'Live Class Sessions',
  '/override': 'Manual Override Console',
  '/students': 'Students & Enrollment',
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
  superadmin: 'bg-rose-500/20 text-rose-400 border-rose-500/30',
  admin: 'bg-amber-500/20 text-amber-400 border-amber-500/30',
  faculty: 'bg-cyan-500/20 text-cyan-400 border-cyan-500/30',
  viewer: 'bg-slate-500/20 text-slate-400 border-slate-500/30',
  student: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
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
        'flex items-center justify-center font-sora font-bold text-white rounded-xl shadow-lg shadow-cyan-950/40',
        sizeClasses[size]
      )}
      style={{
        background: 'linear-gradient(135deg, #06b6d4 0%, #7c3aed 100%)',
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
        return <WifiOff className="w-4 h-4 text-rose-400" />;
      case 'warning':
        return <AlertCircle className="w-4 h-4 text-amber-400" />;
      default:
        return <Wifi className="w-4 h-4 text-cyan-400" />;
    }
  };

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className={cn(
          'relative p-2.5 rounded-xl transition-all duration-200 cursor-pointer border',
          isOpen
            ? 'bg-white/10 text-cyan-400 border-cyan-500/40'
            : 'text-slate-400 border-white/5 hover:bg-white/5 hover:text-slate-100'
        )}
      >
        <Bell className="w-4 h-4" />
        {(unreadCount > 0 || offlineAlerts > 0) && (
          <span className="absolute top-1.5 right-1.5 w-2 h-2 bg-amber-400 rounded-full animate-pulse" />
        )}
      </button>

      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: 10, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.95 }}
            transition={{ duration: 0.2 }}
            className="absolute right-0 top-full mt-2 w-80 z-50 bg-slate-900/95 border border-white/10 rounded-2xl shadow-2xl backdrop-blur-2xl text-slate-100"
          >
            <div className="p-4 border-b border-white/10 flex items-center justify-between">
              <h3 className="font-sora font-semibold text-slate-100 text-sm">Notifications</h3>
              {unreadCount > 0 && (
                <span className="px-2 py-0.5 bg-cyan-500/20 text-cyan-400 border border-cyan-500/30 text-[10px] rounded-full font-bold">
                  {unreadCount} new
                </span>
              )}
            </div>

            <div className="max-h-80 overflow-y-auto divide-y divide-white/5">
              {notifications.length === 0 ? (
                <div className="p-8 text-center text-slate-400">
                  <Bell className="w-8 h-8 mx-auto mb-3 opacity-40" />
                  <p className="text-xs font-medium">No notifications</p>
                </div>
              ) : (
                notifications.map((notification) => (
                  <div key={notification.id} className="p-3.5 hover:bg-white/5 transition-colors cursor-pointer">
                    <div className="flex items-start gap-3">
                      <div className="mt-0.5">{getNotificationIcon(notification.type)}</div>
                      <div className="flex-1 min-w-0">
                        <p className="text-xs font-medium text-slate-200">{notification.message}</p>
                        <p className="text-[10px] text-slate-400 font-mono mt-1">{notification.timestamp}</p>
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>

            {offlineAlerts > 0 && (
              <div className="p-3 border-t border-white/10">
                <div className="flex items-center gap-2 px-3 py-2 bg-amber-500/10 border border-amber-500/20 rounded-xl text-xs text-amber-300">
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
          'flex items-center gap-3 p-1.5 pr-3 rounded-xl transition-all border cursor-pointer',
          isOpen
            ? 'bg-white/10 border-cyan-500/40 text-slate-100'
            : 'border-white/5 hover:bg-white/5 text-slate-300'
        )}
      >
        <UserAvatar name={user.displayName} size="md" />
        <div className="hidden md:block text-left">
          <p className="text-xs font-sora font-bold text-slate-100 truncate">{user.displayName || 'User'}</p>
          <RoleBadge role={user.role} size="sm" />
        </div>
        <ChevronDown
          className={cn('w-4 h-4 text-slate-400 transition-transform duration-200 hidden md:block', isOpen && 'rotate-180')}
        />
      </button>

      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: 10, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.95 }}
            transition={{ duration: 0.2 }}
            className="absolute right-0 top-full mt-2 w-72 z-50 bg-slate-900/95 border border-white/10 rounded-2xl shadow-2xl backdrop-blur-2xl p-4 text-slate-100 space-y-3"
          >
            <div className="flex items-center gap-3 border-b border-white/10 pb-3">
              <UserAvatar name={user.displayName} size="lg" />
              <div className="flex-1 min-w-0">
                <p className="font-sora font-bold text-sm text-slate-100 truncate">{user.displayName || 'User'}</p>
                <RoleBadge role={user.role} size="sm" />
                {user.email && <p className="text-[11px] text-slate-400 mt-1 truncate font-mono">{user.email}</p>}
              </div>
            </div>

            <button
              onClick={() => {
                setIsOpen(false);
                onLogout();
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-sora font-semibold text-rose-400 hover:bg-rose-500/20 border border-rose-500/20 transition-all cursor-pointer"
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
  const { toggleSidebar, setAlerts } = useUIStore();
  const location = useLocation();
  const navigate = useNavigate();
  const time = useClock();
  const { offlineAlerts } = useDeviceStatus();

  const pageTitle = PAGE_TITLES[location.pathname] || 'Dashboard Console';

  useEffect(() => {
    setAlerts(offlineAlerts);
  }, [offlineAlerts, setAlerts]);

  const handleLogout = () => {
    logout();
    navigate('/login', { replace: true });
  };

  const effectiveRole = user?.role ?? storeRole;
  const displayName = user?.displayName ?? '';
  const userEmail = user?.email;

  return (
    <header className="h-16 shrink-0 z-20 sticky top-0 bg-[#0a0f1e]/80 backdrop-blur-xl border-b border-white/10">
      <div className="h-full flex items-center justify-between px-4 lg:px-6">
        <div className="flex items-center gap-4">
          <button
            onClick={toggleSidebar}
            className="hidden lg:flex p-2 rounded-xl text-slate-400 hover:bg-white/10 hover:text-slate-100 transition-colors border border-white/5 cursor-pointer"
          >
            <Menu className="w-4 h-4" />
          </button>

          <motion.h1
            key={pageTitle}
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            className="font-sora font-bold text-lg md:text-xl text-slate-100 flex items-center gap-2"
          >
            {pageTitle}
          </motion.h1>
        </div>

        <div className="flex items-center gap-3">
          <div className="hidden md:flex items-center gap-2 text-xs">
            <span className="text-slate-400">{formatDate(time)}</span>
            <span className="text-slate-600 font-mono">·</span>
            <span className="text-cyan-400 font-mono font-bold bg-cyan-500/10 border border-cyan-500/20 px-2.5 py-1 rounded-full flex items-center gap-1">
              <ClockIcon className="w-3 h-3 text-cyan-400" />
              {formatTime(time)}
            </span>
          </div>

          <div className="hidden md:block w-px h-6 bg-white/10" />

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
