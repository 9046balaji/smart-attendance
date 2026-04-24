import { motion } from 'framer-motion';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
  Radar,
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
} from 'recharts';
import {
  AlertTriangle,
  BookOpen,
  ChartBar,
  GraduationCap,
  Users,
  Target,
  FileText,
} from 'lucide-react';

import Modal from '@/components/ui/Modal';
import GlassCard from '@/components/ui/GlassCard';
import Badge from '@/components/ui/Badge';
import type { StudentAcademicRecord, StudentAcademicSubjectRow } from '@/types/studentAcademic';

interface StudentDetailModalProps {
  isOpen: boolean;
  onClose: () => void;
  student: StudentAcademicRecord | null;
}

const COLORS = ['#0891b2', '#16a34a', '#f59e0b', '#ef4444', '#a855f7', '#0ea5e9'];

const formatPercent = (value: number | null): string => {
  if (value === null || Number.isNaN(value)) {
    return '-';
  }
  return `${value.toFixed(1)}%`;
};

const formatMark = (value: number | null, maxMarks: number | null): string => {
  if (value === null || Number.isNaN(value)) {
    return '-';
  }
  if (!maxMarks) {
    return value.toFixed(1);
  }
  return `${value.toFixed(1)} / ${maxMarks.toFixed(0)}`;
};

const formatClasses = (attended: number | null, conducted: number | null): string => {
  if (attended === null || conducted === null) {
    return '-';
  }
  return `${attended.toFixed(1)} / ${conducted.toFixed(0)}`;
};

const displaySubject = (subject: string, subjectCode: string | null): string => {
  return subjectCode ? `${subjectCode} • ${subject}` : subject;
};

const getRiskLevel = (student: StudentAcademicRecord) => {
  const attendance = student.overallAttendance ?? 100;
  const marks = student.averageMarks ?? 100;

  if (attendance < 65 || marks < 50) return 'critical';
  if (attendance < 75 || marks < 70) return 'watch';
  return 'safe';
};

const riskBadgeVariant = (risk: string): 'eligible' | 'conditional' | 'barred' => {
  if (risk === 'critical') return 'barred';
  if (risk === 'watch') return 'conditional';
  return 'eligible';
};

const rowStatusVariant = (row: StudentAcademicSubjectRow): 'eligible' | 'conditional' | 'barred' => {
  const attendance = row.attendancePercentage ?? 100;
  const marks = row.marksPercentage ?? 100;

  if (attendance < 65 || marks < 50) return 'barred';
  if (attendance < 75 || marks < 70) return 'conditional';
  return 'eligible';
};

