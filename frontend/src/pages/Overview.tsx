import { PageHeader } from '@/components/ui/PageHeader'
import { MetricCard } from '@/components/ui/MetricCard'
import { GlassCard } from '@/components/ui/GlassCard'
import { Badge } from '@/components/ui/Badge'
import { AttendanceTrend } from '@/components/charts/AttendanceTrend'
import { useRealtime } from '@/hooks/useRealtime'
import { Users, Camera, MonitorPlay, ShieldAlert } from 'lucide-react'
import { motion, AnimatePresence } from 'framer-motion'
import { formatTime } from '@/utils/formatters'

export const Overview = () => {
  const { stats, events } = useRealtime()

  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="space-y-6">
      <PageHeader title="Dashboard Overview" description="Real-time monitoring and analytics" />
      
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard title="Present Today" value={stats.presentToday} icon={<Users />} color="cyan" trend="+12% vs last wk" />
        <MetricCard title="Events Detected" value={stats.eventsToday} icon={<Camera />} color="violet" />
        <MetricCard title="Active Sessions" value={stats.activeSessions} icon={<MonitorPlay />} color="green" />
        <MetricCard title="Online Devices" value={stats.onlineDevices} icon={<ShieldAlert />} color={stats.onlineDevices < 5 ? 'red' : 'cyan'} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <AttendanceTrend />
          <GlassCard>
            <h3 className="text-lg font-medium text-white mb-4">Today's Schedule</h3>
            <div className="space-y-4">
              {[1, 2, 3].map((_, i) => (
                <div key={i} className="flex items-center gap-4 p-3 rounded-lg bg-white/5 border border-white/5">
                  <div className="w-16 text-center shadow">
                    <div className="text-sm font-bold text-white">09:00</div>
                    <div className="text-xs text-gray-500">10:40</div>
                  </div>
                  <div className="w-1 h-12 bg-accent-cyan rounded-full" />
                  <div className="flex-1">
                    <div className="text-white font-medium">Database Management Systems</div>
                    <div className="text-sm text-gray-400">Classroom A-101 • Section B</div>
                  </div>
                  <Badge status={i===0 ? 'active' : 'completed'}>{i===0 ? 'Ongoing' : 'Completed'}</Badge>
                </div>
              ))}
            </div>
          </GlassCard>
        </div>
        
        <GlassCard className="flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-medium text-white">Live Feed</h3>
            <span className="relative flex h-3 w-3">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-green-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-3 w-3 bg-green-500"></span>
            </span>
          </div>
          
          <div className="flex-1 overflow-y-auto space-y-3 pr-2 -mr-2">
            <AnimatePresence>
              {events.map((ev) => (
                <motion.div 
                  key={ev.id}
                  initial={{ opacity: 0, x: -20, height: 0 }}
                  animate={{ opacity: 1, x: 0, height: 'auto' }}
                  className="p-3 rounded-lg bg-white/5 border border-white/5 flex flex-col gap-2"
                >
                  <div className="flex justify-between items-start">
                    <span className="text-sm font-medium text-white">{ev.studentName}</span>
                    <span className="text-xs text-gray-500 shrink-0">{formatTime(ev.timestamp)}</span>
                  </div>
                  <div className="flex justify-between items-center text-xs">
                    <span className="text-gray-400">{ev.roomId}</span>
                    <Badge status="Present">{ev.confidence}% Match</Badge>
                  </div>
                </motion.div>
              ))}
              {events.length === 0 && (
                <div className="text-center text-gray-500 py-8 text-sm">Waiting for events...</div>
              )}
            </AnimatePresence>
          </div>
        </GlassCard>
      </div>
    </motion.div>
  )
}