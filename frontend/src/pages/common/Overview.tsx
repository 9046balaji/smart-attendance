import { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Users, Activity, Shield, Monitor, AlertTriangle, CheckCircle, Clock } from 'lucide-react';
import { format } from 'date-fns';
import { useDashboardStats, useAttendanceRates, useActivityFeed } from '@/hooks/useDashboardStats';
import { useReviewCycles } from '@/hooks/useCompliance';
import { ReviewWeekBadge } from '@/components/common/ReviewWeekBadge';
import type { ActivityEvent } from '@/hooks/useDashboardStats';

interface OverviewMetricCardProps {
  title: string
  value: string | number | undefined
  icon: React.ComponentType<{ className?: string }>
  colorClass: string
  subtitle?: string
}

const MetricCard = ({ title, value, icon: Icon, colorClass, subtitle }: OverviewMetricCardProps) => (
  <div className="bg-white/5 border border-white/10 backdrop-blur-xl rounded-2xl p-6 flex items-start space-x-4">
    <div className={`p-4 rounded-xl bg-white/5 ${colorClass}`}>
      <Icon className="w-6 h-6" />
    </div>
    <div>
      <p className="text-slate-400 text-sm font-medium mb-1">{title}</p>
      <h3 className="text-2xl font-bold font-sora text-slate-100">{value}</h3>
      {subtitle && <p className="text-xs text-slate-500 mt-1">{subtitle}</p>}
    </div>
  </div>
);

const RadialGauge = ({ value, label, color = "#00d4ff" }: { value: number, label: string, color?: string }) => {
  const dashArray = 251.2; 
  const dashOffset = dashArray - (dashArray * value) / 100;
  
  return (
    <div className="flex flex-col items-center justify-center p-6 bg-white/5 border border-white/10 backdrop-blur-xl rounded-2xl">
      <div className="relative w-32 h-32 flex items-center justify-center">
        <svg className="w-full h-full transform -rotate-90">
          <circle cx="64" cy="64" r="40" className="stroke-white/10" strokeWidth="8" fill="none" />
          <motion.circle 
            initial={{ strokeDashoffset: dashArray }}
            animate={{ strokeDashoffset: dashOffset }}
            transition={{ duration: 1.5, ease: "easeOut" }}
            cx="64" cy="64" r="40" 
            stroke={color} 
            strokeWidth="8" 
            fill="none" 
            strokeLinecap="round"
            strokeDasharray={dashArray}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-2xl font-bold font-sora text-slate-100">{value}%</span>
        </div>
      </div>
      <p className="mt-4 text-sm font-medium text-slate-400">{label}</p>
    </div>
  );
};

