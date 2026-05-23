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
    <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
      {label ? <p className="mb-2 text-xs font-semibold text-black">{label}</p> : null}
      {payload.map((entry, index) => (
        <div key={`${entry.name}-${index}`} className="flex items-center gap-2 text-xs text-slate-700">
          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: entry.color }} />
          <span>{entry.name}:</span>
          <span className="font-semibold text-black">{entry.value}</span>
        </div>
      ))}
    </div>
  );
};

const getRiskLevel = (student: StudentAcademicRecord): StudentRiskLevel => {
  const attendance = student.overallAttendance ?? 100;
  const marks = student.averageMarks ?? 100;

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

const formatPercent = (value: number | null): string => {
  if (value === null || Number.isNaN(value)) {
    return '-';
  }
  return `${value.toFixed(1)}%`;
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
      .map((student) => student.overallAttendance)
      .filter((value): value is number => value !== null);
    const marksValues = filteredStudents
      .map((student) => student.averageMarks)
      .filter((value): value is number => value !== null);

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
    <div className="min-h-screen bg-slate-50/50 text-black">
      <div className="container mx-auto space-y-6 px-4 py-6 md:px-6">
        <PageHeader
          title="Student Performance Analytics"
          subtitle="Comprehensive view of student academic standing and attendance trends"
        />

        <FilterBar
          onReset={() => {
            setDepartment('');
            setYear('');
            setSection('');
            setQuery('');
            setSelectedRoll('');
          }}
        >
          <div className="flex flex-wrap items-center gap-4 w-full md:w-auto">
            <select
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm shadow-sm focus:ring-2 focus:ring-cyan-500/20 outline-none transition-all"
              value={department}
              onChange={(event) => setDepartment(event.target.value)}
            >
              <option value="">All Departments</option>
              {departmentOptions.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>

            <select
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm shadow-sm focus:ring-2 focus:ring-cyan-500/20 outline-none transition-all"
              value={year}
              onChange={(event) => setYear(event.target.value)}
            >
              <option value="">All Years</option>
              {yearOptions.map((item) => (
                <option key={item} value={String(item)}>
                  Year {item}
                </option>
              ))}
            </select>

            <select
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm shadow-sm focus:ring-2 focus:ring-cyan-500/20 outline-none transition-all"
              value={section}
              onChange={(event) => setSection(event.target.value)}
            >
              <option value="">All Sections</option>
              {sectionOptions.map((item) => (
                <option key={item} value={item}>
                  Section {item}
                </option>
              ))}
            </select>

            <div className="relative flex-1 min-w-[300px]">
              <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
              <input
                className="w-full rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm shadow-sm focus:ring-2 focus:ring-cyan-500/20 outline-none transition-all"
                placeholder="Search by roll no, name, section..."
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </div>
          </div>
        </FilterBar>

        {datasetQuery.isLoading ? (
          <GlassCard>
            <div className="flex flex-col items-center justify-center py-20 gap-4">
              <motion.div
                animate={{ rotate: 360 }}
                transition={{ duration: 1, repeat: Infinity, ease: 'linear' }}
                className="h-8 w-8 border-4 border-cyan-500/30 border-t-cyan-500 rounded-full"
              />
              <p className="text-sm text-slate-600 font-medium">Crunching academic data...</p>
            </div>
          </GlassCard>
        ) : null}

        {datasetQuery.error ? (
          <GlassCard>
            <div className="flex flex-col items-center justify-center py-20 text-center">
              <AlertTriangle className="h-10 w-10 text-red-500 mb-4" />
              <h3 className="text-lg font-semibold text-slate-900">Dataset Error</h3>
              <p className="text-sm text-slate-600 max-w-md mt-2">
                We encountered an issue building the analytics dataset from the uploaded workbooks. Please verify the file formats.
              </p>
            </div>
          </GlassCard>
        ) : null}

        {!datasetQuery.isLoading && !datasetQuery.error ? (
          <>
            <motion.section 
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4"
            >
              <MetricCard title="Total Students" value={summary.total} icon={<Users className="h-5 w-5" />} glow="cyan" />
              <MetricCard title="Avg Attendance" value={summary.avgAttendance} unit="%" icon={<GraduationCap className="h-5 w-5" />} glow="green" />
              <MetricCard title="Avg Marks" value={summary.avgMarks} unit="%" icon={<BookOpen className="h-5 w-5" />} glow="violet" />
              <MetricCard title="Students At Risk" value={summary.atRiskCount} icon={<AlertTriangle className="h-5 w-5" />} glow="red" />
            </motion.section>

            <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
              <GlassCard>
                <div className="flex items-center justify-between mb-6">
                  <h3 className="font-sora text-sm font-semibold text-slate-900 uppercase tracking-wider">Section Distribution</h3>
                  <LayoutGrid className="h-4 w-4 text-slate-400" />
                </div>
                <div className="h-[280px] flex items-center justify-center">
                  {!sectionDistribution.length ? (
                    <div className="text-center">
                      <div className="w-32 h-32 rounded-full border-4 border-dashed border-slate-100 flex items-center justify-center mx-auto mb-3">
                        <span className="text-xs text-slate-400 font-medium text-center px-4">No students matching filters</span>
                      </div>
                    </div>
                  ) : (
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie data={sectionDistribution} dataKey="value" nameKey="name" outerRadius={100} innerRadius={60} paddingAngle={5}>
                          {sectionDistribution.map((item, index) => (
                            <Cell key={item.name} fill={COLORS[index % COLORS.length]} />
                          ))}
                        </Pie>
                        <Legend verticalAlign="bottom" align="center" iconType="circle" />
                        <RechartsTooltip content={<ChartTooltip />} />
                      </PieChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </GlassCard>

              <GlassCard>
                <div className="flex items-center justify-between mb-6">
                  <h3 className="font-sora text-sm font-semibold text-slate-900 uppercase tracking-wider">Risk Profile Breakdown</h3>
                  <AlertTriangle className="h-4 w-4 text-slate-400" />
                </div>
                <div className="h-[280px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={riskDistribution} margin={{ top: 12, right: 12, left: 0, bottom: 24 }}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                      <XAxis dataKey="name" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} allowDecimals={false} />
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

            <GlassCard>
              <div className="flex items-center justify-between mb-6">
                <h3 className="font-sora text-sm font-semibold text-slate-900 uppercase tracking-wider">Filtered Student Roster</h3>
                <span className="text-xs text-slate-500 font-medium">{filteredStudents.length} results found</span>
              </div>
              <div className="overflow-hidden rounded-xl border border-slate-200">
                <div className="max-h-[640px] overflow-auto">
                  <table className="w-full text-sm">
                    <thead className="sticky top-0 bg-slate-50 z-10 box-decoration-clone border-b border-slate-200">
                      <tr>
                        <th className="px-4 py-3 text-left font-semibold text-slate-600 uppercase text-[10px]">Roll No</th>
                        <th className="px-4 py-3 text-left font-semibold text-slate-600 uppercase text-[10px]">Student Name</th>
                        <th className="px-4 py-3 text-center font-semibold text-slate-600 uppercase text-[10px]">Dept</th>
                        <th className="px-4 py-3 text-center font-semibold text-slate-600 uppercase text-[10px]">Year</th>
                        <th className="px-4 py-3 text-center font-semibold text-slate-600 uppercase text-[10px]">Sec</th>
                        <th className="px-4 py-3 text-right font-semibold text-slate-600 uppercase text-[10px]">Attendance</th>
                        <th className="px-4 py-3 text-right font-semibold text-slate-600 uppercase text-[10px]">Avg Marks</th>
                        <th className="px-4 py-3 text-center font-semibold text-slate-600 uppercase text-[10px]">Risk Level</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 bg-white">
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
                              className={`group cursor-pointer transition-colors hover:bg-cyan-50/50 ${
                                isSelected ? 'bg-cyan-50' : ''
                              }`}
                              onClick={() => {
                                setSelectedRoll(student.rollNumber);
                                setIsModalOpen(true);
                              }}
                            >
                              <td className="px-4 py-3 font-mono text-xs font-medium text-slate-900 group-hover:text-cyan-600">{student.rollNumber}</td>
                              <td className="px-4 py-4 font-semibold text-slate-900 tracking-tight">{student.studentName}</td>
                              <td className="px-4 py-4 text-center text-slate-500">{student.department}</td>
                              <td className="px-4 py-4 text-center font-medium text-slate-700">{student.year ?? '-'}</td>
                              <td className="px-4 py-4 text-center text-slate-500">{student.section}</td>
                              <td className="px-4 py-4 text-right font-mono font-bold text-cyan-700">{formatPercent(student.overallAttendance)}</td>
                              <td className="px-4 py-4 text-right font-mono font-bold text-green-700">{formatPercent(student.averageMarks)}</td>
                              <td className="px-4 py-4 text-center">
                                <Badge variant={riskBadgeVariant(risk)} label={risk.toUpperCase()} />
                              </td>
                            </motion.tr>
                          );
                        })}
                      </AnimatePresence>
                    </tbody>
                  </table>
                  {filteredStudents.length === 0 && (
                    <div className="py-20 text-center">
                      <Search className="h-10 w-10 text-slate-300 mx-auto mb-4" />
                      <p className="text-slate-500 font-medium">No students found matching your criteria.</p>
                    </div>
                  )}
                </div>
              </div>
            </GlassCard>
          </>
        ) : null}
      </div>

      <StudentDetailModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        student={selectedStudent}
      />
    </div>
  );
}

