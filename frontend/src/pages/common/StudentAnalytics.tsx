import { useMemo, useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  BookOpen,
  GraduationCap,
  Search,
  Users,
  LayoutGrid,
} from 'lucide-react';

import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import FilterBar from '@/components/ui/FilterBar';
import Badge from '@/components/ui/Badge';
import StudentDetailModal from '@/components/analytics/StudentDetailModal';
import { useStudentAcademicAnalytics } from '@/hooks/useStudentAcademicAnalytics';
import { toSafeNumber } from '@/utils/number';
import type { StudentAcademicRecord } from '@/types/studentAcademic';

const COLORS = ['#0891b2', '#16a34a', '#f59e0b', '#ef4444', '#a855f7', '#0ea5e9'];

type StudentRiskLevel = 'safe' | 'watch' | 'critical';

interface TooltipEntry {
  color: string;
  name: string;
  value: number | string;
}

interface ChartTooltipProps {
  active?: boolean;
  payload?: TooltipEntry[];
  label?: string;
}

const ChartTooltip = ({ active, payload, label }: ChartTooltipProps) => {
  if (!active || !payload || payload.length === 0) {
    return null;
  }

  return (
    <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-slate-900 p-3 shadow-xl text-xs font-mono text-slate-900 dark:text-white">
      {label ? <p className="mb-2 font-bold font-sora">{label}</p> : null}
      {payload.map((entry, index) => (
        <div key={`${entry.name}-${index}`} className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: entry.color }} />
          <span className="text-slate-500 dark:text-slate-400">{entry.name}:</span>
          <span className="font-bold">{entry.value}</span>
        </div>
      ))}
    </div>
  );
};

const getRiskLevel = (student: StudentAcademicRecord): StudentRiskLevel => {
  const attendance = toSafeNumber(student.overallAttendance);
  const marks = toSafeNumber(student.averageMarks);

  if (attendance < 65 || marks < 50) {
    return 'critical';
  }
  if (attendance < 75 || marks < 70) {
    return 'watch';
  }
  return 'safe';
};

const riskBadgeVariant = (risk: StudentRiskLevel): 'eligible' | 'conditional' | 'barred' => {
  if (risk === 'critical') {
    return 'barred';
  }
  if (risk === 'watch') {
    return 'conditional';
  }
  return 'eligible';
};

const formatPercent = (value: number | null | undefined): string => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return '-';
  }
  return `${Number(value).toFixed(1)}%`;
};

