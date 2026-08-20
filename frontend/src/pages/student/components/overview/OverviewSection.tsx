import { motion } from 'framer-motion';
import {
  ClipboardList,
  CheckCircle2,
  AlertTriangle,
  TrendingUp,
  Calendar,
  Radio,
  Bot,
  CreditCard,
  FileText,
} from 'lucide-react';
import {
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip as RechartsTooltip,
  ResponsiveContainer,
} from 'recharts';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import { toSafeNumber } from '@/utils/number';
import { AttendanceDonut } from '@/components/charts/AttendanceDonut';
import { RadialGauge } from '@/components/charts/RadialGauge';
import type { StudentProfile, StudentEligibility } from '@/api/adapters';
import type { PortalSection } from '../../types';

interface OverviewSectionProps {
  meData: StudentProfile | undefined;
  eligibilityData: StudentEligibility | undefined;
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
  cardToneClass: string;
  onNavigateSection: (section: PortalSection) => void;
  onOpenBleCheckIn: () => void;
}

export function OverviewSection({
  meData,
  eligibilityData,
  overall,
  sessionStats,
  odSummary,
  attendanceBreakdown,
  isLoading,
  cardToneClass,
  onNavigateSection,
  onOpenBleCheckIn,
}: OverviewSectionProps) {
  const safeOverall = toSafeNumber(overall);

  const attendanceTrend = [
    { month: 'Jun', attendance: 78 },
    { month: 'Jul', attendance: 82 },
    { month: 'Aug', attendance: 85 },
    { month: 'Current', attendance: safeOverall },
  ].map((item) => ({ ...item, attendance: toSafeNumber(item.attendance) }));

  const subjectComparison = (eligibilityData?.subjects || [])
    .slice(0, 5)
    .map((s) => ({
      subject: (s.subject_name || 'Subject').substring(0, 15),
      percentage: toSafeNumber(s.percentage),
    }))
    .filter((s) => Number.isFinite(s.percentage));

  const hasSubjectComparison = subjectComparison.length > 0;
  const hasTrendData = attendanceTrend.length > 0;

  return (
    <div className="space-y-6">
      {/* Student Welcome Banner with Quick Shortcuts */}
      <GlassCard className={`p-6 ${cardToneClass}`}>
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <h2 className="text-2xl font-sora font-bold text-slate-100">
                Welcome back, {meData?.name || 'Student'}!
              </h2>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-cyan-500/20 text-cyan-400 border border-cyan-500/30">
                Roll: {meData?.roll_number || '21CS001'}
              </span>
            </div>
            <p className="text-xs text-slate-300">
              {meData?.department || 'Computer Science'} • {meData?.section || 'Section A'} • 2025-2026 Academic Session
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={onOpenBleCheckIn}
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 font-sora font-bold text-xs shadow-lg shadow-cyan-950/40 hover:scale-[1.02] active:scale-[0.98] transition-all cursor-pointer"
            >
              <Radio className="w-4 h-4 animate-pulse text-slate-950" />
              Live BLE Check-In
            </button>

            <button
              type="button"
              onClick={() => onNavigateSection('ai-assistant')}
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-violet-600/30 border border-violet-500/40 text-violet-300 font-sora font-bold text-xs hover:bg-violet-600/40 transition-all cursor-pointer"
            >
              <Bot className="w-4 h-4 text-violet-400" />
              Ask AI Assistant
            </button>

            <button
              type="button"
              onClick={() => onNavigateSection('hall-ticket')}
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white/5 border border-white/10 text-slate-200 font-sora font-semibold text-xs hover:bg-white/10 transition-all cursor-pointer"
            >
              <FileText className="w-4 h-4 text-cyan-400" />
              Hall Ticket
            </button>
          </div>
        </div>
      </GlassCard>

      {/* Animated Key Metrics */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4"
      >
        <MetricCard
          title="Total Registered Sessions"
          value={toSafeNumber(sessionStats.totalSessions)}
          icon={<ClipboardList className="w-full h-full" />}
          glow="cyan"
          loading={isLoading}
          subtitle="All timetable periods"
        />
        <MetricCard
          title="Sessions Attended"
          value={toSafeNumber(sessionStats.attendedSessions)}
          icon={<CheckCircle2 className="w-full h-full" />}
          glow="green"
          loading={isLoading}
          subtitle="Present + Approved OD"
        />
        <MetricCard
          title="Sessions Missed"
          value={toSafeNumber(sessionStats.missedSessions)}
          icon={<AlertTriangle className="w-full h-full" />}
          glow="red"
          loading={isLoading}
          subtitle="Unexcused absences"
        />
        <MetricCard
          title="At-Risk Subjects"
          value={toSafeNumber(sessionStats.atRiskSubjects)}
          icon={<AlertTriangle className="w-full h-full" />}
          glow="amber"
          loading={isLoading}
          subtitle="Below 75% cutoff threshold"
        />
      </motion.div>

      {/* Attendance Gauge & Breakdown Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
        <GlassCard className={`p-6 xl:col-span-1 flex flex-col items-center justify-center ${cardToneClass}`}>
          <h3 className="font-sora font-semibold text-primary mb-4 text-center">Exam Eligibility Gauge</h3>
          <RadialGauge value={safeOverall} label="Aggregate Attendance" size={180} />
          <p className="text-xs text-muted mt-3 text-center">
            {safeOverall >= 75
              ? 'Eligible for all end-semester examinations'
              : 'Below 75% threshold — condonation required'}
          </p>
        </GlassCard>

        <GlassCard className={`p-6 xl:col-span-1 ${cardToneClass}`}>
          <h3 className="font-sora font-semibold text-primary mb-4">Class Presence Breakdown</h3>
          <AttendanceDonut
            present={toSafeNumber(attendanceBreakdown.present)}
            absent={toSafeNumber(attendanceBreakdown.absent)}
            loading={isLoading}
          />
        </GlassCard>

        <GlassCard className={`p-4 xl:col-span-1 flex flex-col justify-between ${cardToneClass}`}>
          <div>
            <h3 className="font-sora font-semibold text-primary mb-2 text-sm">Attendance Trend (Sparkline)</h3>
            <div className="h-[90px] flex items-center justify-center">
              {!hasTrendData ? (
                <span className="text-xs text-slate-400 font-medium">No Trend Data</span>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={attendanceTrend}>
                    <Line
                      type="monotone"
                      dataKey="attendance"
                      stroke="#06b6d4"
                      strokeWidth={3}
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>
          <div className="pt-2 border-t border-white/10 flex items-center justify-between text-xs text-muted">
            <span>Current Trajectory:</span>
            <span className="font-bold text-cyan-400 flex items-center gap-1">
              <TrendingUp className="w-3.5 h-3.5" />
              {safeOverall}%
            </span>
          </div>
        </GlassCard>
      </div>

      {/* Attendance Trend & Top Subjects Comparison */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <GlassCard className={cardToneClass}>
          <div className="p-6">
            <h3 className="font-sora font-semibold text-primary mb-2 flex items-center gap-2">
              <TrendingUp className="w-5 h-5 text-cyan-400" />
              Progressive Attendance Trend
            </h3>
            <p className="text-xs text-muted mb-6">Attendance percentage over preceding academic months</p>
            <div className="h-[250px] flex items-center justify-center">
              {!hasTrendData ? (
                <span className="text-xs text-slate-400 font-medium">No Data</span>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={attendanceTrend}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(255,255,255,0.05)" />
                    <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                    <RechartsTooltip
                      content={({ active, payload }) => {
                        if (active && payload && payload.length) {
                          return (
                            <div className="rounded-xl border border-white/10 bg-slate-900 p-3 shadow-xl text-xs">
                              <p className="font-semibold text-slate-200">{payload[0].payload.month}</p>
                              <p className="font-bold text-cyan-400 mt-0.5">{toSafeNumber(payload[0].value)}%</p>
                            </div>
                          );
                        }
                        return null;
                      }}
                    />
                    <Line type="monotone" dataKey="attendance" stroke="#06b6d4" strokeWidth={3} dot={{ fill: '#06b6d4', r: 5 }} />
                  </LineChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>
        </GlassCard>

        <GlassCard className={cardToneClass}>
          <div className="p-6">
            <h3 className="font-sora font-semibold text-primary mb-2 flex items-center gap-2">
              <Calendar className="w-5 h-5 text-violet-400" />
              Top 5 Subject Comparison
            </h3>
            <p className="text-xs text-muted mb-6">Subject-wise percentage breakdown</p>
            <div className="h-[250px] flex items-center justify-center">
              {!hasSubjectComparison ? (
                <div className="text-center text-slate-400 text-xs font-medium">No Subject Data Available</div>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={subjectComparison} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="rgba(255,255,255,0.05)" />
                    <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                    <YAxis type="category" dataKey="subject" tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={100} />
                    <RechartsTooltip
                      content={({ active, payload }) => {
                        if (active && payload && payload.length) {
                          return (
                            <div className="rounded-xl border border-white/10 bg-slate-900 p-3 shadow-xl text-xs">
                              <p className="font-semibold text-slate-200">{payload[0].payload.subject}</p>
                              <p className="font-bold text-violet-400 mt-0.5">{toSafeNumber(payload[0].value)}%</p>
                            </div>
                          );
                        }
                        return null;
                      }}
                    />
                    <Bar dataKey="percentage" fill="#8b5cf6" radius={[0, 4, 4, 0]} barSize={20} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>
        </GlassCard>
      </div>

      {/* OD Request Snapshot & Quick Navigation Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <GlassCard
          className={`p-4 hover:border-amber-500/40 transition-all cursor-pointer ${cardToneClass}`}
          onClick={() => onNavigateSection('od-requests')}
        >
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs text-muted font-medium">OD Requests</p>
              <p className="text-xl font-sora font-bold text-amber-400 mt-1">
                {toSafeNumber(odSummary.pending)} Pending
              </p>
            </div>
            <div className="w-10 h-10 rounded-xl bg-amber-500/20 text-amber-400 flex items-center justify-center font-bold">
              {toSafeNumber(odSummary.approved)}
            </div>
          </div>
        </GlassCard>

        <GlassCard
          className={`p-4 hover:border-cyan-500/40 transition-all cursor-pointer ${cardToneClass}`}
          onClick={() => onNavigateSection('fees')}
        >
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs text-muted font-medium">Fee Dues</p>
              <p className="text-xl font-sora font-bold text-cyan-400 mt-1">Check Ledger</p>
            </div>
            <div className="w-10 h-10 rounded-xl bg-cyan-500/20 text-cyan-400 flex items-center justify-center font-bold">
              <CreditCard className="w-5 h-5" />
            </div>
          </div>
        </GlassCard>

        <GlassCard
          className={`p-4 hover:border-violet-500/40 transition-all cursor-pointer ${cardToneClass}`}
          onClick={() => onNavigateSection('mentor')}
        >
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs text-muted font-medium">Faculty Mentor</p>
              <p className="text-xl font-sora font-bold text-violet-400 mt-1">Contact Office</p>
            </div>
            <div className="w-10 h-10 rounded-xl bg-violet-500/20 text-violet-400 flex items-center justify-center font-bold">
              <Bot className="w-5 h-5" />
            </div>
          </div>
        </GlassCard>
      </div>
    </div>
  );
}
