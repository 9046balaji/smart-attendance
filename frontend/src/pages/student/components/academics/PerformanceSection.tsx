import { motion } from 'framer-motion';
import {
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
  Area,
  AreaChart,
  CartesianGrid,
} from 'recharts';
import { BookOpen, Target, Award, TrendingUp } from 'lucide-react';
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

const COLORS = ['#0ea5e9', '#6366f1', '#10b981', '#f59e0b', '#ec4899'];

const DEFAULT_MOCK_ACADEMIC_DATA: StudentAcademicRecord = {
  rollNumber: '22CS1A0541',
  studentName: 'Balaji R',
  department: 'Computer Science & Engineering (AI & ML)',
  year: 3,
  section: 'A',
  overallAttendance: 84.5,
  averageMarks: 86.2,
  averageRawMarks: 86.2,
  attendanceBySubject: [],
  marksBySubject: [],
  sourceFlags: { hasAttendance: true, hasMarks: true },
  subjectRows: [
    { subject: 'Deep Learning (CS401)', subjectCode: 'CS401', attendancePercentage: 88.5, conductedClasses: 40, attendedClasses: 35, marks: 89.0, maxMarks: 100, marksPercentage: 89.0 },
    { subject: 'Computer Vision (CS402)', subjectCode: 'CS402', attendancePercentage: 92.0, conductedClasses: 38, attendedClasses: 35, marks: 94.5, maxMarks: 100, marksPercentage: 94.5 },
    { subject: 'Vector Databases (CS403)', subjectCode: 'CS403', attendancePercentage: 85.0, conductedClasses: 40, attendedClasses: 34, marks: 86.0, maxMarks: 100, marksPercentage: 86.0 },
    { subject: 'Microservices (CS404)', subjectCode: 'CS404', attendancePercentage: 78.0, conductedClasses: 36, attendedClasses: 28, marks: 79.5, maxMarks: 100, marksPercentage: 79.5 },
    { subject: 'NLP & LLMs (CS405)', subjectCode: 'CS405', attendancePercentage: 61.2, conductedClasses: 36, attendedClasses: 22, marks: 65.0, maxMarks: 100, marksPercentage: 65.0 },
  ],
};

const MONTHLY_PROGRESSION = [
  { month: 'Jan', attendance: 78, marks: 80 },
  { month: 'Feb', attendance: 82, marks: 83 },
  { month: 'Mar', attendance: 80, marks: 82 },
  { month: 'Apr', attendance: 86, marks: 88 },
  { month: 'May', attendance: 84.5, marks: 86.2 },
];

