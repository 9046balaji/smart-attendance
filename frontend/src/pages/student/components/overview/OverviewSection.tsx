import { useMemo } from 'react';
import { motion } from 'framer-motion';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import HeatmapCalendar from '@/components/charts/HeatmapCalendar';
import SubjectBars from '@/components/charts/SubjectBars';
import ScheduleItem from '@/components/features/ScheduleItem';
import { useTodaySchedule } from '@/hooks/useSchedule';
import {
  TrendingUp,
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Clock,
  Sparkles,
  CloudSun,
  ShieldCheck,
  Radio,
  FileText,
  UserCheck,
} from 'lucide-react';
import type { StudentProfile, StudentEligibility } from '@/api/adapters';
import type { PortalSection } from '../../types';

interface OverviewSectionProps {
  meData?: StudentProfile;
  eligibilityData?: StudentEligibility;
  overall: number;
  sessionStats: {
    totalSessions: number;
    attendedSessions: number;
    missedSessions: number;
    atRiskSubjects: number;
  };
  odSummary: {
    pending: number;
    approved: number;
    rejected: number;
  };
  attendanceBreakdown: {
    present: number;
    absent: number;
  };
  isLoading: boolean;
  cardToneClass?: string;
  onNavigateSection: (section: PortalSection) => void;
  onOpenBleCheckIn: () => void;
}

export function OverviewSection({
  meData,
  overall,
  sessionStats,
  odSummary,
  isLoading,
  onNavigateSection,
  onOpenBleCheckIn,
}: OverviewSectionProps) {
  const { data: schedule = [] } = useTodaySchedule();
  const isRisk = overall < 75;

  const currentDateStr = useMemo(() => {
    return new Date().toLocaleDateString('en-US', {
      weekday: 'long',
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    });
  }, []);

  const studentName = meData?.name || 'Balaji R';
  const rollNumber = meData?.roll_number || '22CS1A0541';

  return (
    <div className="space-y-6">
      {/* Ultra-Premium Hero Greeting Card */}
      <div className="relative overflow-hidden rounded-3xl p-6 sm:p-8 bg-gradient-to-r from-[#6C63FF]/25 via-[#0A0E1A] to-[#00D4FF]/25 border border-white/10 shadow-2xl">
        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="px-3 py-1 rounded-full text-xs font-mono font-semibold bg-[#6C63FF]/20 text-[#00D4FF] border border-[#00D4FF]/30 flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-[#00D4FF]" />
                Semester 4 • CSE (AI & ML)
              </span>
              <span className="px-3 py-1 rounded-full text-xs font-mono font-medium bg-white/5 text-slate-300 border border-white/10 flex items-center gap-1.5">
                <CloudSun className="w-3.5 h-3.5 text-amber-400" />
                VFSTR Campus • 28°C Clear
              </span>
              <span className="px-3 py-1 rounded-full text-xs font-mono font-medium bg-[#00E896]/15 text-[#00E896] border border-[#00E896]/30 flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5" />
                AdaFace Vector Active
              </span>
            </div>

            <h1 className="text-2xl sm:text-4xl font-extrabold font-sora text-white tracking-tight">
              Good morning, {studentName} 👋
            </h1>
            <p className="text-xs sm:text-sm text-slate-300 font-mono">
              Roll: <strong className="text-white">{rollNumber}</strong> • {currentDateStr} • All AI Edge Vision Cameras Active
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={onOpenBleCheckIn}
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl border border-[#00D4FF]/40 bg-[#00D4FF]/10 text-xs font-sora font-semibold text-[#00D4FF] hover:bg-[#00D4FF]/20 cursor-pointer transition-all shadow-lg shadow-[#00D4FF]/10"
            >
              <Radio className="w-4 h-4 animate-pulse text-[#00D4FF]" />
              <span>BLE Check-In</span>
            </button>

            <button
              type="button"
              onClick={() => onNavigateSection('od-requests')}
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl border border-white/15 bg-white/5 text-xs font-sora font-semibold text-white hover:bg-white/10 cursor-pointer transition-all"
            >
              <FileText className="w-4 h-4 text-[#6C63FF]" />
              <span>Submit OD Request</span>
            </button>
          </div>
        </div>
      </div>

      {/* Top Key Metrics Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard isRisk={isRisk} glow={isRisk ? 'red' : 'violet'} animate className="p-6">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-mono font-semibold uppercase text-slate-400">Overall Attendance</span>
            <div className={`p-2 rounded-xl ${isRisk ? 'bg-[#FF6B6B]/20 text-[#FF6B6B]' : 'bg-[#6C63FF]/20 text-[#6C63FF]'}`}>
              {isRisk ? <AlertTriangle className="w-5 h-5" /> : <TrendingUp className="w-5 h-5" />}
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-3xl sm:text-4xl font-extrabold font-mono text-white tracking-tight">{overall}%</span>
            <span className={`text-xs font-mono font-semibold ${isRisk ? 'text-[#FF6B6B]' : 'text-[#00E896]'}`}>
              {isRisk ? '▼ Below Threshold' : '▲ Safe (≥75%)'}
            </span>
          </div>
          <p className="text-[11px] text-slate-400 mt-2 font-mono">
            {sessionStats.attendedSessions} / {sessionStats.totalSessions} sessions attended
          </p>
        </GlassCard>

        <GlassCard glow="cyan" animate className="p-6">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-mono font-semibold uppercase text-slate-400">Present Sessions</span>
            <div className="p-2 rounded-xl bg-[#00D4FF]/20 text-[#00D4FF]">
              <CheckCircle2 className="w-5 h-5" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-3xl sm:text-4xl font-extrabold font-mono text-white tracking-tight">{sessionStats.attendedSessions}</span>
            <span className="text-xs font-mono font-semibold text-[#00E896]">Verified</span>
          </div>
          <p className="text-[11px] text-slate-400 mt-2 font-mono">Biometric face recognition verified</p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-6">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-mono font-semibold uppercase text-slate-400">Classes Today</span>
            <div className="p-2 rounded-xl bg-[#00E896]/20 text-[#00E896]">
              <Clock className="w-5 h-5" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-3xl sm:text-4xl font-extrabold font-mono text-white tracking-tight">{schedule.length || 4}</span>
            <span className="text-xs font-mono font-medium text-slate-300">Scheduled</span>
          </div>
          <p className="text-[11px] text-slate-400 mt-2 font-mono">Next: Computer Vision @ 10:15 AM</p>
        </GlassCard>

        <GlassCard glow="none" animate className="p-6">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-mono font-semibold uppercase text-slate-400 font-sora">Pending OD Requests</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400">
              <UserCheck className="w-5 h-5" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-3xl sm:text-4xl font-extrabold font-mono text-white tracking-tight">{odSummary.pending}</span>
            <span className="text-xs font-mono font-semibold text-amber-400">Under Review</span>
          </div>
          <p className="text-[11px] text-slate-400 mt-2 font-mono">{odSummary.approved} Approved requests this term</p>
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
            <div className="flex items-center justify-between mb-6 pb-4 border-b border-white/10">
              <div className="flex items-center gap-2">
                <Calendar className="w-5 h-5 text-[#00D4FF]" />
                <h3 className="text-lg font-sora font-semibold text-white">Today's Schedule</h3>
              </div>
              <span className="text-xs font-mono text-[#00E896] bg-[#00E896]/10 px-2 py-0.5 rounded border border-[#00E896]/30">
                {schedule.length || 4} Sessions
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