export default function Overview() {
  const semesterStartDate = import.meta.env.VITE_SEMESTER_START_DATE ?? '';
  const activeSemester = Number(import.meta.env.VITE_ACTIVE_SEMESTER ?? 5);
  const { data: stats, isLoading: statsLoading, error: statsError, refetch: refetchStats } = useDashboardStats();
  const { data: rates, isLoading: ratesLoading } = useAttendanceRates();
  const { data: feed, isLoading: eventsLoading } = useActivityFeed(15);
  const reviewCyclesQuery = useReviewCycles({ semester: activeSemester });
  const [time, setTime] = useState(new Date());

  const completedWeeks = (reviewCyclesQuery.data ?? [])
    .filter((cycle) => cycle.status === 'completed')
    .map((cycle) => cycle.week_number);

  useEffect(() => {
    const timer = setInterval(() => setTime(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="min-h-screen bg-[#0a0f1e] text-slate-200 p-8 pb-20 font-sans">
      <div className="max-w-7xl mx-auto space-y-8">
        
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold font-sora text-white mb-2">Dashboard Overview</h1>
            <p className="text-slate-400">SmartClass Attendance System — VFSTR Area</p>
          </div>
          <div className="text-right">
            <p className="text-[#00d4ff] font-medium font-sora text-xl">{format(time, 'hh:mm:ss a')}</p>
            <p className="text-slate-500 text-sm">{format(time, 'EEEE, dd MMMM yyyy')}</p>
          </div>
        </div>

        {statsError && (
          <div className="bg-red-500/10 border border-red-500/30 text-red-300 rounded-xl p-4 flex items-center justify-between">
            <span>Unable to load dashboard stats.</span>
            <button onClick={() => refetchStats()} className="px-3 py-1 rounded bg-red-500/20 hover:bg-red-500/30">Retry</button>
          </div>
        )}

        <ReviewWeekBadge
          semesterStartDate={semesterStartDate}
          completedWeeks={completedWeeks}
        />

        {/* ROW 1: Metrics */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          <MetricCard title="Present Today" value={statsLoading ? '...' : stats?.present_today} icon={Users} colorClass="text-[#00d4ff] shadow-[0_0_15px_rgba(0,212,255,0.2)]" />
          <MetricCard title="Events Today" value={statsLoading ? '...' : stats?.events_today} icon={Activity} colorClass="text-[#7c3aed] shadow-[0_0_15px_rgba(124,58,237,0.2)]" />
          <MetricCard title="Active Sessions" value={statsLoading ? '...' : stats?.active_sessions} icon={Shield} colorClass="text-[#10b981] shadow-[0_0_15px_rgba(16,185,129,0.2)]" />
          <MetricCard 
            title="Online Devices" 
            value={statsLoading ? '.../...' : `${stats?.online_devices ?? 0}/${stats?.total_devices ?? 0}`} 
            icon={Monitor} 
            colorClass={stats?.online_devices === stats?.total_devices ? "text-slate-300" : "text-[#ef4444] shadow-[0_0_15px_rgba(239,68,68,0.2)]"} 
            subtitle={stats?.online_devices !== stats?.total_devices ? "2 Devices Offline" : "All operational"}
          />
        </div>

        {/* ROW 2: Rates */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <RadialGauge value={ratesLoading ? 0 : (rates?.today || 0)} label="Today's Rate" color="#00d4ff" />
          <RadialGauge value={ratesLoading ? 0 : (rates?.week || 0)} label="This Week" color="#7c3aed" />
          <RadialGauge value={ratesLoading ? 0 : (rates?.month || 0)} label="This Month" color="#10b981" />
        </div>

        {/* ROW 3: Chart & Schedule */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 bg-white/5 border border-white/10 backdrop-blur-xl rounded-2xl p-6 h-96 flex items-center justify-center">
             <p className="text-slate-500 border border-dashed border-slate-700 p-8 rounded-xl">Chart Area: AttendanceTrend (30 Days)</p>
          </div>
          <div className="lg:col-span-5 bg-white/5 border border-white/10 backdrop-blur-xl rounded-2xl p-6">
            <h3 className="text-lg font-bold font-sora mb-6 flex items-center">
              <Clock className="w-5 h-5 mr-2 text-[#00d4ff]" /> Today's Schedule
            </h3>
            <div className="space-y-4 relative before:absolute before:inset-0 before:ml-5 before:-translate-x-px md:before:mx-auto md:before:translate-x-0 before:h-full before:w-0.5 before:bg-gradient-to-b before:from-transparent before:via-slate-800 before:to-transparent">
               {/* Simplified Schedule List */}
               <div className="relative flex items-center justify-between md:justify-normal md:odd:flex-row-reverse group is-active">
                  <div className="flex items-center justify-center w-10 h-10 rounded-full border border-white/10 bg-[#0a0f1e] text-slate-300 shadow shrink-0 md:order-1 md:group-odd:-translate-x-1/2 md:group-even:translate-x-1/2 shadow-[#00d4ff]/20 text-[#00d4ff]">
                    <div className="w-3 h-3 bg-[#00d4ff] rounded-full animate-pulse" />
                  </div>
                  <div className="w-[calc(100%-4rem)] md:w-[calc(50%-2.5rem)] p-4 rounded-xl border border-[#00d4ff]/30 bg-[#00d4ff]/5 shadow-[0_0_15px_rgba(0,212,255,0.05)]">
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-sm font-bold text-[#00d4ff]">08:00 - 08:55</span>
                      <span className="text-xs px-2 py-1 rounded bg-[#00d4ff]/10 text-[#00d4ff]">L</span>
                    </div>
                    <p className="font-semibold text-slate-200 text-sm">Data Structures</p>
                    <p className="text-xs text-slate-500">Room: LH-201</p>
                  </div>
               </div>
               {/* Past Item */}
               <div className="relative flex items-center justify-between md:justify-normal md:odd:flex-row-reverse group">
                  <div className="flex items-center justify-center w-10 h-10 rounded-full border border-white/10 bg-[#0a0f1e] text-slate-300 shadow shrink-0 md:order-1 md:group-odd:-translate-x-1/2 md:group-even:translate-x-1/2">
                    <CheckCircle className="w-4 h-4 text-[#10b981]" />
                  </div>
                  <div className="w-[calc(100%-4rem)] md:w-[calc(50%-2.5rem)] p-4 rounded-xl border border-white/5 bg-white/5 opacity-70">
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-sm font-bold text-slate-400">09:00 - 09:55</span>
                      <span className="text-xs px-2 py-1 rounded bg-white/5 text-slate-400">T</span>
                    </div>
                    <p className="font-semibold text-slate-400 text-sm">Operating Systems</p>
                    <p className="text-xs text-slate-500">Room: LH-105</p>
                  </div>
               </div>
            </div>
          </div>
        </div>

        {/* ROW 4: Feed & Alerts */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-8 bg-white/5 border border-white/10 backdrop-blur-xl rounded-2xl p-6">
            <h3 className="text-lg font-bold font-sora mb-6 flex items-center">
              Live Recognition Feed 
              <span className="relative flex h-3 w-3 ml-3">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#10b981] opacity-75"></span>
                <span className="relative inline-flex rounded-full h-3 w-3 bg-[#10b981]"></span>
              </span>
            </h3>
            <div className="space-y-3">
              <AnimatePresence>
                {!eventsLoading && feed?.map((item: ActivityEvent) => (
                  <motion.div 
                    key={item.id}
                    initial={{ opacity: 0, y: -10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, scale: 0.9 }}
                    className="flex items-center justify-between p-3 rounded-xl bg-white/5 border border-white/5 hover:border-white/10 transition-colors"
                  >
                    <div className="flex items-center space-x-4">
                      <div className="w-10 h-10 rounded-full bg-gradient-to-br from-[#00d4ff] to-[#7c3aed] flex items-center justify-center text-white font-bold text-sm">
                        {(item.student_name || 'NA').split(' ').map((n: string) => n[0]).join('')}
                      </div>
                      <div>
                        <p className="font-semibold text-slate-200 text-sm">{item.student_name || 'Unknown Student'}</p>
                        <p className="text-xs text-slate-500">{item.student_id || '-'} · {item.room_name || '-'}</p>
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="text-xs text-slate-400">{item.timestamp ? format(new Date(item.timestamp), 'hh:mm:ss a') : '-'}</p>
                      <span className="inline-block mt-1 px-2 py-0.5 rounded text-[10px] font-medium bg-[#10b981]/10 text-[#10b981] border border-[#10b981]/20">
                        {((Number(item.confidence ?? 0)) * 100).toFixed(1)}% Match
                      </span>
                    </div>
                  </motion.div>
                ))}
              </AnimatePresence>
            </div>
          </div>
          <div className="lg:col-span-4 bg-white/5 border border-white/10 backdrop-blur-xl rounded-2xl p-6">
            <h3 className="text-lg font-bold font-sora mb-6 flex items-center">
               <AlertTriangle className="w-5 h-5 mr-2 text-[#f59e0b]" /> System Alerts
            </h3>
            <div className="space-y-4">
              {stats?.total_devices !== stats?.online_devices ? (
                <>
                  <div className="flex items-start space-x-3 p-3 rounded-xl bg-[#ef4444]/10 border border-[#ef4444]/20">
                    <span className="relative flex h-3 w-3 mt-1 shrink-0">
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#ef4444] opacity-75"></span>
                      <span className="relative inline-flex rounded-full h-3 w-3 bg-[#ef4444]"></span>
                    </span>
                    <div>
                      <p className="text-sm font-semibold text-[#ef4444]">Device Offline</p>
                      <p className="text-xs text-slate-400 mt-1">Camera-LH3 (LH-301) last seen 15 min ago</p>
                    </div>
                  </div>
                </>
              ) : (
                <div className="flex flex-col items-center justify-center py-8 text-center">
                  <div className="w-12 h-12 rounded-full bg-[#10b981]/10 flex items-center justify-center mb-3">
                    <CheckCircle className="w-6 h-6 text-[#10b981]" />
                  </div>
                  <p className="text-[#10b981] font-medium">All Systems Operational</p>
                  <p className="text-xs text-slate-500 mt-1">No alerts at this time</p>
                </div>
              )}
            </div>
          </div>
        </div>

      </div>
      
      {/* Footer Banner */}
      <div className="fixed bottom-0 left-0 right-0 bg-[#0a0f1e]/80 backdrop-blur-md border-t border-white/10 p-2 text-center text-xs text-slate-500">
        Last updated: {format(time, 'hh:mm:ss a')} · Auto-refreshing every 15s
      </div>
    </div>
  );
}
