import { motion } from 'framer-motion';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  RadarChart,
  Radar,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BookOpen, Target, Award, AlertCircle } from 'lucide-react';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import Badge from '@/components/ui/Badge';
import { toSafeNumber } from '@/utils/number';
import type { StudentAcademicRecord } from '@/types/studentAcademic';

interface PerformanceSectionProps {
  academicData: StudentAcademicRecord | null;
  isLoading: boolean;
  cardToneClass: string;
}

const COLORS = ['#06b6d4', '#8b5cf6'];

export function PerformanceSection({ academicData, isLoading, cardToneClass }: PerformanceSectionProps) {
  if (!academicData) {
    return (
      <GlassCard className={`p-8 ${cardToneClass}`}>
        <div className="text-center">
          <BookOpen className="w-12 h-12 mx-auto mb-4 text-slate-400" />
          <h3 className="text-lg font-semibold text-primary mb-2">Academic Data Not Available</h3>
          <p className="text-sm text-muted">
            Your academic performance data (marks and detailed attendance) is not yet available in the system.
            Please contact your administrator.
          </p>
        </div>
      </GlassCard>
    );
  }

  const subjectChartData = (academicData.subjectRows || []).map((row) => ({
    subject: row.subject || 'Subject',
    attendance: toSafeNumber(row.attendancePercentage),
    marks: toSafeNumber(row.marksPercentage),
  })).filter((r) => Number.isFinite(r.attendance) && Number.isFinite(r.marks));

  const performanceDistribution = [
    { name: 'Attendance', value: toSafeNumber(academicData.overallAttendance) },
    { name: 'Marks', value: toSafeNumber(academicData.averageMarks) },
  ].filter((item) => item.value > 0);

  const hasDataForPie = performanceDistribution.length > 0;
  const hasDataForRadar = subjectChartData.length > 0 && subjectChartData.some((s) => s.attendance > 0 || s.marks > 0);
  const hasDataForBar = subjectChartData.length > 0;

  return (
    <div className="space-y-6">
      {/* Performance Metrics */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
          <MetricCard
            title="Overall Attendance"
            value={toSafeNumber(academicData.overallAttendance)}
            unit="%"
            icon={<Target className="w-full h-full" />}
            glow="cyan"
            subtitle="Across all subjects"
            loading={isLoading}
          />
        </motion.div>
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
          <MetricCard
            title="Average Marks"
            value={toSafeNumber(academicData.averageMarks)}
            unit="%"
            icon={<Award className="w-full h-full" />}
            glow="violet"
            subtitle="Academic performance"
            loading={isLoading}
          />
        </motion.div>
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }}>
          <MetricCard
            title="Subjects Enrolled"
            value={academicData.subjectRows ? academicData.subjectRows.length : 0}
            icon={<BookOpen className="w-full h-full" />}
            glow="green"
            subtitle="Active courses"
            loading={isLoading}
          />
        </motion.div>
      </div>

      {/* Performance Overview Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <GlassCard className={cardToneClass}>
          <div className="p-6">
            <h3 className="font-sora font-semibold text-primary mb-2">Performance Overview</h3>
            <p className="text-xs text-muted mb-6">Your attendance vs marks comparison</p>
            <div className="h-[280px] flex items-center justify-center">
              {!hasDataForPie ? (
                <div className="text-center">
                  <div className="w-32 h-32 rounded-full border-4 border-dashed border-slate-300 dark:border-slate-700 flex items-center justify-center mx-auto mb-3">
                    <span className="text-xs text-slate-400 font-medium">No Data</span>
                  </div>
                </div>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={performanceDistribution}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      outerRadius={100}
                      innerRadius={60}
                      paddingAngle={performanceDistribution.length > 1 ? 5 : 0}
                    >
                      {performanceDistribution.map((_entry, index) => (
                        <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                      ))}
                    </Pie>
                    <Legend verticalAlign="bottom" align="center" iconType="circle" />
                    <RechartsTooltip
                      content={({ active, payload }) => {
                        if (active && payload && payload.length) {
                          return (
                            <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm dark:bg-slate-900 dark:border-slate-800">
                              <p className="text-xs font-semibold text-slate-900 dark:text-white mb-1">{payload[0].name}</p>
                              <p className="text-sm font-bold text-cyan-600 dark:text-cyan-400">{toSafeNumber(payload[0].value)}%</p>
                            </div>
                          );
                        }
                        return null;
                      }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>
        </GlassCard>

        <GlassCard className={cardToneClass}>
          <div className="p-6">
            <h3 className="font-sora font-semibold text-primary mb-2">Subject-wise Performance</h3>
            <p className="text-xs text-muted mb-6">Radar view of your performance across subjects</p>
            <div className="h-[280px] flex items-center justify-center">
              {!hasDataForRadar ? (
                <div className="text-center">
                  <div className="w-32 h-32 rounded-full border-4 border-dashed border-slate-300 dark:border-slate-700 flex items-center justify-center mx-auto mb-3">
                    <span className="text-xs text-slate-400 font-medium">No Data</span>
                  </div>
                </div>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <RadarChart cx="50%" cy="50%" outerRadius="80%" data={subjectChartData.slice(0, 6)}>
                    <PolarGrid stroke="#e2e8f0" />
                    <PolarAngleAxis dataKey="subject" tick={{ fontSize: 9, fill: '#64748b' }} />
                    <PolarRadiusAxis angle={30} domain={[0, 100]} tick={false} />
                    <Radar
                      name="Attendance"
                      dataKey="attendance"
                      stroke="#06b6d4"
                      fill="#06b6d4"
                      fillOpacity={0.6}
                    />
                    <Radar
                      name="Marks"
                      dataKey="marks"
                      stroke="#8b5cf6"
                      fill="#8b5cf6"
                      fillOpacity={0.4}
                    />
                    <Legend iconType="circle" wrapperStyle={{ fontSize: 11 }} />
                    <RechartsTooltip
                      content={({ active, payload }) => {
                        if (active && payload && payload.length) {
                          return (
                            <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm dark:bg-slate-900 dark:border-slate-800">
                              <p className="text-xs font-semibold text-slate-900 dark:text-white mb-2">{payload[0]?.payload?.subject}</p>
                              {payload.map((entry, index) => (
                                <div key={index} className="flex items-center gap-2 text-xs">
                                  <span className="h-2 w-2 rounded-full" style={{ backgroundColor: entry.color }} />
                                  <span className="text-slate-600 dark:text-slate-400">{entry.name}:</span>
                                  <span className="font-bold text-slate-900 dark:text-white">{toSafeNumber(entry.value)}%</span>
                                </div>
                              ))}
                            </div>
                          );
                        }
                        return null;
                      }}
                    />
                  </RadarChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>
        </GlassCard>
      </div>

      {/* Subject-wise Detailed Performance */}
      <GlassCard className={cardToneClass}>
        <div className="p-6">
          <h3 className="font-sora font-semibold text-primary mb-2">Detailed Subject Performance</h3>
          <p className="text-xs text-muted mb-6">Comprehensive breakdown of attendance and marks for each subject</p>
          <div className="h-[400px] flex items-center justify-center">
            {!hasDataForBar ? (
              <div className="text-center">
                <AlertCircle className="w-10 h-10 mx-auto mb-2 text-slate-400" />
                <span className="text-xs text-slate-400 font-medium">No Subject Comparison Available</span>
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={subjectChartData} margin={{ top: 20, right: 30, left: 20, bottom: 80 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                  <XAxis
                    dataKey="subject"
                    angle={-45}
                    textAnchor="end"
                    height={100}
                    tick={{ fontSize: 10, fill: '#64748b' }}
                  />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                  <RechartsTooltip
                    content={({ active, payload, label }) => {
                      if (active && payload && payload.length) {
                        return (
                          <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm dark:bg-slate-900 dark:border-slate-800">
                            <p className="text-xs font-semibold text-slate-900 dark:text-white mb-2">{label}</p>
                            {payload.map((entry, index) => (
                              <div key={index} className="flex items-center gap-2 text-xs">
                                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: entry.color }} />
                                <span className="text-slate-600 dark:text-slate-400">{entry.name}:</span>
                                <span className="font-bold text-slate-900 dark:text-white">{toSafeNumber(entry.value)}%</span>
                              </div>
                            ))}
                          </div>
                        );
                      }
                      return null;
                    }}
                  />
                  <Legend verticalAlign="top" align="right" iconType="circle" wrapperStyle={{ paddingBottom: 20 }} />
                  <Bar dataKey="attendance" name="Attendance" fill="#06b6d4" radius={[4, 4, 0, 0]} barSize={20} />
                  <Bar dataKey="marks" name="Marks" fill="#8b5cf6" radius={[4, 4, 0, 0]} barSize={20} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </GlassCard>

      {/* Subject Details Table */}
      <GlassCard className={`overflow-hidden ${cardToneClass}`}>
        <div className="p-6 border-b border-slate-200 dark:border-slate-800">
          <h3 className="font-sora font-semibold text-primary">Subject-wise Breakdown</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/50 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-6 py-3 text-left font-semibold text-slate-600 dark:text-slate-400 uppercase text-[10px]">Subject</th>
                <th className="px-6 py-3 text-right font-semibold text-slate-600 dark:text-slate-400 uppercase text-[10px]">Attendance %</th>
                <th className="px-6 py-3 text-right font-semibold text-slate-600 dark:text-slate-400 uppercase text-[10px]">Classes</th>
                <th className="px-6 py-3 text-right font-semibold text-slate-600 dark:text-slate-400 uppercase text-[10px]">Marks %</th>
                <th className="px-6 py-3 text-center font-semibold text-slate-600 dark:text-slate-400 uppercase text-[10px]">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800 bg-white dark:bg-transparent">
              {(!academicData.subjectRows || academicData.subjectRows.length === 0) ? (
                <tr>
                  <td colSpan={5} className="px-6 py-8 text-center text-slate-400 text-sm">
                    No subject breakdown records found.
                  </td>
                </tr>
              ) : (
                academicData.subjectRows.map((row, idx) => {
                  const hasAttData = row.attendancePercentage !== null && row.attendancePercentage !== undefined;
                  const attPct = hasAttData ? row.attendancePercentage! : 0;
                  const attStatus = !hasAttData ? 'conditional' : attPct >= 75 ? 'eligible' : attPct >= 65 ? 'conditional' : 'barred';
                  const statusLabel = !hasAttData ? 'PENDING' : attStatus.toUpperCase();

                  return (
                    <tr key={idx} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/30 transition-colors">
                      <td className="px-6 py-4 font-semibold text-slate-900 dark:text-slate-100">{row.subject}</td>
                      <td className="px-6 py-4 text-right font-mono font-bold text-cyan-600 dark:text-cyan-400">
                        {hasAttData ? `${row.attendancePercentage!.toFixed(1)}%` : '-'}
                      </td>
                      <td className="px-6 py-4 text-right text-slate-600 dark:text-slate-400">
                        {row.attendedClasses !== null && row.conductedClasses !== null
                          ? `${row.attendedClasses.toFixed(0)}/${row.conductedClasses.toFixed(0)}`
                          : '-'}
                      </td>
                      <td className="px-6 py-4 text-right font-mono font-bold text-violet-600 dark:text-violet-400">
                        {row.marksPercentage !== null && row.marksPercentage !== undefined
                          ? `${row.marksPercentage.toFixed(1)}%`
                          : '-'}
                      </td>
                      <td className="px-6 py-4 text-center">
                        <Badge variant={attStatus} label={statusLabel} />
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </GlassCard>
    </div>
  );
}
