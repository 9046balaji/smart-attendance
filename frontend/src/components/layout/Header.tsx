import { useAuthStore } from '@/store/authStore'
import { Bell, LogOut, User as UserIcon } from 'lucide-react'
import { format } from 'date-fns'
import { useState, useEffect } from 'react'

export const Header = () => {
  const { user, logout } = useAuthStore()
  const [time, setTime] = useState(new Date())

  useEffect(() => {
    const timer = setInterval(() => setTime(new Date()), 1000)
    return () => clearInterval(timer)
  }, [])

  return (
    <header className="h-16 border-b border-white/10 glass flex items-center justify-between px-6 z-20 shrink-0">
      <div className="font-sora text-sm text-gray-400">
        {format(time, 'EEEE, MMMM do, yyyy')} <span className="text-gray-200 ml-2 font-mono">{format(time, 'HH:mm:ss')}</span>
      </div>

      <div className="flex items-center gap-4">
        <button className="relative p-2 rounded-full hover:bg-white/10 text-gray-400 transition-colors">
          <Bell size={20} />
          <span className="absolute top-1.5 right-1.5 w-2 h-2 bg-red-500 rounded-full animate-pulse" />
        </button>
        
        <div className="flex items-center gap-3 border-l border-white/10 pl-4">
          <div className="text-right hidden sm:block">
            <div className="text-sm font-medium text-white">{user?.name}</div>
            <div className="text-xs text-accent-cyan uppercase tracking-wider">{user?.role}</div>
          </div>
          <div className="w-9 h-9 rounded-full bg-vignan-blue flex items-center justify-center">
            <UserIcon size={18} className="text-white" />
          </div>
          <button 
            onClick={logout}
            className="p-2 rounded-full hover:bg-white/10 text-gray-400 hover:text-red-400 transition-colors ml-2"
          >
            <LogOut size={20} />
          </button>
        </div>
      </div>
    </header>
  )
}