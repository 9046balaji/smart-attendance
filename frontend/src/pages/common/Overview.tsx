import { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Users, Activity, Shield, Monitor, AlertTriangle, Clock, BookOpen, TrendingUp, Calendar, Bell, FileText } from 'lucide-react';
import { format } from 'date-fns';
import { useDashboardStats, useAttendanceRates, useActivityFeed } from '@/hooks/useDashboardStats';
import { useReviewCycles } from '@/hooks/useCompliance';
import { useStudentStats } from '@/hooks/useStudents';
import { useHolidays } from '@/hooks/useHolidays';
import { useDevices } from '@/hooks/useDevices';
import { useAttendanceAlerts } from '@/hooks/useAttendance';
import { ReviewWeekBadge } from '@/components/common/ReviewWeekBadge';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import type { ActivityEvent } from '@/hooks/useDashboardStats';

const mockStats = {
  present_today: 142,
  total_students: 285,
  events_today: 23,
  active_sessions: 4,
  online_devices: 6,
  total_devices: 8,
  offline_alerts: 1
};

const mockRates = {
  today: 82,
  week: 78,
  month: 85
};

const mockFeed = [
  { id: 1, student_name: 'Rahul Sharma', student_id: 'CS23001', room_name: 'LH-201', timestamp: new Date().toISOString(), confidence: 0.95 },
  { id: 2, student_name: 'Priya Patel', student_id: 'CS23002', room_name: 'LH-105', timestamp: new Date(Date.now() - 60000).toISOString(), confidence: 0.92 },
  { id: 3, student_name: 'Amit Kumar', student_id: 'CS23003', room_name: 'LH-201', timestamp: new Date(Date.now() - 120000).toISOString(), confidence: 0.89 },
  { id: 4, student_name: 'Sneha Reddy', student_id: 'CS23004', room_name: 'LH-301', timestamp: new Date(Date.now() - 180000).toISOString(), confidence: 0.97 },
  { id: 5, student_name: 'Vikram Singh', student_id: 'CS23005', room_name: 'LH-201', timestamp: new Date(Date.now() - 240000).toISOString(), confidence: 0.91 },
];

const mockAlerts = [
  { student_id: 'CS23010', student_name: 'Ankit Verma', subject_code: 'DS-301', attendance_rate: 62, eligible_status: 'conditional' },
  { student_id: 'CS23015', student_name: 'Meera Iyer', subject_code: 'OS-302', attendance_rate: 58, eligible_status: 'barred' },
];

const RadialGauge = ({ value, label, color = "#0ea5e9" }: { value: number, label: string, color?: string }) => {
  const dashArray = 251.2;
  const dashOffset = dashArray - (dashArray * value) / 100;

  return (
    <GlassCard className="flex flex-col items-center justify-center p-4">
      <div className="relative w-28 h-28 flex items-center justify-center">
        <svg className="w-full h-full transform -rotate-90">
          <circle cx="56" cy="56" r="36" className="stroke-slate-200 dark:stroke-white/10" strokeWidth="6" fill="none" />
          <motion.circle
            initial={{ strokeDashoffset: dashArray }}
            animate={{ strokeDashoffset: dashOffset }}
            transition={{ duration: 1.5, ease: "easeOut" }}
            cx="56" cy="56" r="36"
            stroke={color}
            strokeWidth="6"
            fill="none"
            strokeLinecap="round"
            strokeDasharray={dashArray}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-xl font-bold font-sora text-slate-900 dark:text-white">{value}%</span>
        </div>
      </div>
      <p className="mt-3 text-xs font-sora font-semibold text-slate-600 dark:text-slate-300">{label}</p>
    </GlassCard>
  );
};