export function PerformanceSection({ academicData, isLoading, cardToneClass }: PerformanceSectionProps) {
  const data = academicData || DEFAULT_MOCK_ACADEMIC_DATA;

  const subjectChartData = (data.subjectRows || []).map((row) => ({
    subject: row.subject || 'Subject',
    attendance: toSafeNumber(row.attendancePercentage),
    marks: toSafeNumber(row.marksPercentage),
  }));

  const performanceDistribution = [
    { name: 'Overall Attendance', value: toSafeNumber(data.overallAttendance) },
    { name: 'Average Marks', value: toSafeNumber(data.averageMarks) },
  ];

  return (
    <div className="space-y-6 text-slate-900 dark:text-white">
      {/* Performance Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
          <MetricCard
            title="Overall Attendance"
            value={toSafeNumber(data.overallAttendance)}
            unit="%"
            icon={<Target className="w-full h-full text-[#0ea5e9]" />}
            glow="cyan"
            subtitle="Across all subjects"
            loading={isLoading}
          />
        </motion.div>
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
          <MetricCard
            title="Average Internal Marks"
            value={toSafeNumber(data.averageMarks)}
            unit="%"
            icon={<Award className="w-full h-full text-[#6366f1]" />}
            glow="violet"
            subtitle="Academic performance"
            loading={isLoading}
          />
        </motion.div>
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }}>
          <MetricCard
            title="Active Subjects"
            value={data.subjectRows ? data.subjectRows.length : 5}
            icon={<BookOpen className="w-full h-full text-emerald-500" />}
            glow="green"
            subtitle="Enrolled semester courses"
            loading={isLoading}
          />
        </motion.div>
      </div>

      {/* Monthly Progression Area Chart + Performance Overview Pie */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left 7 Cols: Monthly Trend Area Chart */}
        <div className="lg:col-span-7 space-y-4">
          <GlassCard className={`p-6 ${cardToneClass}`}>
            <div className="flex items-center justify-between mb-4 pb-3 border-b border-slate-200 dark:border-white/10">
              <div className="flex items-center gap-2">
                <TrendingUp className="w-5 h-5 text-[#0ea5e9]" />
                <h3 className="font-sora font-semibold text-slate-900 dark:text-white">Semester Academic Progression</h3>
              </div>
              <span className="text-xs font-mono text-slate-500 dark:text-slate-400">Monthly Attendance vs Marks</span>
            </div>

            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={MONTHLY_PROGRESSION}>
                  <defs>
                    <linearGradient id="attColor" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#0ea5e9" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#0ea5e9" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="marksColor" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#6366f1" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#475569" opacity={0.3} />
                  <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#64748b' }} />
                  <YAxis domain={[50, 100]} tick={{ fontSize: 11, fill: '#64748b' }} />
                  <RechartsTooltip />
                  <Area type="monotone" dataKey="attendance" name="Attendance %" stroke="#0ea5e9" fillOpacity={1} fill="url(#attColor)" strokeWidth={2} />
                  <Area type="monotone" dataKey="marks" name="Marks %" stroke="#6366f1" fillOpacity={1} fill="url(#marksColor)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </GlassCard>
        </div>

        {/* Right 5 Cols: Distribution Donut Chart */}
        <div className="lg:col-span-5 space-y-4">
          <GlassCard className={`p-6 ${cardToneClass}`}>
            <h3 className="font-sora font-semibold text-slate-900 dark:text-white mb-2">Performance Weightage</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 mb-4 font-mono">Attendance vs Internal Marks split</p>
            <div className="h-64 flex items-center justify-center">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={performanceDistribution}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={85}
                    innerRadius={50}
                    paddingAngle={5}
                  >
                    {performanceDistribution.map((_entry, index) => (
                      <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Pie>
                  <Legend verticalAlign="bottom" align="center" iconType="circle" />
                  <RechartsTooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </GlassCard>
        </div>
      </div>

      {/* Subject-wise Radar Chart */}
      <GlassCard className={`p-6 ${cardToneClass}`}>
        <h3 className="font-sora font-semibold text-slate-900 dark:text-white mb-2">Subject Performance Radar</h3>
        <p className="text-xs text-slate-500 dark:text-slate-400 mb-4 font-mono">Radar matrix across all 5 semester courses</p>
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <RadarChart cx="50%" cy="50%" outerRadius="80%" data={subjectChartData}>
              <PolarGrid stroke="#475569" strokeDasharray="3 3" opacity={0.4} />
              <PolarAngleAxis dataKey="subject" tick={{ fontSize: 10, fill: '#64748b' }} />
              <PolarRadiusAxis angle={30} domain={[0, 100]} tick={false} />
              <Radar name="Attendance %" dataKey="attendance" stroke="#0ea5e9" fill="#0ea5e9" fillOpacity={0.4} />
              <Radar name="Marks %" dataKey="marks" stroke="#6366f1" fill="#6366f1" fillOpacity={0.3} />
              <Legend iconType="circle" wrapperStyle={{ fontSize: 11 }} />
              <RechartsTooltip />
            </RadarChart>
          </ResponsiveContainer>
        </div>
      </GlassCard>

      {/* Subject Breakdown Table */}
      <GlassCard className={`overflow-hidden ${cardToneClass}`}>
        <div className="p-6 border-b border-slate-200 dark:border-slate-800">
          <h3 className="font-sora font-semibold text-slate-900 dark:text-white">Detailed Course Performance Ledger</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-100 dark:bg-slate-800/50 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="px-6 py-3 text-left font-semibold text-slate-700 dark:text-slate-300 uppercase text-[10px] font-mono">Subject</th>
                <th className="px-6 py-3 text-right font-semibold text-slate-700 dark:text-slate-300 uppercase text-[10px] font-mono">Attendance %</th>
                <th className="px-6 py-3 text-right font-semibold text-slate-700 dark:text-slate-300 uppercase text-[10px] font-mono">Classes Attended</th>
                <th className="px-6 py-3 text-right font-semibold text-slate-700 dark:text-slate-300 uppercase text-[10px] font-mono">Internal Marks %</th>
                <th className="px-6 py-3 text-center font-semibold text-slate-700 dark:text-slate-300 uppercase text-[10px] font-mono">Eligibility</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800 bg-white dark:bg-transparent text-slate-900 dark:text-slate-100 font-mono text-xs">
              {data.subjectRows.map((row, idx) => {
                const attPct = row.attendancePercentage ?? 0;
                const attStatus = attPct >= 75 ? 'eligible' : attPct >= 65 ? 'conditional' : 'barred';

                return (
                  <tr key={idx} className="hover:bg-slate-100/60 dark:hover:bg-slate-800/40 transition-colors">
                    <td className="px-6 py-4 font-bold font-sora text-slate-900 dark:text-white">{row.subject}</td>
                    <td className="px-6 py-4 text-right font-bold text-[#0ea5e9]">
                      {attPct.toFixed(1)}%
                    </td>
                    <td className="px-6 py-4 text-right text-slate-600 dark:text-slate-300">
                      {row.attendedClasses}/{row.conductedClasses}
                    </td>
                    <td className="px-6 py-4 text-right font-bold text-indigo-600 dark:text-indigo-400">
                      {row.marksPercentage?.toFixed(1)}%
                    </td>
                    <td className="px-6 py-4 text-center">
                      <Badge variant={attStatus} label={attStatus.toUpperCase()} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </GlassCard>
    </div>
  );
}
