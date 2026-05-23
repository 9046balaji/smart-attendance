import { AlertTriangle, CheckCircle2, ClipboardList, NotebookPen, TrendingUp, Calendar } from 'lucide-react';
import { motion } from 'framer-motion';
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
import Badge from '@/components/ui/Badge';
import { toSafeNumber } from '@/utils/number';
import { AttendanceDonut } from '@/components/charts/AttendanceDonut';
import { RadialGauge } from '@/components/charts/RadialGauge';
import type { StudentProfile, StudentEligibility } from '@/api/adapters';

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
}: OverviewSectionProps) {
    // Mock trend data - in real app, this would come from API
    const attendanceTrend = [
        { month: 'Aug', attendance: 78 },
        { month: 'Sep', attendance: 82 },
        { month: 'Oct', attendance: 85 },
        { month: 'Nov', attendance: toSafeNumber(overall) },
    ];

    const subjectComparison = eligibilityData?.subjects.slice(0, 5).map(s => ({
        subject: s.subject_name.substring(0, 15),
        percentage: Number.isFinite(s.percentage) ? s.percentage : 0,
    })) || [];

    return (
        <div className="space-y-6">
            {/* Animated Metrics */}
            <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4"
            >
                <MetricCard
                    title="Total Sessions"
                    value={sessionStats.totalSessions}
                    icon={<ClipboardList className="w-full h-full" />}
                    glow="cyan"
                    loading={isLoading}
                    subtitle="All registered classes"
                />
                <MetricCard
                    title="Sessions Attended"
                    value={sessionStats.attendedSessions}
                    icon={<CheckCircle2 className="w-full h-full" />}
                    glow="green"
                    loading={isLoading}
                    subtitle="Present / OD present"
                />
                <MetricCard
                    title="Sessions Missed"
                    value={sessionStats.missedSessions}
                    icon={<AlertTriangle className="w-full h-full" />}
                    glow="red"
                    loading={isLoading}
                    subtitle="Requires attention"
                />
                <MetricCard
                    title="At-Risk Subjects"
                    value={sessionStats.atRiskSubjects}
                    icon={<NotebookPen className="w-full h-full" />}
                    glow="violet"
                    loading={isLoading}
                    subtitle="Below 75% threshold"
                />
            </motion.div>

            {/* Student Info Cards */}
            <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.1 }}
                className="grid grid-cols-1 md:grid-cols-3 gap-4"
            >
                <GlassCard className={`p-4 ${cardToneClass}`}>
                    <p className="text-sm text-muted">Student</p>
                    <p className="text-lg font-sora font-semibold text-primary">{meData?.name ?? '-'}</p>
                    <p className="text-xs text-muted mt-1">{meData?.roll_number ?? ''}</p>
                </GlassCard>
                <GlassCard className={`p-4 ${cardToneClass}`}>
                    <p className="text-sm text-muted">Program</p>
                    <p className="text-lg font-sora font-semibold text-primary">
                        {meData?.department ?? '-'} {meData?.year ? `• Y${meData.year}` : ''}
                    </p>
                    <p className="text-xs text-muted mt-1">Section {meData?.section ?? '-'}</p>
                </GlassCard>
                <GlassCard className={`p-4 ${cardToneClass}`}>
                    <p className="text-sm text-muted">Overall Attendance</p>
                    <p className="text-lg font-sora font-semibold text-primary">{overall}%</p>
                    <p className="text-xs text-muted mt-1">Across all subjects</p>
                </GlassCard>
            </motion.div>

            {/* Charts Row */}
            <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
                <GlassCard className={`p-4 xl:col-span-1 ${cardToneClass}`}>
                    <div className="flex items-center justify-between mb-3">
                        <h3 className="font-sora font-semibold text-primary">Eligibility</h3>
                        <Badge variant={eligibilityData?.overall_status ?? 'pending'} />
                    </div>
                    <RadialGauge value={overall} label="Overall" />
                </GlassCard>

                <GlassCard className={`p-4 xl:col-span-1 ${cardToneClass}`}>
                    <h3 className="font-sora font-semibold text-primary mb-3">Attendance Breakdown</h3>
                    <AttendanceDonut
                        present={attendanceBreakdown.present}
                        absent={attendanceBreakdown.absent}
                        loading={isLoading}
                    />
                </GlassCard>

                {/* UI-08: 7-day trend sparkline */}
                <GlassCard className={`p-4 xl:col-span-1 ${cardToneClass}`}>
                    <h3 className="font-sora font-semibold text-primary mb-2 text-sm">7-Day Trend</h3>
                    <div className="h-[80px]">
                        <ResponsiveContainer width="100%" height="100%">
                            <LineChart data={attendanceTrend.slice(-7)}>
                                <Line
                                    type="monotone"
                                    dataKey="attendance"
                                    stroke="#06b6d4"
                                    strokeWidth={2}
                                    dot={false}
                                />
                            </LineChart>
                        </ResponsiveContainer>
                    </div>
                    <p className="text-[11px] text-muted mt-1 text-center">Last {attendanceTrend.length} data points</p>
                </GlassCard>
            </div>

            {/* Attendance Trend & Subject Comparison */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <GlassCard className={cardToneClass}>
                    <div className="p-6">
                        <h3 className="font-sora font-semibold text-primary mb-2 flex items-center gap-2">
                            <TrendingUp className="w-5 h-5" />
                            Attendance Trend
                        </h3>
                        <p className="text-xs text-muted mb-6">Your attendance progress over time</p>
                        <div className="h-[250px]">
                            <ResponsiveContainer width="100%" height="100%">
                                <LineChart data={attendanceTrend}>
                                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                                    <XAxis
                                        dataKey="month"
                                        tick={{ fontSize: 11, fill: '#64748b' }}
                                        axisLine={false}
                                        tickLine={false}
                                    />
                                    <YAxis
                                        domain={[0, 100]}
                                        tick={{ fontSize: 11, fill: '#64748b' }}
                                        axisLine={false}
                                        tickLine={false}
                                    />
                                    <RechartsTooltip
                                        content={({ active, payload }) => {
                                            if (active && payload && payload.length) {
                                                return (
                                                    <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
                                                        <p className="text-xs font-semibold text-black mb-1">
                                                            {payload[0].payload.month}
                                                        </p>
                                                        <p className="text-sm font-bold text-cyan-600">
                                                            {payload[0].value}%
                                                        </p>
                                                    </div>
                                                );
                                            }
                                            return null;
                                        }}
                                    />
                                    <Line
                                        type="monotone"
                                        dataKey="attendance"
                                        stroke="#06b6d4"
                                        strokeWidth={3}
                                        dot={{ fill: '#06b6d4', r: 5 }}
                                        activeDot={{ r: 7 }}
                                    />
                                </LineChart>
                            </ResponsiveContainer>
                        </div>
                    </div>
                </GlassCard>

                <GlassCard className={cardToneClass}>
                    <div className="p-6">
                        <h3 className="font-sora font-semibold text-primary mb-2 flex items-center gap-2">
                            <Calendar className="w-5 h-5" />
                            Top 5 Subjects
                        </h3>
                        <p className="text-xs text-muted mb-6">Subject-wise attendance comparison</p>
                        <div className="h-[250px]">
                            <ResponsiveContainer width="100%" height="100%">
                                <BarChart data={subjectComparison} layout="horizontal">
                                    <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#f1f5f9" />
                                    <XAxis
                                        type="number"
                                        domain={[0, 100]}
                                        tick={{ fontSize: 11, fill: '#64748b' }}
                                        axisLine={false}
                                        tickLine={false}
                                    />
                                    <YAxis
                                        type="category"
                                        dataKey="subject"
                                        tick={{ fontSize: 10, fill: '#64748b' }}
                                        axisLine={false}
                                        tickLine={false}
                                        width={100}
                                    />
                                    <RechartsTooltip
                                        content={({ active, payload }) => {
                                            if (active && payload && payload.length) {
                                                return (
                                                    <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
                                                        <p className="text-xs font-semibold text-black mb-1">
                                                            {payload[0].payload.subject}
                                                        </p>
                                                        <p className="text-sm font-bold text-violet-600">
                                                            {payload[0].value}%
                                                        </p>
                                                    </div>
                                                );
                                            }
                                            return null;
                                        }}
                                    />
                                    <Bar dataKey="percentage" fill="#8b5cf6" radius={[0, 4, 4, 0]} barSize={20} />
                                </BarChart>
                            </ResponsiveContainer>
                        </div>
                    </div>
                </GlassCard>
            </div>

            {/* OD Summary */}
            <GlassCard className={`p-4 ${cardToneClass}`}>
                <h3 className="font-sora font-semibold text-primary mb-3">OD Request Snapshot</h3>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <div className="rounded-xl border border-amber-300/30 bg-amber-500/10 p-3">
                        <p className="text-xs text-muted">Pending</p>
                        <p className="text-xl font-sora font-semibold text-amber-300">{odSummary.pending}</p>
                    </div>
                    <div className="rounded-xl border border-emerald-300/30 bg-emerald-500/10 p-3">
                        <p className="text-xs text-muted">Approved</p>
                        <p className="text-xl font-sora font-semibold text-emerald-300">{odSummary.approved}</p>
                    </div>
                    <div className="rounded-xl border border-rose-300/30 bg-rose-500/10 p-3">
                        <p className="text-xs text-muted">Rejected</p>
                        <p className="text-xl font-sora font-semibold text-rose-300">{odSummary.rejected}</p>
                    </div>
                </div>
            </GlassCard>
        </div>
    );
}