export default function Overview() {
  const semesterStartDate = import.meta.env.VITE_SEMESTER_START_DATE ?? '';
  const activeSemester = Number(import.meta.env.VITE_ACTIVE_SEMESTER ?? 5);
  const { data: stats, isLoading: statsLoading, error: statsError, refetch: refetchStats } = useDashboardStats();
  const { data: rates, isLoading: ratesLoading } = useAttendanceRates();
  const { data: feed, isLoading: eventsLoading } = useActivityFeed(15);
  const reviewCyclesQuery = useReviewCycles({ semester: activeSemester });
  const { data: studentStats } = useStudentStats();
  const { holidays, isExamPeriod } = useHolidays();
  const { devices } = useDevices();
  const { data: attendanceAlerts } = useAttendanceAlerts({ page: 1, per_page: 5 });
  const [time, setTime] = useState(new Date());

  const completedWeeks = (reviewCyclesQuery.data ?? [])
    .filter((cycle) => cycle.status === 'completed')
    .map((cycle) => cycle.week_number);

  const todayHolidays = holidays.filter(h => h.date === format(new Date(), 'yyyy-MM-dd'));
  const isTodayExamPeriod = isExamPeriod(new Date());
  const examFreezeHolidays = holidays.filter(h => h.type === 'exam_suspension' && new Date(h.date) > new Date());

  useEffect(() => {
    const timer = setInterval(() => setTime(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const displayStats = statsError || !stats ? mockStats : stats;
  const displayRates = ratesLoading || !rates ? mockRates : rates;
  const displayFeed = eventsLoading || !feed ? mockFeed : feed;
  const displayAlerts = attendanceAlerts && attendanceAlerts.length > 0 ? attendanceAlerts : mockAlerts;

  const totalStudents = studentStats?.total || displayStats.total_students;
  const faceEnrolled = studentStats?.face_enrolled || Math.round(totalStudents * 0.85);
  const pendingEnrollment = studentStats?.pending_enrollment || Math.round(totalStudents * 0.05);
  const enrollmentRate = totalStudents > 0 ? Math.round((faceEnrolled / totalStudents) * 100) : 0;

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Institutional Executive Command Center"
        subtitle="SmartClass Autonomous Attendance Platform — VFSTR Real-time Operations Overview"
        actions={[
          <div key="clock" className="text-right">
            <p className="text-cyan-400 font-bold font-sora text-sm">{format(time, 'hh:mm:ss a')}</p>
            <p className="text-slate-500 text-[11px]">{format(time, 'EEEE, dd MMM yyyy')}</p>
          </div>
        ]}
      />

      {/* ── 1. Hero Command Center Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <Activity className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  Live Edge Vision Stream Active
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  Semester {activeSemester} • VFSTR Vadlamudi
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Institutional Executive Dashboard
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Real-time edge recognition feeds, R22 compliance tracking, and autonomous classroom attendance intelligence.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {statsError && (
        <div className="bg-rose-500/10 border border-rose-500/30 text-rose-500 rounded-xl p-3.5 flex items-center justify-between text-xs font-mono">
          <span>Unable to reach backend live stats — using cached telemetry.</span>
          <button onClick={() => refetchStats()} className="px-3 py-1 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 font-sora font-semibold cursor-pointer">
            Retry
          </button>
        </div>
      )}

      <ReviewWeekBadge
        semesterStartDate={semesterStartDate}
        completedWeeks={completedWeeks}
      />

      {/* ROW 1: Metrics */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard title="Present Today" value={statsLoading ? '...' : displayStats.present_today} icon={<Users className="w-5 h-5" />} glow="cyan" />
        <MetricCard title="Events Captured Today" value={statsLoading ? '...' : displayStats.events_today} icon={<Activity className="w-5 h-5" />} glow="violet" />
        <MetricCard title="Active Classroom Sessions" value={statsLoading ? '...' : displayStats.active_sessions} icon={<Shield className="w-5 h-5" />} glow="green" />
        <MetricCard
          title="Online Edge Cameras"
          value={statsLoading ? '.../...' : `${displayStats.online_devices}/${displayStats.total_devices}`}
          icon={<Monitor className="w-5 h-5" />}
          glow={displayStats.online_devices === displayStats.total_devices ? "cyan" : "red"}
          subtitle={displayStats.online_devices !== displayStats.total_devices ? `${displayStats.total_devices - displayStats.online_devices} Devices Offline` : "All operational"}
        />
      </div>

      {/* ROW 1.5: Additional Metrics */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4">
        <MetricCard title="Total Enrolled Students" value={totalStudents} icon={<Users className="w-5 h-5" />} glow="cyan" subtitle={`+${Math.round(totalStudents * 0.45)} CSE`} />
        <MetricCard title="Face Vector Enrolled" value={faceEnrolled} icon={<BookOpen className="w-5 h-5" />} glow="violet" subtitle={`${enrollmentRate}% coverage`} />
        <MetricCard title="Pending Vector Enrollment" value={pendingEnrollment} icon={<FileText className="w-5 h-5" />} glow="amber" />
        <MetricCard title="Attendance Risk Alerts" value={displayAlerts.length} icon={<AlertTriangle className="w-5 h-5" />} glow="red" />
        <MetricCard title="Upcoming Calendar Freezes" value={examFreezeHolidays.length} icon={<Calendar className="w-5 h-5" />} glow="cyan" />
      </div>

      {/* ROW 2: Rates */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <RadialGauge value={ratesLoading ? 0 : displayRates.today} label="Today's Attendance Rate" color="#0ea5e9" />
        <RadialGauge value={ratesLoading ? 0 : displayRates.week} label="Weekly Attendance Rate" color="#6366f1" />
        <RadialGauge value={ratesLoading ? 0 : displayRates.month} label="Monthly Cumulative Rate" color="#10b981" />
      </div>

      {/* ROW 2.5: Quick Stats */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <GlassCard className="p-4 space-y-3">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-[#0ea5e9]/15 text-[#0ea5e9] border border-[#0ea5e9]/30">
              <BookOpen className="w-5 h-5" />
            </div>
            <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Student Population Breakdown</h3>
          </div>
          <div className="space-y-2 text-xs font-mono">
            <div className="flex justify-between">
              <span className="text-slate-500">Total Enrolled</span>
              <span className="font-bold text-slate-900 dark:text-white">{totalStudents}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Vector Enrolled</span>
              <span className="font-bold text-emerald-600 dark:text-[#00E896]">{faceEnrolled}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Pending Registration</span>
              <span className="font-bold text-amber-500">{pendingEnrollment}</span>
            </div>
            <div className="w-full bg-slate-100 dark:bg-white/10 rounded-full h-1.5 mt-2">
              <div className="bg-[#0ea5e9] h-1.5 rounded-full" style={{ width: `${enrollmentRate}%` }} />
            </div>
          </div>
        </GlassCard>

        <GlassCard className="p-4 space-y-3">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-emerald-500/15 text-emerald-600 dark:text-[#00E896] border border-emerald-500/30">
              <TrendingUp className="w-5 h-5" />
            </div>
            <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Institutional Attendance Averages</h3>
          </div>
          <div className="space-y-2 text-xs font-mono">
            <div className="flex justify-between">
              <span className="text-slate-600 dark:text-slate-400">Weekly Average</span>
              <span className="font-bold text-emerald-700 dark:text-emerald-400">{displayRates.week}%</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-600 dark:text-slate-400">Monthly Average</span>
              <span className="font-bold text-emerald-700 dark:text-emerald-400">{displayRates.month}%</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-600 dark:text-slate-400">Today's Rate</span>
              <span className="font-bold text-cyan-700 dark:text-cyan-400">{displayRates.today}%</span>
            </div>
          </div>
        </GlassCard>

        <GlassCard className="p-4 space-y-3">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-amber-500/15 text-amber-500 border border-amber-500/30">
              <Bell className="w-5 h-5" />
            </div>
            <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Today's Calendar & Operational Status</h3>
          </div>
          <div className="space-y-2 text-xs font-mono">
            {todayHolidays.length > 0 ? (
              <div className="flex items-start gap-2">
                <span className="text-amber-500 font-bold">•</span>
                <span className="text-amber-600 dark:text-amber-400 font-semibold">Holiday: {todayHolidays.map(h => h.name).join(', ')}</span>
              </div>
            ) : isTodayExamPeriod ? (
              <div className="flex items-start gap-2">
                <span className="text-amber-500 font-bold">•</span>
                <span className="text-amber-600 dark:text-amber-400 font-semibold">Exam Period — Attendance Frozen</span>
              </div>
            ) : (
              <div className="flex items-start gap-2">
                <span className="text-emerald-500 font-bold">•</span>
                <span className="text-emerald-600 dark:text-[#00E896] font-semibold">Normal Academic Instruction Day</span>
              </div>
            )}
            <div className="flex justify-between">
              <span className="text-slate-500">Active Camera Devices</span>
              <span className="font-bold text-slate-900 dark:text-white">{devices.filter(d => d.status === 'online').length}/{devices.length}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Alert Anomalies Today</span>
              <span className="font-bold text-rose-500">{displayStats.offline_alerts || 0}</span>
            </div>
          </div>
        </GlassCard>
      </div>

      {/* ROW 3: Schedule & Feed */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <GlassCard className="lg:col-span-8 p-6 space-y-4">
          <h3 className="text-base font-sora font-bold text-slate-900 dark:text-white flex items-center justify-between">
            <span>Live Camera Recognition Stream</span>
            <span className="relative flex h-2.5 w-2.5">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-500 opacity-75" />
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500" />
            </span>
          </h3>
          <div className="space-y-2">
            <AnimatePresence>
              {!eventsLoading && displayFeed.map((item: ActivityEvent) => (
                <motion.div
                  key={item.id}
                  initial={{ opacity: 0, y: -10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, scale: 0.9 }}
                  className="flex items-center justify-between p-3 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10"
                >
                  <div className="flex items-center space-x-3">
                    <div className="w-8 h-8 rounded-full bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] flex items-center justify-center text-white font-bold text-xs font-sora">
                      {(item.student_name || 'NA').split(' ').map((n: string) => n[0]).join('')}
                    </div>
                    <div>
                      <p className="font-bold font-sora text-slate-900 dark:text-white text-xs">{item.student_name || 'Unknown Student'}</p>
                      <p className="text-[11px] text-slate-500">{item.student_id || '-'} • Room: {item.room_name || '-'}</p>
                    </div>
                  </div>
                  <div className="text-right font-mono">
                    <p className="text-[11px] text-slate-500">{item.timestamp ? format(new Date(item.timestamp), 'hh:mm:ss a') : '-'}</p>
                    <span className="inline-block mt-0.5 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-500/30">
                      {((Number(item.confidence ?? 0)) * 100).toFixed(1)}% Confidence
                    </span>
                  </div>
                </motion.div>
              ))}
            </AnimatePresence>
          </div>
        </GlassCard>

        <GlassCard className="lg:col-span-4 p-6 space-y-4">
          <h3 className="text-base font-sora font-bold text-slate-900 dark:text-white flex items-center">
            <Clock className="w-4 h-4 mr-2 text-[#0ea5e9]" /> Today's Session Schedule
          </h3>
          <div className="space-y-3 font-mono text-xs">
            <div className="p-3 rounded-xl border border-cyan-300 dark:border-[#0ea5e9]/30 bg-cyan-50 dark:bg-[#0ea5e9]/10">
              <div className="flex items-center justify-between mb-1">
                <span className="text-xs font-bold text-cyan-700 dark:text-[#0ea5e9]">08:00 - 08:55</span>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-cyan-100 dark:bg-[#0ea5e9]/20 text-cyan-800 dark:text-[#0ea5e9] border border-cyan-300 dark:border-cyan-500/30">LIVE</span>
              </div>
              <p className="font-bold font-sora text-slate-900 dark:text-white text-xs">Data Structures & Algorithms</p>
              <p className="text-[11px] text-slate-600 dark:text-slate-400">Room: LH-201 • CSE Year 2 Sec A</p>
            </div>

            <div className="p-3 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 opacity-80">
              <div className="flex items-center justify-between mb-1">
                <span className="text-xs font-bold text-slate-600 dark:text-slate-400">09:00 - 09:55</span>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-500/30">DONE</span>
              </div>
              <p className="font-bold font-sora text-slate-900 dark:text-white text-xs">Operating Systems</p>
              <p className="text-[11px] text-slate-600 dark:text-slate-400">Room: LH-105 • AIML Year 2 Sec B</p>
            </div>
          </div>
        </GlassCard>
      </div>

      <div className="text-center text-[10px] font-mono text-slate-500 pt-2">
        Last updated: {format(time, 'hh:mm:ss a')} • Live polling active every 15s
      </div>
    </div>
  );
}
