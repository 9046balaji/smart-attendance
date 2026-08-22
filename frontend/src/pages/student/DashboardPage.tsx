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
  Sparkles,
  CloudSun,
  ShieldCheck,
  Award,
  FileText,
  Bot,
  Zap,
} from 'lucide-react';

interface DashboardPageProps {
  studentName?: string;
  overallAttendance?: number;
  onNavigateNotifications?: () => void;
  onNavigateSection?: (section: string) => void;
}

export default function DashboardPage({
  studentName = 'Balaji R',
  overallAttendance = 84.5,
  onNavigateNotifications,
  onNavigateSection,
}: DashboardPageProps) {
  const { data: schedule = [] } = useTodaySchedule();
  const isRisk = overallAttendance < 75;
  const isWarning = overallAttendance >= 75 && overallAttendance < 80;

  const [animatedPct, setAnimatedPct] = useState(0);
  const [animatedPresent, setAnimatedPresent] = useState(0);

  useEffect(() => {
    const duration = 1000;
    const steps = 25;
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

  // Calculate buffer classes or classes needed to hit 75%
  const totalEstimatedConducted = 120;
  const attendedCount = Math.round((overallAttendance / 100) * totalEstimatedConducted);
  const bufferClasses = overallAttendance >= 75 
    ? Math.max(0, Math.floor((attendedCount - 0.75 * totalEstimatedConducted) / 0.75))
    : 0;
  const classesNeeded = overallAttendance < 75
    ? Math.ceil((0.75 * totalEstimatedConducted - attendedCount) / (1 - 0.75))
    : 0;

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      {/* ── 1. Hero Student Welcome Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                {studentName ? studentName.charAt(0).toUpperCase() : 'B'}
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-cyan-100 dark:bg-indigo-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-400/30 flex items-center gap-1">
                  <Sparkles className="w-3 h-3 text-cyan-500 dark:text-cyan-400" />
                  Semester 4 • CSE-AI/ML
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  <CloudSun className="w-3 h-3 text-amber-500" />
                  VFSTR Campus • 28°C Clear
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30 flex items-center gap-1">
                  <ShieldCheck className="w-3 h-3 text-emerald-600 dark:text-emerald-500" />
                  R22 Regulation Compliant
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Welcome back, {studentName} 👋
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono flex items-center gap-2">
                <span>{currentDateStr}</span>
                <span>•</span>
                <span className="text-emerald-600 dark:text-emerald-400 flex items-center gap-1 font-semibold">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                  All AI Edge Sensors Active
                </span>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={onNavigateNotifications}
              className="relative p-2 rounded-xl bg-white dark:bg-white/5 border border-slate-200 dark:border-white/15 text-slate-700 dark:text-white hover:bg-slate-100 dark:hover:bg-white/10 transition-all cursor-pointer shadow-xs group"
              title="View Circulars & Notifications"
            >
              <Bell className="w-5 h-5 text-amber-500 dark:text-amber-400 group-hover:scale-110 transition-transform" />
              <span className="absolute -top-1.5 -right-1.5 w-5 h-5 rounded-full bg-rose-500 text-white font-mono text-[10px] font-bold flex items-center justify-center border-2 border-white dark:border-[#0A0E1A] shadow-md animate-pulse">
                3
              </span>
            </button>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top 4 Metric KPI Cards with Radial Ring & Badges ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        {/* Metric 1: Overall Attendance */}
        <GlassCard
          isRisk={isRisk}
          glow={isRisk ? 'red' : isWarning ? 'amber' : 'green'}
          animate
          className="p-6 flex flex-col justify-between"
        >
          <div>
            <div className="flex items-center justify-between mb-3">
              <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
                Overall Attendance
              </span>
              <div
                className={`p-2 rounded-xl ${
                  isRisk
                    ? 'bg-rose-500/20 text-rose-500'
                    : isWarning
                    ? 'bg-amber-500/20 text-amber-500'
                    : 'bg-emerald-500/20 text-emerald-400'
                }`}
              >
                {isRisk ? <AlertTriangle className="w-5 h-5" /> : <TrendingUp className="w-5 h-5" />}
              </div>
            </div>

            <div className="flex items-baseline gap-2">
              <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white tracking-tight">
                {animatedPct}%
              </span>
              <span
                className={`text-xs font-mono font-bold flex items-center ${
                  isRisk
                    ? 'text-rose-500'
                    : isWarning
                    ? 'text-amber-500'
                    : 'text-emerald-600 dark:text-emerald-400'
                }`}
              >
                {isRisk ? '▼ Below 75%' : isWarning ? '▲ Marginal' : '✓ Safe (+9.5%)'}
              </span>
            </div>
          </div>

          <div className="mt-4 pt-3 border-t border-slate-200 dark:border-white/10">
            <p className="text-[11px] text-slate-600 dark:text-slate-400 font-mono">
              {isRisk
                ? `⚠️ Defaulter alert: Attend next ${classesNeeded} classes consecutively to clear shortage.`
                : `✓ Buffer available: You can safely miss ${bufferClasses} classes while staying ≥75%.`}
            </p>
          </div>
        </GlassCard>

        {/* Metric 2: Present Today */}
        <GlassCard glow="cyan" animate className="p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
                Today's Presence
              </span>
              <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400">
                <CheckCircle2 className="w-5 h-5" />
              </div>
            </div>

            <div className="flex items-baseline gap-2">
              <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white tracking-tight">
                {animatedPresent}/4
              </span>
              <span className="text-xs font-mono font-bold text-emerald-600 dark:text-emerald-400">
                100% Attended
              </span>
            </div>
          </div>

          <div className="mt-4 pt-3 border-t border-slate-200 dark:border-white/10">
            <p className="text-[11px] text-slate-600 dark:text-slate-400 font-mono flex items-center gap-1.5">
              <ShieldCheck className="w-3.5 h-3.5 text-cyan-400" />
              Verified via SCRFD AdaFace Edge Node
            </p>
          </div>
        </GlassCard>

        {/* Metric 3: Academic CGPA */}
        <GlassCard glow="violet" animate className="p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
                Academic Performance
              </span>
              <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400">
                <Award className="w-5 h-5" />
              </div>
            </div>

            <div className="flex items-baseline gap-2">
              <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white tracking-tight">
                8.85
              </span>
              <span className="text-xs font-mono font-bold text-indigo-400">
                CGPA (Top 10%)
              </span>
            </div>
          </div>

          <div className="mt-4 pt-3 border-t border-slate-200 dark:border-white/10">
            <p className="text-[11px] text-slate-600 dark:text-slate-400 font-mono">
              0 Active Backlogs • S4 Theory Avg 84.2%
            </p>
          </div>
        </GlassCard>

        {/* Metric 4: Hall Ticket Status */}
        <GlassCard glow="green" animate className="p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
                Exam Hall Ticket
              </span>
              <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400">
                <FileText className="w-5 h-5" />
              </div>
            </div>

            <div className="flex items-baseline gap-2">
              <span className="text-base sm:text-lg font-bold font-sora text-emerald-600 dark:text-emerald-400 tracking-tight">
                GENERATED
              </span>
            </div>
          </div>

          <div className="mt-4 pt-3 border-t border-slate-200 dark:border-white/10 flex items-center justify-between">
            <p className="text-[11px] text-slate-600 dark:text-slate-400 font-mono">
              Main Block Hall 204 • Seat L-12
            </p>
          </div>
        </GlassCard>
      </div>

      {/* ── 3. Quick Action Shortcut Pills ── */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <button
          type="button"
          onClick={() => onNavigateSection?.('hall-ticket')}
          className="p-3.5 rounded-2xl bg-white dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 hover:border-cyan-400/40 text-slate-800 dark:text-slate-200 flex items-center gap-3 transition-all cursor-pointer shadow-xs group"
        >
          <div className="w-8 h-8 rounded-xl bg-cyan-500/10 text-cyan-400 flex items-center justify-center group-hover:scale-110 transition-transform">
            <FileText className="w-4 h-4" />
          </div>
          <div className="text-left truncate">
            <div className="font-sora font-bold text-xs truncate text-slate-900 dark:text-white">Hall Ticket</div>
            <div className="text-[10px] text-slate-500 font-mono">Download PDF</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigateSection?.('od-requests')}
          className="p-3.5 rounded-2xl bg-white dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 hover:border-amber-400/40 text-slate-800 dark:text-slate-200 flex items-center gap-3 transition-all cursor-pointer shadow-xs group"
        >
          <div className="w-8 h-8 rounded-xl bg-amber-500/10 text-amber-400 flex items-center justify-center group-hover:scale-110 transition-transform">
            <Calendar className="w-4 h-4" />
          </div>
          <div className="text-left truncate">
            <div className="font-sora font-bold text-xs truncate text-slate-900 dark:text-white">Apply OD / Leave</div>
            <div className="text-[10px] text-slate-500 font-mono">Duty approval</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigateSection?.('ai-assistant')}
          className="p-3.5 rounded-2xl bg-white dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 hover:border-indigo-400/40 text-slate-800 dark:text-slate-200 flex items-center gap-3 transition-all cursor-pointer shadow-xs group"
        >
          <div className="w-8 h-8 rounded-xl bg-indigo-500/10 text-indigo-400 flex items-center justify-center group-hover:scale-110 transition-transform">
            <Bot className="w-4 h-4" />
          </div>
          <div className="text-left truncate">
            <div className="font-sora font-bold text-xs truncate text-slate-900 dark:text-white">AI Academic Bot</div>
            <div className="text-[10px] text-slate-500 font-mono">Attendance forecast</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigateSection?.('fees')}
          className="p-3.5 rounded-2xl bg-white dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 hover:border-emerald-400/40 text-slate-800 dark:text-slate-200 flex items-center gap-3 transition-all cursor-pointer shadow-xs group"
        >
          <div className="w-8 h-8 rounded-xl bg-emerald-500/10 text-emerald-400 flex items-center justify-center group-hover:scale-110 transition-transform">
            <Zap className="w-4 h-4" />
          </div>
          <div className="text-left truncate">
            <div className="font-sora font-bold text-xs truncate text-slate-900 dark:text-white">Fee Status</div>
            <div className="text-[10px] text-slate-500 font-mono">All Dues Cleared</div>
          </div>
        </button>
      </div>

      {/* ── 4. Main Grid: Analytics & Live Schedule ── */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-8 space-y-6">
          <HeatmapCalendar />
          <SubjectBars />
        </div>

        <div className="lg:col-span-4 space-y-6">
          <GlassCard className="p-6">
            <div className="flex items-center justify-between mb-6 pb-4 border-b border-slate-200 dark:border-white/10">
              <div className="flex items-center gap-2">
                <Calendar className="w-5 h-5 text-cyan-400" />
                <h3 className="text-base font-sora font-bold text-slate-900 dark:text-white">Today's Schedule</h3>
              </div>
              <span className="text-[10px] font-bold font-mono text-emerald-600 dark:text-emerald-400 bg-emerald-500/20 px-2.5 py-0.5 rounded-full border border-emerald-500/30">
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
