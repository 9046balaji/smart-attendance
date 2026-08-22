import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import PageHeader from '@/components/ui/PageHeader';
import { Button } from '@/components/ui/Button';
import { Upload, Settings, Clock, RefreshCw, BookOpen } from 'lucide-react';
import { useTimetable } from '@/hooks/useTimetable';
import type { TimetableBreakApi } from '@/hooks/useTimetable';
import { useHolidays } from '@/hooks/useHolidays';
import { useStudentAcademicAnalytics } from '@/hooks/useStudentAcademicAnalytics';
import { TimetableUploadModal } from '@/components/timetable/TimetableUploadModal';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import { AlertTriangle, ChartBar, Users } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { loadBundledTimetableDataset } from '@/data/timetableWorkbookLoader';

const DAY_CODES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] as const;

function getMonday(date: Date): Date {
  const day = date.getDay();
  const diff = day === 0 ? -6 : 1 - day;
  const monday = new Date(date);
  monday.setDate(date.getDate() + diff);
  monday.setHours(0, 0, 0, 0);
  return monday;
}

export const Timetable = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [department, setDepartment] = useState('AIML');
  const [year, setYear] = useState('3');
  const [section, setSection] = useState('A');
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const { data: scheduleData, isLoading, isFetching } = useTimetable(department, year, section);
  const { holidays, isExamPeriod, getHolidaysOnDate } = useHolidays();
  const academicQuery = useStudentAcademicAnalytics();
  const bundledTimetableQuery = useQuery({
    queryKey: ['bundled-timetable-workbook'],
    queryFn: loadBundledTimetableDataset,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });

  const fallbackSlots = useMemo(() => {
    return (bundledTimetableQuery.data?.slots ?? []).filter((slot) => (
      slot.department === department &&
      String(slot.year) === year &&
      slot.section === section
    ));
  }, [bundledTimetableQuery.data?.slots, department, year, section]);

  const timetableSlots = useMemo(() => {
    if ((scheduleData ?? []).length > 0) {
      return scheduleData ?? [];
    }
    return fallbackSlots;
  }, [scheduleData, fallbackSlots]);

  const departmentOptions = useMemo(() => {
    const options = new Set<string>([
      ...(bundledTimetableQuery.data?.meta.departments ?? []),
      ...(academicQuery.data?.meta.departments ?? []),
    ]);
    return Array.from(options).sort();
  }, [bundledTimetableQuery.data?.meta.departments, academicQuery.data?.meta.departments]);

  const yearOptions = useMemo(() => {
    const options = new Set<number>([
      ...(bundledTimetableQuery.data?.meta.years ?? []),
      ...(academicQuery.data?.meta.years ?? []),
    ]);
    return Array.from(options).sort((left, right) => left - right);
  }, [bundledTimetableQuery.data?.meta.years, academicQuery.data?.meta.years]);

  const sectionOptions = useMemo(() => {
    const options = new Set<string>([
      ...(bundledTimetableQuery.data?.meta.sections ?? []),
      ...(academicQuery.data?.meta.sections ?? []),
    ]);
    return Array.from(options).sort();
  }, [bundledTimetableQuery.data?.meta.sections, academicQuery.data?.meta.sections]);

  const weekStart = useMemo(() => getMonday(new Date()), []);
  const weekDates = useMemo(
    () => DAY_CODES.map((_, idx) => {
      const date = new Date(weekStart);
      date.setDate(weekStart.getDate() + idx);
      return date;
    }),
    [weekStart]
  );

  const today = new Date();
  const todayHolidays = getHolidaysOnDate(today);
  const todayIsExamFreeze = isExamPeriod(today);
  const todayIsBlocked = todayHolidays.length > 0 || todayIsExamFreeze;
  const todayBlockReason = todayIsExamFreeze
    ? 'Exam period'
    : todayHolidays.length > 0
      ? `Holiday: ${todayHolidays[0].name}`
      : '';

  // ---- Build period columns from slots ----
  const periodColumns = useMemo(() => {
    const periodMap = new Map<string, { period: number; start: string; end: string }>();
    for (const slot of timetableSlots) {
      if (!slot.period) {
        continue;
      }
      const key = `${slot.period}-${slot.start_time}-${slot.end_time}`;
      if (!periodMap.has(key)) {
        periodMap.set(key, {
          period: slot.period,
          start: slot.start_time.slice(0, 5),
          end: slot.end_time.slice(0, 5),
        });
      }
    }
    return Array.from(periodMap.values()).sort((left, right) => left.period - right.period || left.start.localeCompare(right.start));
  }, [timetableSlots]);

  // ---- Break/lunch columns from bundled workbook ----
  const breakColumns: TimetableBreakApi[] = useMemo(() => {
    return bundledTimetableQuery.data?.breaks ?? [];
  }, [bundledTimetableQuery.data?.breaks]);

  // ---- Unified grid columns: [dayLabel] + interleaved period + break columns, sorted ----
  type GridCol =
    | { kind: 'period'; period: number; start: string; end: string }
    | { kind: 'break' | 'lunch'; sortOrder: number; start: string; end: string };

  const gridColumns = useMemo((): GridCol[] => {
    const cols: GridCol[] = periodColumns.map((p) => ({
      kind: 'period',
      period: p.period,
      start: p.start,
      end: p.end,
    }));
    // Insert break/lunch columns — each has a sortOrder between two period numbers.
    // We convert sortOrder to a fractional period index for interleaving.
    for (const br of breakColumns) {
      cols.push({ kind: br.kind, sortOrder: br.sortOrder, start: br.start_time.slice(0, 5), end: br.end_time.slice(0, 5) });
    }
    // Sort: period cols by period number, break cols by their fractional sortOrder
    cols.sort((a, b) => {
      const aVal = a.kind === 'period' ? a.period * 10 : a.sortOrder;
      const bVal = b.kind === 'period' ? b.period * 10 : b.sortOrder;
      return aVal - bVal;
    });
    return cols;
  }, [periodColumns, breakColumns]);

  const gridTemplateColumns = useMemo(() => {
    const colWidths = gridColumns.map((col) =>
      col.kind === 'period' ? 'minmax(130px, 1fr)' : '52px'
    );
    return `160px ${colWidths.join(' ')}`;
  }, [gridColumns]);

  const slotMap = useMemo(() => {
    const map = new Map<string, {
      name: string;
      subjectCode: string;
      facultyName: string | null;
      roomId: string;
      type: 'L' | 'P' | 'T';
      span: number;
    }>();
    for (const slot of timetableSlots) {
      const period = slot.period;
      if (!period) continue;
      const type: 'L' | 'P' | 'T' = slot.is_lab ? 'P' : 'L';
      map.set(`${slot.day_of_week}-${period}`, {
        name: slot.subject_name ?? slot.subject_code,
        subjectCode: slot.subject_code,
        facultyName: slot.faculty_name ?? null,
        roomId: slot.room_id,
        type,
        span: slot.span ?? 1,
      });
    }
    return map;
  }, [timetableSlots]);

  const sectionAcademicRows = useMemo(() => {
    return (academicQuery.data?.students ?? []).filter((student) => (
      student.department === department &&
      String(student.year ?? '') === year &&
      student.section.toUpperCase() === section.toUpperCase()
    ));
  }, [academicQuery.data?.students, department, year, section]);

  const sectionMetrics = useMemo(() => {
    if (!sectionAcademicRows.length) {
      return {
        students: 0,
        avgAttendance: 0,
        avgMarks: 0,
        riskyCount: 0,
      };
    }

    const attendance = sectionAcademicRows
      .map((student) => student.overallAttendance)
      .filter((value): value is number => value !== null);
    const marks = sectionAcademicRows
      .map((student) => student.averageMarks)
      .filter((value): value is number => value !== null);

    const riskyCount = sectionAcademicRows.filter((student) => {
      const a = student.overallAttendance ?? 100;
      const m = student.averageMarks ?? 100;
      return a < 75 || m < 70;
    }).length;

    const avgAttendance = attendance.length
      ? attendance.reduce((sum, value) => sum + value, 0) / attendance.length
      : 0;
    const avgMarks = marks.length
      ? marks.reduce((sum, value) => sum + value, 0) / marks.length
      : 0;

    return {
      students: sectionAcademicRows.length,
      avgAttendance: Number(avgAttendance.toFixed(2)),
      avgMarks: Number(avgMarks.toFixed(2)),
      riskyCount,
    };
  }, [sectionAcademicRows]);

  const lowAttendanceRows = useMemo(() => {
    return sectionAcademicRows
      .filter((student) => (student.overallAttendance ?? 100) < 75)
      .map((student) => ({
        rollNumber: student.rollNumber,
        studentName: student.studentName,
        attendance: Number((student.overallAttendance ?? 0).toFixed(2)),
      }))
      .sort((a, b) => a.attendance - b.attendance)
      .slice(0, 10);
  }, [sectionAcademicRows]);

  const lowMarksRows = useMemo(() => {
    return sectionAcademicRows
      .filter((student) => (student.averageMarks ?? 100) < 70)
      .map((student) => ({
        rollNumber: student.rollNumber,
        studentName: student.studentName,
        marks: Number((student.averageMarks ?? 0).toFixed(2)),
      }))
      .sort((a, b) => a.marks - b.marks)
      .slice(0, 10);
  }, [sectionAcademicRows]);

  const handleUploadSuccess = () => {
    // Invalidate and refetch timetable data
    queryClient.invalidateQueries({ queryKey: ['timetable'] });
  };

  const timetableSourceLabel = (scheduleData ?? []).length > 0
    ? 'Live timetable API data'
    : bundledTimetableQuery.data
      ? 'Uploaded timetable workbook fallback'
      : 'No timetable data available yet';

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader 
        title="Institutional Timetable Master Matrix" 
        subtitle="Staff classroom schedule with live synchronizer data and uploaded workbook fallback"
        actions={
          <div className="flex items-center gap-2 font-sora">
            <button
              disabled={todayIsBlocked}
              title={todayIsBlocked ? `Session creation blocked: ${todayBlockReason}` : 'Create sessions'}
              onClick={() => navigate('/sessions')}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs font-semibold text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer transition-colors disabled:opacity-50"
            >
              Create Session
            </button>
            <button 
              onClick={() => setIsUploadModalOpen(true)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white text-xs font-semibold shadow-md hover:scale-[1.02] cursor-pointer transition-all"
            >
              <Upload className="h-4 w-4"/> Import Timetable
            </button>
          </div>
        }
      />

      {/* ── 1. Hero Timetable Schedule Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <Clock className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-cyan-100 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                  {department} Year {year} Section {section}
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  {timetableSourceLabel}
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Weekly Class Schedule & Academic Health
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                View weekly period matrices, break schedules, student cohort academic performance, and section attendance statistics.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Enrolled Students</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><Users className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{sectionMetrics.students}</p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Avg Attendance</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><BookOpen className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">{sectionMetrics.avgAttendance}%</p>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Avg Internal Marks</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><ChartBar className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">{sectionMetrics.avgMarks}</p>
        </GlassCard>

        <GlassCard glow="red" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">At-Risk Students</span>
            <div className="p-2 rounded-xl bg-rose-500/20 text-rose-500"><AlertTriangle className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-rose-500">{sectionMetrics.riskyCount}</p>
        </GlassCard>
      </div>

      {/* Upload Modal */}
      <TimetableUploadModal
        isOpen={isUploadModalOpen}
        onClose={() => setIsUploadModalOpen(false)}
        onSuccess={handleUploadSuccess}
      />

      <GlassCard className="p-4 flex flex-wrap gap-4 items-end">
        <div>
          <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">Department</label>
          <select value={department} onChange={e => setDepartment(e.target.value)} className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 outline-none text-xs min-w-[140px] cursor-pointer transition-colors">
            {departmentOptions.map(item => <option key={item} value={item} className="bg-white dark:bg-slate-900">{item}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">Year</label>
          <select value={year} onChange={e => setYear(e.target.value)} className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 outline-none text-xs cursor-pointer transition-colors">
            {yearOptions.map(item => <option key={item} value={String(item)} className="bg-white dark:bg-slate-900">Year {item}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">Section</label>
          <select value={section} onChange={e => setSection(e.target.value)} className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 outline-none text-xs cursor-pointer transition-colors">
            {sectionOptions.map(item => <option key={item} value={item} className="bg-white dark:bg-slate-900">Section {item}</option>)}
          </select>
        </div>
        <div className="flex-1" />
        {isFetching && <RefreshCw className="animate-spin text-cyan-400 w-5 h-5 mr-4" />}
        <div className="rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 px-3 py-2 text-xs text-slate-600 dark:text-slate-300">
          Source: {timetableSourceLabel}
        </div>
        <button
          onClick={() => navigate('/timetable-author')}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs font-sora font-semibold text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer transition-colors"
        >
          <Settings className="h-4 w-4 text-cyan-400" /> Timetable Studio
        </button>
      </GlassCard>

      <div className="glass overflow-x-auto relative min-h-[400px]">
        {isLoading ? (
          <div className="absolute inset-0 flex items-center justify-center bg-navy/50 backdrop-blur-sm z-10 rounded-2xl">
             <RefreshCw className="animate-spin text-cyan w-8 h-8" />
          </div>
        ) : null}
        
        <div className="min-w-[900px]">
          {/* Header row */}
          <div className="grid border-b border-white/10 text-muted uppercase tracking-wider text-xs font-medium bg-white/5" style={{ gridTemplateColumns }}>
            <div className="p-4 text-center border-r border-white/10">Day / Time</div>
            {gridColumns.map((col, idx) => {
              if (col.kind === 'break') {
                return (
                  <div key={`break-${idx}`} className="flex flex-col items-center justify-center border-r border-white/10 bg-amber-900/20 px-1 py-2 gap-0.5">
                    <span className="text-[9px] font-bold text-amber-400 rotate-90 whitespace-nowrap tracking-widest">BREAK</span>
                  </div>
                );
              }
              if (col.kind === 'lunch') {
                return (
                  <div key={`lunch-${idx}`} className="flex flex-col items-center justify-center border-r border-white/10 bg-green-900/20 px-1 py-2 gap-0.5">
                    <span className="text-[9px] font-bold text-green-400 rotate-90 whitespace-nowrap tracking-widest">LUNCH</span>
                  </div>
                );
              }
              // Normal period column
              return (
                <div key={`p${col.kind === 'period' ? col.period : idx}-${col.start}`} className="p-4 text-center border-r border-white/10 last:border-0">
                  <p className="font-semibold text-slate-200">P{col.kind === 'period' ? col.period : ''}</p>
                  <p className="mt-1 inline-flex items-center text-[11px] text-slate-400"><Clock className="mr-1 h-3 w-3" />{col.start} - {col.end}</p>
                </div>
              );
            })}
          </div>

          {/* Day rows */}
          {DAY_CODES.map((day, dayIdx) => {
            const dayDate = weekDates[dayIdx];
            const dayHolidays = getHolidaysOnDate(dayDate);
            const dayIsExamFreeze = isExamPeriod(dayDate);
            const dayIsBlocked = dayHolidays.length > 0 || dayIsExamFreeze;
            const dayLabel = dayDate.toLocaleDateString(undefined, { day: '2-digit', month: 'short' });
            const holidayLabel = dayIsExamFreeze
              ? 'Exam period'
              : dayHolidays.length > 0
                ? `Holiday: ${dayHolidays[0].name}`
                : null;

            // Build an ordered list of cells to render for this day row.
            // Some period cells may be "consumed" by a preceding lab span (skip them).
            const skippedPeriods = new Set<number>();

            return (
            <div key={day} className="grid border-b border-white/10 last:border-0" style={{ gridTemplateColumns }}>
              {/* Day label */}
              <div className="p-4 font-sora font-semibold flex items-center justify-center border-r border-white/10 bg-white/[0.02]">
                <div className="text-center">
                  <p>{day}</p>
                  <p className="text-[10px] text-slate-500 mt-0.5">{dayLabel}</p>
                </div>
              </div>

              {gridColumns.map((col, colIdx) => {
                // Break / lunch divider columns
                if (col.kind === 'break' || col.kind === 'lunch') {
                  const isBreak = col.kind === 'break';
                  return (
                    <div
                      key={`${day}-${col.kind}-${colIdx}`}
                      className={`border-r border-white/10 flex flex-col items-center justify-center min-h-[80px] ${isBreak ? 'bg-amber-900/10' : 'bg-green-900/10'}`}
                    >
                      <span className={`text-[8px] font-bold rotate-90 whitespace-nowrap tracking-widest ${isBreak ? 'text-amber-500' : 'text-green-500'}`}>
                        {isBreak ? 'BREAK' : 'LUNCH'}
                      </span>
                      <span className={`text-[7px] mt-1 rotate-90 whitespace-nowrap ${isBreak ? 'text-amber-600' : 'text-green-600'}`}>
                        {col.start}–{col.end}
                      </span>
                    </div>
                  );
                }

                // Period column — may be skipped if consumed by a lab span
                if (col.kind !== 'period') return null;
                if (skippedPeriods.has(col.period)) {
                  return null;
                }

                const cell = slotMap.get(`${dayIdx + 1}-${col.period}`);
                const span = cell?.span ?? 1;

                // If this cell spans 2 periods, mark the next period(s) as consumed.
                // We need to also account for any break column between the two periods.
                if (span > 1) {
                  // Find the next `span-1` period columns after this one and mark them skipped
                  let spansLeft = span - 1;
                  for (let nextIdx = colIdx + 1; nextIdx < gridColumns.length && spansLeft > 0; nextIdx += 1) {
                    const nextCol = gridColumns[nextIdx];
                    if (nextCol.kind === 'period') {
                      skippedPeriods.add(nextCol.period);
                      spansLeft -= 1;
                    }
                  }
                }

                return (
                  <div
                    key={`${day}-p${col.period}`}
                    className={`p-2 border-r border-white/10 last:border-0 min-h-[80px] ${dayIsBlocked ? 'bg-slate-900/60' : ''}`}
                    style={span > 1 ? { gridColumn: `span ${span}` } : undefined}
                    title={dayIsBlocked && holidayLabel ? `${holidayLabel} - session creation disabled` : undefined}
                  >
                    {dayIsBlocked ? (
                      <div className="h-full rounded-lg p-2 border border-slate-600/60 bg-slate-800/50 text-slate-300">
                        {colIdx === 0 && holidayLabel ? (
                          <>
                            <div className="text-xs font-semibold mb-1">{holidayLabel}</div>
                            <div className="text-[10px] text-slate-400">Regular timetable slots are suspended.</div>
                          </>
                        ) : (
                          <div className="text-[10px] text-slate-400">No sessions</div>
                        )}
                      </div>
                    ) : cell ? (
                      <div className={`h-full rounded-lg p-2 flex flex-col gap-1
                         ${cell.type === 'L' ? 'bg-cyan/10 border border-cyan/20' :
                           cell.type === 'P' ? 'bg-violet/10 border border-violet/20' :
                           'bg-success/10 border border-success/20'}
                      `}>
                        {/* Subject code */}
                        <div className="text-xs font-bold text-slate-100 leading-tight">{cell.subjectCode}</div>
                        {/* Room badge */}
                        {cell.roomId && cell.roomId !== 'TBD' && (
                          <div className="inline-flex items-center gap-0.5 text-[10px]">
                            <span className="font-mono bg-white/10 text-slate-300 rounded px-1 py-0.5 leading-none">{cell.roomId}</span>
                          </div>
                        )}
                        {/* Faculty */}
                        {cell.facultyName && (
                          <div className="text-[9px] text-slate-400 leading-tight truncate" title={cell.facultyName}>{cell.facultyName}</div>
                        )}
                        {/* Type badge */}
                        <div className={`mt-auto inline-flex items-center justify-center px-1.5 py-0.5 rounded text-[10px] font-semibold self-start
                            ${cell.type === 'L' ? 'bg-cyan/20 text-cyan' :
                              cell.type === 'P' ? 'bg-violet/20 text-violet' :
                              'bg-success/20 text-success'}
                        `}>
                          {cell.type === 'L' ? 'Lecture' : cell.type === 'P' ? 'Practical' : 'Tutorial'}
                          {span > 1 && <span className="ml-1 opacity-70">×{span}p</span>}
                        </div>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          )})}
        </div>
      </div>

      <div className="rounded-xl border border-white/10 bg-white/5 p-3 text-xs text-slate-300">
        <p className="font-semibold mb-2">Holiday Legend</p>
        <div className="flex flex-wrap gap-3">
          <span className="inline-flex items-center"><span className="w-3 h-3 rounded mr-2 bg-slate-700 border border-slate-500" />Holiday / Exam freeze cell</span>
          <span className="inline-flex items-center"><span className="w-3 h-3 rounded mr-2 bg-cyan/30 border border-cyan/40" />Lecture slot</span>
          <span className="inline-flex items-center"><span className="w-3 h-3 rounded mr-2 bg-violet/30 border border-violet/40" />Practical / Lab (spans 2 periods)</span>
          <span className="inline-flex items-center"><span className="w-3 h-3 rounded mr-2 bg-success/30 border border-success/40" />Tutorial slot</span>
          <span className="inline-flex items-center"><span className="w-3 h-3 rounded mr-2 bg-amber-900/40 border border-amber-600/40" />Break</span>
          <span className="inline-flex items-center"><span className="w-3 h-3 rounded mr-2 bg-green-900/40 border border-green-600/40" />Lunch break</span>
        </div>
        <p className="text-[11px] text-slate-500 mt-2">
          {`${timetableSourceLabel}. Loaded ${timetableSlots.length} slots for ${department} Year ${year} Section ${section}. ${holidays.length} holiday records are active.`}
        </p>
      </div>

      <GlassCard className="space-y-5">
        <div>
          <h3 className="font-sora text-base font-semibold text-slate-900 dark:text-white">Staff Section Academic Snapshot</h3>
          <p className="text-xs text-slate-600 dark:text-slate-400 mt-1 font-mono">
            {department} Year {year} Section {section} combined attendance + marks from uploaded workbooks.
          </p>
        </div>

        {academicQuery.isLoading ? (
          <p className="text-sm text-slate-500 font-mono">Loading academic workbook data...</p>
        ) : null}

        {academicQuery.error ? (
          <p className="text-sm text-rose-500 font-mono">Unable to load academic workbook data for staff snapshot.</p>
        ) : null}

        {!academicQuery.isLoading && !academicQuery.error ? (
          <>
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
              <MetricCard title="Section Students" value={sectionMetrics.students} icon={<Users className="w-5 h-5" />} glow="cyan" />
              <MetricCard title="Avg Attendance" value={sectionMetrics.avgAttendance} unit="%" icon={<ChartBar className="w-5 h-5" />} glow="green" />
              <MetricCard title="Avg Marks" value={sectionMetrics.avgMarks} unit="/100" icon={<BookOpen className="w-5 h-5" />} glow="violet" />
              <MetricCard title="At Risk" value={sectionMetrics.riskyCount} icon={<AlertTriangle className="w-5 h-5" />} glow="red" />
            </div>

            {sectionMetrics.students === 0 ? (
              <p className="text-sm text-slate-600 dark:text-slate-300 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 px-4 py-3 font-mono">
                No workbook rows found for {department} Year {year} Section {section}. Change the filters or verify the uploaded files.
              </p>
            ) : (
              <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
                <div>
                  <p className="text-sm font-semibold text-slate-900 dark:text-white mb-2 font-sora">Lowest Attendance (Below 75%)</p>
                  {lowAttendanceRows.length === 0 ? (
                    <p className="text-xs text-slate-600 dark:text-slate-400 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 px-4 py-3 font-mono">
                      No students below 75% attendance in this section.
                    </p>
                  ) : (
                    <div className="h-[260px]">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={lowAttendanceRows} margin={{ top: 8, right: 8, left: 0, bottom: 68 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                          <XAxis dataKey="rollNumber" angle={-25} textAnchor="end" interval={0} height={76} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                          <YAxis domain={[0, 100]} tick={{ fill: '#94a3b8' }} />
                          <RechartsTooltip />
                          <Bar dataKey="attendance" fill="#06b6d4" radius={[6, 6, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>

                <div>
                  <p className="text-sm font-semibold text-slate-900 dark:text-white mb-2 font-sora">Lowest Marks (Below 70)</p>
                  {lowMarksRows.length === 0 ? (
                    <p className="text-xs text-slate-600 dark:text-slate-400 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 px-4 py-3 font-mono">
                      No students below 70 marks in this section.
                    </p>
                  ) : (
                    <div className="h-[260px]">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={lowMarksRows} margin={{ top: 8, right: 8, left: 0, bottom: 68 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                          <XAxis dataKey="rollNumber" angle={-25} textAnchor="end" interval={0} height={76} tick={{ fontSize: 10 }} />
                          <YAxis domain={[0, 100]} />
                          <RechartsTooltip />
                          <Bar dataKey="marks" fill="#16a34a" radius={[6, 6, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>
              </div>
            )}
          </>
        ) : null}
      </GlassCard>
    </div>
  )
}
