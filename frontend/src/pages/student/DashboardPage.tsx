import { useState, useEffect } from 'react';
import GlassCard from '@/components/ui/GlassCard';
import HeatmapCalendar from '@/components/charts/HeatmapCalendar';
import SubjectBars from '@/components/charts/SubjectBars';
import ScheduleItem from '@/components/features/ScheduleItem';
import { useTodaySchedule } from '@/hooks/useSchedule';
import {
  TrendingUp,
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Bell,
  Clock,
  Sparkles,
  CloudSun,
} from 'lucide-react';

interface DashboardPageProps {
  studentName?: string;
  overallAttendance?: number;
  onNavigateNotifications?: () => void;
}

export default function DashboardPage({
  studentName = 'Balaji R',
  overallAttendance = 84.5,
  onNavigateNotifications,
}: DashboardPageProps) {
  const { data: schedule = [] } = useTodaySchedule();
  const isRisk = overallAttendance < 75;

  const [animatedPct, setAnimatedPct] = useState(0);
  const [animatedPresent, setAnimatedPresent] = useState(0);

  useEffect(() => {
    const duration = 1200; // ms
    const steps = 30;
    const stepTime = duration / steps;
    let currentStep = 0;

    const timer = setInterval(() => {
      currentStep++;
      const progress = currentStep / steps;
      setAnimatedPct(Math.round(overallAttendance * progress * 10) / 10);
      setAnimatedPresent(Math.round(4 * progress));

      if (currentStep >= steps) {
        clearInterval(timer);
      }
    }, stepTime);

    return () => clearInterval(timer);
  }, [overallAttendance]);

  const currentDateStr = new Date().toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });

  return (
    <div className="space-y-6">
      {/* Greeting Banner */}
      <div className="relative overflow-hidden rounded-3xl p-6 sm:p-8 bg-gradient-to-r from-indigo-600/20 via-slate-900 to-cyan-500/20 dark:from-[#6C63FF]/25 dark:via-[#0A0E1A] dark:to-[#00D4FF]/25 border border-slate-200 dark:border-white/10 shadow-lg dark:shadow-2xl">
        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="px-3 py-1 rounded-full text-xs font-mono font-semibold bg-[#6366f1]/20 text-[#0ea5e9] border border-[#0ea5e9]/30 flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-[#0ea5e9]" />
                Semester 4 • CSE-AI/ML
              </span>
              <span className="px-3 py-1 rounded-full text-xs font-mono font-medium bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1.5">
                <CloudSun className="w-3.5 h-3.5 text-amber-500" />
                VFSTR Campus • 28°C Clear
              </span>
            </div>

            <h1 className="text-2xl sm:text-4xl font-extrabold font-sora text-slate-900 dark:text-white tracking-tight">
              Good morning, {studentName} 👋
            </h1>
            <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-300 mt-1 font-mono">
              {currentDateStr} • All AI Edge Sensors Active
            </p>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onNavigateNotifications}
              className="relative p-3 rounded-2xl bg-white dark:bg-white/10 border border-slate-200 dark:border-white/15 text-slate-900 dark:text-white hover:bg-slate-100 dark:hover:bg-white/20 transition-all cursor-pointer shadow-sm group"
            >
              <Bell className="w-5 h-5 text-[#0ea5e9] group-hover:scale-110 transition-transform" />
              <span className="absolute -top-1 -right-1 w-5 h-5 rounded-full bg-rose-500 text-white font-mono text-[10px] font-bold flex items-center justify-center animate-pulse border-2 border-white dark:border-[#0A0E1A]">
                3
              </span>
            </button>
          </div>
        </div>
      </div>

      {/* Stat Cards Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard isRisk={isRisk} glow={isRisk ? 'red' : 'violet'} animate className="p-6">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-mono font-semibold uppercase text-slate-500 dark:text-slate-400">
              Total Attendance
            </span>
            <div
              className={`p-2 rounded-xl ${
                isRisk ? 'bg-rose-500/20 text-rose-500' : 'bg-indigo-500/20 text-indigo-500 dark:text-[#6C63FF]'
              }`}
            >
              {isRisk ? <AlertTriangle className="w-5 h-5" /> : <TrendingUp className="w-5 h-5" />}
            </div>
          </div>

          <div className="flex items-baseline gap-2">
            <span className="text-3xl sm:text-4xl font-extrabold font-mono text-slate-900 dark:text-white tracking-tight">
              {animatedPct}%
            </span>
            <span
              className={`text-xs font-mono font-semibold flex items-center ${
                isRisk ? 'text-rose-500' : 'text-emerald-600 dark:text-[#00E896]'
              }`}
            >
              {isRisk ? '▼ -2.1% (At Risk)' : '▲ +1.4% this month'}
            </span>
          </div>

          <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-2 font-mono">
            {isRisk
              ? '⚠️ Warning: Attendance below 75% threshold'
              : '✓ Eligible for end-semester examinations'}
          </p>
        </GlassCard>

        <GlassCard glow="cyan" animate className="p-6">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-mono font-semibold uppercase text-slate-500 dark:text-slate-400">
              Present Today
            </span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-600 dark:text-[#00D4FF]">
              <CheckCircle2 className="w-5 h-5" />
            </div>
          </div>

          <div className="flex items-baseline gap-2">
            <span className="text-3xl sm:text-4xl font-extrabold font-mono text-slate-900 dark:text-white tracking-tight">
              {animatedPresent}/4
            </span>
            <span className="text-xs font-mono font-semibold text-emerald-600 dark:text-[#00E896]">100% Attended</span>
          </div>

          <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-2 font-mono">
            Face Recognition verified via SCRFD AdaFace
          </p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-6">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-mono font-semibold uppercase text-slate-500 dark:text-slate-400">
              Classes Today
            </span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]">
              <Clock className="w-5 h-5" />
            </div>
          </div>

          <div className="flex items-baseline gap-2">
            <span className="text-3xl sm:text-4xl font-extrabold font-mono text-slate-900 dark:text-white tracking-tight">
              4
            </span>
            <span className="text-xs font-mono font-medium text-slate-600 dark:text-slate-300">Scheduled</span>
          </div>

          <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-2 font-mono">
            Next: Computer Vision @ 10:15 AM
          </p>
        </GlassCard>

        <GlassCard glow="none" animate className="p-6">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-mono font-semibold uppercase text-slate-500 dark:text-slate-400">
              Upcoming Alerts
            </span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-500">
              <Bell className="w-5 h-5" />
            </div>
          </div>

          <div className="flex items-baseline gap-2">
            <span className="text-3xl sm:text-4xl font-extrabold font-mono text-slate-900 dark:text-white tracking-tight">
              1
            </span>
            <span className="text-xs font-mono font-semibold text-amber-500">Low Attendance</span>
          </div>

          <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-2 font-mono">
            NLP & LLMs at 61% (Requires 4 sessions)
          </p>
        </GlassCard>
      </div>

      {/* Main Grid: Heatmap + Schedule Timeline */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-8 space-y-6">
          <HeatmapCalendar />
          <SubjectBars />
        </div>

        <div className="lg:col-span-4 space-y-6">
          <GlassCard className="p-6">
            <div className="flex items-center justify-between mb-6 pb-4 border-b border-slate-200 dark:border-white/10">
              <div className="flex items-center gap-2">
                <Calendar className="w-5 h-5 text-cyan-600 dark:text-[#00D4FF]" />
                <h3 className="text-lg font-sora font-semibold text-slate-900 dark:text-white">Today's Schedule</h3>
              </div>
              <span className="text-xs font-mono text-emerald-700 dark:text-[#00E896] bg-emerald-500/10 px-2 py-0.5 rounded border border-emerald-500/30">
                4 Sessions
              </span>
            </div>

            <div className="space-y-6">
              {schedule.map((item, idx) => (
                <ScheduleItem key={item.id} item={item} index={idx} isLast={idx === schedule.length - 1} />
              ))}
            </div>
          </GlassCard>
        </div>
      </div>
    </div>
  );
}