export default function StudentDetailModal({ isOpen, onClose, student }: StudentDetailModalProps) {
  if (!student) return null;

  const risk = getRiskLevel(student);

  const chartData = student.subjectRows
    .filter((row) => row.attendancePercentage !== null || row.marksPercentage !== null)
    .map((row) => ({
      subject: row.subjectCode ?? row.subject,
      attendance: row.attendancePercentage ?? 0,
      marks: row.marksPercentage ?? 0,
      fullMark: 100,
    }));

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Comprehensive Student Analytics"
      size="xl"
    >
      <div className="space-y-8">
        {/* Header Profile Section */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-slate-900 to-slate-800 p-8 text-white shadow-xl"
        >
          <div className="relative z-10 flex flex-col justify-between gap-6 md:flex-row md:items-end">
            <div>
              <div className="flex items-center gap-3">
                <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-white/10 backdrop-blur-md">
                  <GraduationCap className="h-6 w-6 text-cyan-400" />
                </div>
                <div>
                  <h3 className="text-2xl font-bold tracking-tight">{student.studentName}</h3>
                  <p className="font-mono text-sm text-slate-400">{student.rollNumber}</p>
                </div>
              </div>
              <div className="mt-4 flex flex-wrap gap-3">
                <span className="inline-flex items-center rounded-md bg-white/5 px-2.5 py-0.5 text-xs font-medium text-slate-300 ring-1 ring-inset ring-white/10">
                  {student.department}
                </span>
                <span className="inline-flex items-center rounded-md bg-white/5 px-2.5 py-0.5 text-xs font-medium text-slate-300 ring-1 ring-inset ring-white/10">
                  Year {student.year ?? '-'}
                </span>
                <span className="inline-flex items-center rounded-md bg-white/5 px-2.5 py-0.5 text-xs font-medium text-slate-300 ring-1 ring-inset ring-white/10">
                  Section {student.section}
                </span>
              </div>
            </div>

            <div className="flex flex-col items-end gap-2">
              <Badge variant={riskBadgeVariant(risk)} label={`${risk.toUpperCase()} STANDING`} />
              <p className="text-xs text-slate-400">Status determined by academic & attendance metrics</p>
            </div>
          </div>

          <div className="absolute -right-12 -top-12 h-64 w-64 rounded-full bg-cyan-500/10 blur-3xl" />
          <div className="absolute -left-12 -bottom-12 h-64 w-64 rounded-full bg-indigo-500/10 blur-3xl" />
        </motion.div>

        {/* Quick Metrics */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCardItem
            title="Overall Attendance"
            value={formatPercent(student.overallAttendance)}
            icon={<Target className="h-4 w-4 text-cyan-500" />}
            subtitle="Target: 75% min"
          />
          <MetricCardItem
            title="Average Marks"
            value={formatPercent(student.averageMarks)}
            icon={<FileText className="h-4 w-4 text-green-500" />}
            subtitle={`Raw Avg: ${student.averageRawMarks?.toFixed(1) ?? '-'}`}
          />
          <MetricCardItem
            title="Subjects Tracked"
            value={student.subjectRows.length}
            icon={<BookOpen className="h-4 w-4 text-indigo-500" />}
            subtitle="Registered courses"
          />
          <MetricCardItem
            title="Alert Complexity"
            value={risk === 'safe' ? 'Low' : risk === 'watch' ? 'Medium' : 'High'}
            icon={<AlertTriangle className="h-4 w-4 text-amber-500" />}
            subtitle="Risk intervention level"
          />
        </div>

        {/* Visual Analytics */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <GlassCard className="flex flex-col">
            <div className="mb-6 flex items-center justify-between">
              <h4 className="flex items-center gap-2 font-sora text-sm font-semibold text-slate-900">
                <ChartBar className="h-4 w-4 text-primary" />
                Performance Balance
              </h4>
              <p className="text-[10px] uppercase tracking-wider text-slate-500">Radar View</p>
            </div>
            <div className="h-[300px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart cx="50%" cy="50%" outerRadius="80%" data={chartData}>
                  <PolarGrid stroke="#e2e8f0" />
                  <PolarAngleAxis dataKey="subject" tick={{ fontSize: 9, fill: '#64748b' }} />
                  <PolarRadiusAxis angle={30} domain={[0, 100]} axisLine={false} tick={false} />
                  <Radar
                    name="Attendance"
                    dataKey="attendance"
                    stroke="#0891b2"
                    fill="#0891b2"
                    fillOpacity={0.6}
                  />
                  <Radar
                    name="Marks"
                    dataKey="marks"
                    stroke="#16a34a"
                    fill="#16a34a"
                    fillOpacity={0.6}
                  />
                  <Legend iconType="circle" wrapperStyle={{ fontSize: 12, paddingTop: 20 }} />
                  <RechartsTooltip content={<CustomTooltip />} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          </GlassCard>

          <GlassCard className="flex flex-col">
            <div className="mb-6 flex items-center justify-between">
              <h4 className="flex items-center gap-2 font-sora text-sm font-semibold text-slate-900">
                <ChartBar className="h-4 w-4 text-primary" />
                Metric Comparison
              </h4>
              <p className="text-[10px] uppercase tracking-wider text-slate-500">Bar View</p>
            </div>
            <div className="h-[300px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 40 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                  <XAxis
                    dataKey="subject"
                    angle={-30}
                    textAnchor="end"
                    interval={0}
                    height={60}
                    tick={{ fontSize: 9, fill: '#64748b' }}
                  />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                  <RechartsTooltip content={<CustomTooltip />} />
                  <Legend verticalAlign="top" align="right" iconType="circle" wrapperStyle={{ fontSize: 12, paddingBottom: 20 }} />
                  <Bar dataKey="attendance" name="Attendance" fill="#0891b2" radius={[4, 4, 0, 0]} barSize={20} />
                  <Bar dataKey="marks" name="Marks" fill="#16a34a" radius={[4, 4, 0, 0]} barSize={20} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </GlassCard>
        </div>

        {/* Detailed Table */}
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="bg-slate-50 px-6 py-4 border-b border-slate-200">
            <h4 className="font-sora text-sm font-semibold text-slate-900">Subject-wise Breakdown</h4>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-6 py-3">Subject</th>
                  <th className="px-6 py-3 text-right">Attendance</th>
                  <th className="px-6 py-3 text-right">Classes</th>
                  <th className="px-6 py-3 text-right">Marks %</th>
                  <th className="px-6 py-3 text-center">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {student.subjectRows.map((row, idx) => (
                  <tr key={`${row.subject}-${idx}`} className="hover:bg-slate-50/50 transition-colors">
                    <td className="px-6 py-4">
                      <p className="font-medium text-slate-900">{row.subject}</p>
                      <p className="text-[10px] text-slate-500">{row.subjectCode}</p>
                    </td>
                    <td className="px-6 py-4 text-right font-mono font-medium text-cyan-700">
                      {formatPercent(row.attendancePercentage)}
                    </td>
                    <td className="px-6 py-4 text-right text-slate-500">
                      {formatClasses(row.attendedClasses, row.conductedClasses)}
                    </td>
                    <td className="px-6 py-4 text-right font-mono font-medium text-green-700">
                      {formatPercent(row.marksPercentage)}
                    </td>
                    <td className="px-6 py-4 text-center">
                      <Badge variant={rowStatusVariant(row)} label={rowStatusVariant(row).toUpperCase()} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </Modal>
  );
}

function MetricCardItem({ title, value, icon, subtitle }: { title: string, value: string | number, icon: React.ReactNode, subtitle: string }) {
  return (
    <div className="flex flex-col rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition-all hover:shadow-md">
      <div className="flex items-center justify-between mb-2">
        <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">{title}</span>
        {icon}
      </div>
      <div className="flex items-baseline gap-1">
        <span className="text-2xl font-bold text-slate-900">{value}</span>
      </div>
      <p className="mt-1 text-[10px] text-slate-500">{subtitle}</p>
    </div>
  );
}

const CustomTooltip = ({ active, payload, label }: any) => {
  if (active && payload && payload.length) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white/95 p-3 shadow-lg backdrop-blur-md">
        <p className="mb-2 text-xs font-bold text-slate-900">{label}</p>
        {payload.map((entry: any, index: number) => (
          <div key={index} className="flex items-center gap-2 text-[11px]">
            <div className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: entry.color }} />
            <span className="text-slate-500">{entry.name}:</span>
            <span className="font-bold text-slate-900">{entry.value}%</span>
          </div>
        ))}
      </div>
    );
  }
  return null;
};
