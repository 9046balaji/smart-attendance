import { AlertTriangle, CheckCircle2, ClipboardList, TrendingUp, Calendar, AlertCircle } from 'lucide-react';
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
    eligibilityData,
    overall,
    sessionStats,
    odSummary,
    attendanceBreakdown,
    isLoading,
    cardToneClass,
}: OverviewSectionProps) {
    const safeOverall = toSafeNumber(overall);

    const attendanceTrend = [
        { month: 'Aug', attendance: 78 },
        { month: 'Sep', attendance: 82 },
        { month: 'Oct', attendance: 85 },
        { month: 'Nov', attendance: safeOverall },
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
            {/* Animated Metrics */}
            <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4"
            >
                <MetricCard
                    title="Total Sessions"
                    value={toSafeNumber(sessionStats.totalSessions)}
                    icon={<ClipboardList className="w-full h-full" />}
                    glow="cyan"
                    loading={isLoading}
                    subtitle="All registered classes"
                />
                <MetricCard
                    title="Sessions Attended"
                    value={toSafeNumber(sessionStats.attendedSessions)}
                    icon={<CheckCircle2 className="w-full h-full" />}
                    glow="green"
                    loading={isLoading}
                    subtitle="Present / OD present"
                />
                <MetricCard
                    title="Sessions Missed"
                    value={toSafeNumber(sessionStats.missedSessions)}
                    icon={<AlertTriangle className="w-full h-full" />}
                    glow="red"
                    loading={isLoading}
                    subtitle="Requires attention"
                />
                <MetricCard
                    title="At-Risk Subjects"
                    value={toSafeNumber(sessionStats.atRiskSubjects)}
                    icon={<AlertTriangle className="w-full h-full" />}
                    glow="amber"
                    loading={isLoading}
                    subtitle="Below 75% threshold"
                />
            </motion.div>

            {/* Attendance Status & Breakdown */}
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
                <GlassCard className={`p-6 xl:col-span-1 flex flex-col items-center justify-center ${cardToneClass}`}>
                    <h3 className="font-sora font-semibold text-primary mb-4 text-center">Overall Eligibility</h3>
                    <RadialGauge value={safeOverall} label="Aggregate" size={180} />
                </GlassCard>

                <GlassCard className={`p-6 xl:col-span-1 ${cardToneClass}`}>
                    <h3 className="font-sora font-semibold text-primary mb-4">Class Breakdown</h3>
                    <AttendanceDonut
                        present={toSafeNumber(attendanceBreakdown.present)}
                        absent={toSafeNumber(attendanceBreakdown.absent)}
                        loading={isLoading}
                    />
                </GlassCard>

                {/* 7-day trend sparkline */}
                <GlassCard className={`p-4 xl:col-span-1 ${cardToneClass}`}>
                    <h3 className="font-sora font-semibold text-primary mb-2 text-sm">7-Day Trend</h3>
                    <div className="h-[80px] flex items-center justify-center">
                        {!hasTrendData ? (
                            <span className="text-xs text-slate-400 font-medium">No Trend Data</span>
                        ) : (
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
                        )}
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
                        <div className="h-[250px] flex items-center justify-center">
                            {!hasTrendData ? (
                                <span className="text-xs text-slate-400 font-medium">No Data</span>
                            ) : (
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
                                                        <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm dark:bg-slate-900 dark:border-slate-800">
                                                            <p className="text-xs font-semibold text-slate-900 dark:text-white mb-1">
                                                                {payload[0].payload.month}
                                                            </p>
                                                            <p className="text-sm font-bold text-cyan-600 dark:text-cyan-400">
                                                                {toSafeNumber(payload[0].value)}%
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
                            )}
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
                        <div className="h-[250px] flex items-center justify-center">
                            {!hasSubjectComparison ? (
                                <div className="text-center">
                                    <AlertCircle className="w-8 h-8 mx-auto mb-2 text-slate-400" />
                                    <span className="text-xs text-slate-400 font-medium">No Subject Comparison Available</span>
                                </div>
                            ) : (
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
                                                        <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm dark:bg-slate-900 dark:border-slate-800">
                                                            <p className="text-xs font-semibold text-slate-900 dark:text-white mb-1">
                                                                {payload[0].payload.subject}
                                                            </p>
                                                            <p className="text-sm font-bold text-violet-600 dark:text-violet-400">
                                                                {toSafeNumber(payload[0].value)}%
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
                            )}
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
                        <p className="text-xl font-sora font-semibold text-amber-300">{toSafeNumber(odSummary.pending)}</p>
                    </div>
                    <div className="rounded-xl border border-emerald-300/30 bg-emerald-500/10 p-3">
                        <p className="text-xs text-muted">Approved</p>
                        <p className="text-xl font-sora font-semibold text-emerald-300">{toSafeNumber(odSummary.approved)}</p>
                    </div>
                    <div className="rounded-xl border border-rose-300/30 bg-rose-500/10 p-3">
                        <p className="text-xs text-muted">Rejected</p>
                        <p className="text-xl font-sora font-semibold text-rose-300">{toSafeNumber(odSummary.rejected)}</p>
                    </div>
                </div>
            </GlassCard>
        </div>
    );
}
