import { useState } from 'react'
import { NavLink } from 'react-router-dom'
import { useAuthStore } from '@/store/authStore'
import { canAccessPage } from '@/utils/roleGuard'
import { motion } from 'framer-motion'
import clsx from 'clsx'
import { 
  LayoutDashboard, Users, Calendar, Clock, 
  Camera, FileText, MonitorPlay, ShieldAlert, 
  Settings, ChevronLeft, ChevronRight, CheckSquare
} from 'lucide-react'

const MENU_ITEMS = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard, path: '/overview' },
  { id: 'attendance', label: 'Attendance Feed', icon: Clock, path: '/attendance' },
  { id: 'sessions', label: 'Sessions', icon: MonitorPlay, path: '/sessions' },
  { id: 'override', label: 'Manual Override', icon: CheckSquare, path: '/override' },
  { id: 'students', label: 'Students & Enrollment', icon: Users, path: '/students' },
  { id: 'timetable', label: 'Timetable', icon: Calendar, path: '/timetable' },
  { id: 'summary', label: 'Reports & Summary', icon: FileText, path: '/summary' },
  { id: 'devices', label: 'Edge Devices', icon: Camera, path: '/devices' },
  { id: 'users', label: 'User Management', icon: Settings, path: '/users' },
  { id: 'audit', label: 'Audit Log', icon: ShieldAlert, path: '/audit' },
]

export const Sidebar = () => {
  const [collapsed, setCollapsed] = useState(false)
  const user = useAuthStore(state => state.user)

  if (!user) return null

  const allowedItems = MENU_ITEMS.filter(item => canAccessPage(user.role, item.id))

  return (
    <motion.aside 
      animate={{ width: collapsed ? 80 : 260 }}
      className="h-full border-r border-white/10 glass flex flex-col pt-6 pb-4 relative z-20 shrink-0"
    >
      <div className="flex items-center px-4 mb-8">
        <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-accent-cyan to-accent-violet flex items-center justify-center shrink-0">
          <Camera className="w-6 h-6 text-white" />
        </div>
        {!collapsed && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="ml-3">
            <h1 className="font-sora font-bold text-sm leading-tight text-glow-cyan tracking-wide">
              VIGNAN<br/>SMARTCLASS
            </h1>
          </motion.div>
        )}
      </div>

      <nav className="flex-1 px-2 space-y-1 overflow-y-auto">
        {allowedItems.map(item => (
          <NavLink
            key={item.id}
            to={item.path}
            className={({ isActive }) => clsx(
              'flex items-center px-3 py-2.5 rounded-lg transition-colors group',
              isActive 
                ? 'bg-white/10 text-accent-cyan shadow-[inset_2px_0_0_0_#00d4ff]' 
                : 'text-gray-400 hover:bg-white/5 hover:text-gray-200'
            )}
          >
            <item.icon className="w-5 h-5 shrink-0" />
            {!collapsed && <span className="ml-3 font-medium text-sm">{item.label}</span>}
          </NavLink>
        ))}
      </nav>

      <button 
        onClick={() => setCollapsed(!collapsed)}
        className="mx-4 mt-auto p-2 rounded-lg hover:bg-white/10 text-gray-400 self-end transition-colors"
      >
        {collapsed ? <ChevronRight size={20} /> : <ChevronLeft size={20} />}
      </button>
    </motion.aside>
  )
}