export default function StudentAnalytics() {
  const [department, setDepartment] = useState<string>('');
  const [year, setYear] = useState<string>('');
  const [section, setSection] = useState<string>('');
  const [query, setQuery] = useState<string>('');
  const [selectedRoll, setSelectedRoll] = useState<string>('');
  const [isModalOpen, setIsModalOpen] = useState(false);

  const datasetQuery = useStudentAcademicAnalytics();
  const students = useMemo(() => datasetQuery.data?.students ?? [], [datasetQuery.data?.students]);

  const filteredStudents = useMemo(() => {
    const needle = query.trim().toLowerCase();

    return students.filter((student) => {
      if (department && student.department !== department) {
        return false;
      }
      if (year && String(student.year ?? '') !== year) {
        return false;
      }
      if (section && student.section !== section) {
        return false;
      }
      if (!needle) {
        return true;
      }

      return (
        student.rollNumber.toLowerCase().includes(needle) ||
        student.studentName.toLowerCase().includes(needle) ||
        student.section.toLowerCase().includes(needle) ||
        student.department.toLowerCase().includes(needle)
      );
    });
  }, [students, department, year, section, query]);

  const selectedStudent = useMemo(() => {
    if (selectedRoll) {
      return students.find((student) => student.rollNumber === selectedRoll) || null;
    }
    return null;
  }, [students, selectedRoll]);

  // Auto-open modal if exact roll number match
  useEffect(() => {
    const needle = query.trim().toUpperCase();
    if (needle.length > 5) {
      const match = students.find((s) => s.rollNumber.toUpperCase() === needle);
      if (match) {
        setSelectedRoll(match.rollNumber);
        setIsModalOpen(true);
      }
    }
  }, [query, students]);

  const summary = useMemo(() => {
    if (!filteredStudents.length) {
      return {
        total: 0,
        avgAttendance: 0,
        avgMarks: 0,
        atRiskCount: 0,
      };
    }

    const attendanceValues = filteredStudents
      .map((student) => toSafeNumber(student.overallAttendance))
      .filter((value): value is number => value > 0);
    const marksValues = filteredStudents
      .map((student) => toSafeNumber(student.averageMarks))
      .filter((value): value is number => value > 0);

    return {
      total: filteredStudents.length,
      avgAttendance: attendanceValues.length
        ? toSafeNumber(attendanceValues.reduce((sum, value) => sum + value, 0) / attendanceValues.length)
        : 0,
      avgMarks: marksValues.length
        ? toSafeNumber(marksValues.reduce((sum, value) => sum + value, 0) / marksValues.length)
        : 0,
      atRiskCount: filteredStudents.filter((student) => getRiskLevel(student) !== 'safe').length,
    };
  }, [filteredStudents]);

  const sectionDistribution = useMemo(() => {
    const sectionMap = new Map<string, number>();
    for (const student of filteredStudents) {
      sectionMap.set(student.section, (sectionMap.get(student.section) ?? 0) + 1);
    }

    return Array.from(sectionMap.entries())
      .map(([name, value]) => ({ name: `Section ${name}`, value }))
      .sort((left, right) => left.name.localeCompare(right.name));
  }, [filteredStudents]);

  const riskDistribution = useMemo(() => {
    const counts = { safe: 0, watch: 0, critical: 0 };
    for (const student of filteredStudents) {
      counts[getRiskLevel(student)] += 1;
    }

    return [
      { name: 'Safe', value: counts.safe },
      { name: 'Watchlist', value: counts.watch },
      { name: 'Critical', value: counts.critical },
    ];
  }, [filteredStudents]);

  const sectionOptions = datasetQuery.data?.meta.sections ?? [];
  const departmentOptions = datasetQuery.data?.meta.departments ?? [];
  const yearOptions = datasetQuery.data?.meta.years ?? [];

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Student Performance Analytics & Risk Prediction Engine"
        subtitle="Individual student academic standing, attendance metrics, and multi-tier risk classification"
      />

      {/* ── 1. Hero Student Analytics Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <GraduationCap className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-cyan-100 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                  R22 Risk Model Active
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  Safe • Watchlist • Critical Cohorts
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Student Risk Classification Desk
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Inspect individualized student attendance curves, evaluate grade distributions, and trigger early remediation alerts.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      <FilterBar
        onReset={() => {
          setDepartment('');
          setYear('');
          setSection('');
          setQuery('');
          setSelectedRoll('');
        }}
      >
        <div className="flex flex-wrap items-center gap-3 w-full md:w-auto">
          <select
            className="rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 px-3 py-2 text-slate-900 dark:text-white outline-none cursor-pointer focus:border-cyan-400 transition-colors"
            value={department}
            onChange={(event) => setDepartment(event.target.value)}
          >
            <option value="" className="bg-white dark:bg-slate-900">All Departments</option>
            {departmentOptions.map((item) => (
              <option key={item} value={item} className="bg-white dark:bg-slate-900">
                {item}
              </option>
            ))}
          </select>

          <select
            className="rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 px-3 py-2 text-slate-900 dark:text-white outline-none cursor-pointer focus:border-cyan-400 transition-colors"
            value={year}
            onChange={(event) => setYear(event.target.value)}
          >
            <option value="" className="bg-white dark:bg-slate-900">All Academic Years</option>
            {yearOptions.map((item) => (
              <option key={item} value={String(item)} className="bg-white dark:bg-slate-900">
                Year {item}
              </option>
            ))}
          </select>

          <select
            className="rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 px-3 py-2 text-slate-900 dark:text-white outline-none cursor-pointer focus:border-cyan-400 transition-colors"
            value={section}
            onChange={(event) => setSection(event.target.value)}
          >
            <option value="" className="bg-white dark:bg-slate-900">All Sections</option>
            {sectionOptions.map((item) => (
              <option key={item} value={item} className="bg-white dark:bg-slate-900">
                Section {item}
              </option>
            ))}
          </select>

          <div className="relative flex-1 min-w-[260px]">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              className="w-full rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 py-2 pl-9 pr-3 text-slate-900 dark:text-white outline-none focus:border-cyan-400 transition-colors"
              placeholder="Search by roll no, name, section..."
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </div>
        </div>
      </FilterBar>

      {datasetQuery.isLoading ? (
        <GlassCard className="p-12 text-center text-slate-500">
          <div className="flex flex-col items-center justify-center gap-3">
            <motion.div
              animate={{ rotate: 360 }}
              transition={{ duration: 1, repeat: Infinity, ease: 'linear' }}
              className="h-8 w-8 border-4 border-[#0ea5e9]/30 border-t-[#0ea5e9] rounded-full"
            />
            <p className="font-semibold font-sora text-slate-700 dark:text-slate-300">Crunching student analytics data...</p>
          </div>
        </GlassCard>
      ) : null}

      {datasetQuery.error ? (
        <GlassCard className="p-12 text-center text-rose-500">
          <AlertTriangle className="h-10 w-10 mx-auto mb-3 opacity-70" />
          <h3 className="text-base font-bold font-sora">Dataset Processing Error</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
            Failed to build analytics dataset from backend. Please retry or check server logs.
          </p>
        </GlassCard>
      ) : null}

      {!datasetQuery.isLoading && !datasetQuery.error ? (
        <>
          <motion.section 
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4"
          >
            <MetricCard title="Total Enrolled Students" value={summary.total} icon={<Users className="h-5 w-5" />} glow="cyan" />
            <MetricCard title="Avg Attendance Rate" value={summary.avgAttendance} unit="%" icon={<GraduationCap className="h-5 w-5" />} glow="green" />
            <MetricCard title="Avg Academic Score" value={summary.avgMarks} unit="%" icon={<BookOpen className="h-5 w-5" />} glow="violet" />
            <MetricCard title="Students At Risk" value={summary.atRiskCount} icon={<AlertTriangle className="h-5 w-5" />} glow="red" />
          </motion.section>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <GlassCard className="p-6">
              <div className="flex items-center justify-between mb-4">
                <h3 className="font-sora text-base font-bold text-slate-900 dark:text-white uppercase tracking-wider">Section Distribution</h3>
                <LayoutGrid className="h-4 w-4 text-[#0ea5e9]" />
              </div>
              <div className="h-[280px] flex items-center justify-center">
                {!sectionDistribution.length ? (
                  <div className="text-center text-slate-500">
                    <p className="text-xs">No student data matching filters</p>
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={sectionDistribution} dataKey="value" nameKey="name" outerRadius={95} innerRadius={55} paddingAngle={4}>
                        {sectionDistribution.map((item, index) => (
                          <Cell key={item.name} fill={COLORS[index % COLORS.length]} />
                        ))}
                      </Pie>
                      <Legend verticalAlign="bottom" align="center" iconType="circle" wrapperStyle={{ fontSize: '11px' }} formatter={(v) => <span className="text-slate-600 dark:text-slate-300 font-semibold">{v}</span>} />
                      <RechartsTooltip content={<ChartTooltip />} />
                    </PieChart>
                  </ResponsiveContainer>
                )}
              </div>
            </GlassCard>

            <GlassCard className="p-6">
              <div className="flex items-center justify-between mb-4">
                <h3 className="font-sora text-base font-bold text-slate-900 dark:text-white uppercase tracking-wider">Risk Profile Breakdown</h3>
                <AlertTriangle className="h-4 w-4 text-amber-500" />
              </div>
              <div className="h-[280px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={riskDistribution} margin={{ top: 12, right: 12, left: 0, bottom: 24 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148, 163, 184, 0.2)" />
                    <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} axisLine={false} tickLine={false} allowDecimals={false} />
                    <RechartsTooltip content={<ChartTooltip />} />
                    <Bar dataKey="value" radius={[6, 6, 0, 0]} barSize={40}>
                      {riskDistribution.map((item, index) => (
                        <Cell key={item.name} fill={COLORS[index % COLORS.length]} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </GlassCard>
          </div>

          <GlassCard className="p-6 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-white/10">
              <h3 className="font-sora text-base font-bold text-slate-900 dark:text-white uppercase tracking-wider">Filtered Student Roster</h3>
              <span className="text-xs text-slate-500">{filteredStudents.length} students listed</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs font-mono text-left">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-500 uppercase">
                    <th className="px-4 py-3">Roll No</th>
                    <th className="px-4 py-3">Student Name</th>
                    <th className="px-4 py-3 text-center">Dept</th>
                    <th className="px-4 py-3 text-center">Year</th>
                    <th className="px-4 py-3 text-center">Sec</th>
                    <th className="px-4 py-3 text-right">Attendance</th>
                    <th className="px-4 py-3 text-right">Avg Marks</th>
                    <th className="px-4 py-3 text-center">Risk Level</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                  <AnimatePresence mode="popLayout">
                    {filteredStudents.map((student) => {
                      const risk = getRiskLevel(student);
                      const isSelected = selectedRoll === student.rollNumber;

                      return (
                        <motion.tr
                          layout
                          initial={{ opacity: 0 }}
                          animate={{ opacity: 1 }}
                          exit={{ opacity: 0 }}
                          key={student.rollNumber}
                          className={`group cursor-pointer transition-colors hover:bg-slate-100/50 dark:hover:bg-white/5 ${
                            isSelected ? 'bg-indigo-500/10' : ''
                          }`}
                          onClick={() => {
                            setSelectedRoll(student.rollNumber);
                            setIsModalOpen(true);
                          }}
                        >
                          <td className="px-4 py-3 font-bold text-[#0ea5e9] group-hover:underline">{student.rollNumber}</td>
                          <td className="px-4 py-3 font-bold font-sora text-slate-900 dark:text-white">{student.studentName}</td>
                          <td className="px-4 py-3 text-center text-slate-500">{student.department}</td>
                          <td className="px-4 py-3 text-center text-slate-600 dark:text-slate-300 font-bold">{student.year ?? '-'}</td>
                          <td className="px-4 py-3 text-center text-slate-500">{student.section}</td>
                          <td className="px-4 py-3 text-right font-bold text-[#0ea5e9]">{formatPercent(student.overallAttendance)}</td>
                          <td className="px-4 py-3 text-right font-bold text-emerald-600 dark:text-[#00E896]">{formatPercent(student.averageMarks)}</td>
                          <td className="px-4 py-3 text-center">
                            <Badge variant={riskBadgeVariant(risk)} label={risk.toUpperCase()} />
                          </td>
                        </motion.tr>
                      );
                    })}
                  </AnimatePresence>
                </tbody>
              </table>
              {filteredStudents.length === 0 && (
                <div className="py-16 text-center text-slate-500">
                  <Search className="h-10 w-10 mx-auto mb-3 opacity-30" />
                  <p className="text-xs">No students found matching current criteria.</p>
                </div>
              )}
            </div>
          </GlassCard>
        </>
      ) : null}

      <StudentDetailModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        student={selectedStudent}
      />
    </div>
  );
}
